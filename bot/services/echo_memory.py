"""KROVEX ECHO Server Memory Engine."""

from __future__ import annotations

import json
import secrets
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional


class EchoMemoryError(Exception):
    """Base error for ECHO Server Memory operations."""


class EchoMemoryService:
    """Guild-isolated, searchable, explainable server memory and pattern engine."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS echo_events (
                    event_id TEXT PRIMARY KEY,
                    guild_id TEXT NOT NULL,
                    category TEXT NOT NULL,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL,
                    actor_id TEXT NOT NULL DEFAULT 'unknown',
                    evidence TEXT NOT NULL DEFAULT '',
                    is_audit_protected INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_echo_guild_time ON echo_events(guild_id, created_at DESC);

                CREATE TABLE IF NOT EXISTS echo_snapshots (
                    snapshot_id TEXT PRIMARY KEY,
                    guild_id TEXT NOT NULL,
                    config_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )

    def remember(
        self,
        guild_id: str,
        title: str,
        description: str,
        category: str = "manual",
        actor_id: int | str = "unknown",
        evidence: str = "",
        audit_protected: bool = False,
    ) -> dict[str, Any]:
        eid = f"echo_{secrets.token_hex(6)}"
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO echo_events
                (event_id, guild_id, category, title, description, actor_id, evidence, is_audit_protected, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (eid, str(guild_id), category, title.strip()[:160], description.strip()[:2000], str(actor_id), evidence.strip()[:500], 1 if audit_protected else 0, now),
            )
        return {"event_id": eid, "guild_id": str(guild_id), "title": title, "category": category, "created_at": now}

    def recall(
        self,
        guild_id: str,
        keyword: str = "",
        category: str = "",
        actor_id: str = "",
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        kw = f"%{keyword.strip()}%"
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM echo_events WHERE guild_id = ? AND (title LIKE ? OR description LIKE ?) ORDER BY created_at DESC LIMIT ?",
                (str(guild_id), kw, kw, limit),
            ).fetchall()
        out = [dict(r) for r in rows]
        if category:
            out = [r for r in out if r["category"].lower() == category.lower()]
        if actor_id:
            out = [r for r in out if r["actor_id"] == str(actor_id)]
        return out

    def timeline(self, guild_id: str, page: int = 1, page_size: int = 10) -> list[dict[str, Any]]:
        offset = max(0, (page - 1) * page_size)
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM echo_events WHERE guild_id = ? ORDER BY created_at DESC LIMIT ? OFFSET ?",
                (str(guild_id), page_size, offset),
            ).fetchall()
        return [dict(r) for r in rows]

    def save_snapshot(self, guild_id: str, config: dict[str, Any]) -> str:
        sid = f"snap_{secrets.token_hex(5)}"
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO echo_snapshots (snapshot_id, guild_id, config_json, created_at) VALUES (?, ?, ?, ?)",
                (sid, str(guild_id), json.dumps(config), datetime.now(timezone.utc).isoformat()),
            )
        return sid

    def compare_snapshots(self, guild_id: str, snap_a: str, snap_b: str) -> dict[str, Any]:
        with self._connect() as conn:
            ra = conn.execute("SELECT config_json FROM echo_snapshots WHERE guild_id = ? AND snapshot_id = ?", (str(guild_id), snap_a)).fetchone()
            rb = conn.execute("SELECT config_json FROM echo_snapshots WHERE guild_id = ? AND snapshot_id = ?", (str(guild_id), snap_b)).fetchone()
        if not ra or not rb:
            raise EchoMemoryError("One or both snapshots not found in this server.")
        ca, cb = json.loads(ra["config_json"]), json.loads(rb["config_json"])
        added = {k: cb[k] for k in cb if k not in ca}
        removed = {k: ca[k] for k in ca if k not in cb}
        modified = {k: {"old": ca[k], "new": cb[k]} for k in ca if k in cb and ca[k] != cb[k]}
        return {"added": added, "removed": removed, "modified": modified}

    def detect_patterns(self, guild_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT category, COUNT(*) as cnt FROM echo_events WHERE guild_id = ? GROUP BY category HAVING cnt >= 3",
                (str(guild_id),),
            ).fetchall()
        return [
            {
                "finding": f"Recurring '{r['category']}' events ({r['cnt']} recorded)",
                "category": r["category"],
                "count": r["cnt"],
                "confidence": "medium" if r["cnt"] < 6 else "high",
            }
            for r in rows
        ]

    def forget(self, guild_id: str, event_id: str) -> bool:
        with self._connect() as conn:
            row = conn.execute("SELECT is_audit_protected FROM echo_events WHERE guild_id = ? AND event_id = ?", (str(guild_id), event_id)).fetchone()
            if not row:
                return False
            if row["is_audit_protected"]:
                raise EchoMemoryError("Audit-protected records cannot be deleted.")
            cur = conn.execute("DELETE FROM echo_events WHERE guild_id = ? AND event_id = ?", (str(guild_id), event_id))
            return cur.rowcount > 0

    def get_status(self, guild_id: str) -> dict[str, Any]:
        with self._connect() as conn:
            total = conn.execute("SELECT COUNT(*) FROM echo_events WHERE guild_id = ?", (str(guild_id),)).fetchone()[0]
        return {"guild_id": str(guild_id), "total_memories": total, "status": "healthy"}
