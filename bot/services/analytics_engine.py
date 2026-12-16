from __future__ import annotations

import csv
import io
from datetime import datetime, timedelta, timezone
from typing import Any


class AnalyticsEngine:
    """SQLite-backed central analytics collection, aggregation, and export engine."""

    def __init__(self, db: Any = None) -> None:
        self.db = db
        self._ready = False

    async def ensure_tables(self) -> None:
        if self._ready or self.db is None:
            return
        await self.db.execute(
            """
            CREATE TABLE IF NOT EXISTS analytics_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id TEXT NOT NULL,
                category TEXT NOT NULL,
                event_name TEXT NOT NULL,
                success INTEGER NOT NULL DEFAULT 1,
                duration_ms INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            )
            """
        )
        self._ready = True

    async def record_event(self, guild_id: str, category: str, event_name: str, success: bool = True, duration_ms: int = 0) -> None:
        await self.ensure_tables()
        if self.db is None:
            return
        await self.db.execute(
            "INSERT INTO analytics_events (guild_id, category, event_name, success, duration_ms, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (str(guild_id), category[:40], event_name[:80], 1 if success else 0, max(0, int(duration_ms)), datetime.now(timezone.utc).isoformat()),
        )

    async def get_overview(self, days: int = 7) -> dict[str, Any]:
        await self.ensure_tables()
        if self.db is None:
            return {"days": days, "total_events": 0, "by_category": [], "top_events": []}
        since = (datetime.now(timezone.utc) - timedelta(days=max(1, min(90, days)))).isoformat()
        by_cat = await self.db.fetchall(
            "SELECT category, COUNT(*) AS count, SUM(CASE WHEN success = 0 THEN 1 ELSE 0 END) AS failures "
            "FROM analytics_events WHERE created_at >= ? GROUP BY category ORDER BY count DESC",
            (since,),
        )
        top_ev = await self.db.fetchall(
            "SELECT event_name, category, COUNT(*) AS count, ROUND(AVG(duration_ms), 1) AS avg_ms "
            "FROM analytics_events WHERE created_at >= ? GROUP BY event_name, category ORDER BY count DESC LIMIT 20",
            (since,),
        )
        total = sum(r["count"] for r in by_cat)
        return {
            "days": days,
            "total_events": total,
            "by_category": [dict(r) for r in by_cat],
            "top_events": [dict(r) for r in top_ev],
        }

    async def export_csv(self, days: int = 7) -> str:
        ov = await self.get_overview(days=days)
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["event_name", "category", "count", "avg_ms"])
        for row in ov["top_events"]:
            writer.writerow([row["event_name"], row["category"], row["count"], row["avg_ms"]])
        return buf.getvalue()
