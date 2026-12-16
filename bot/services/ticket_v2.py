from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

VALID_PRIORITIES = ("low", "normal", "high", "urgent")
DEFAULT_SLA_MINUTES = {"low": 1440, "normal": 240, "high": 60, "urgent": 15}


class TicketV2Service:
    """SQLite-backed priority, SLA tracking, and staff-only internal notes for tickets."""

    def __init__(self, db: Any = None) -> None:
        self.db = db
        self._ready = False

    async def ensure_tables(self) -> None:
        if self._ready or self.db is None:
            return
        await self.db.execute(
            """
            CREATE TABLE IF NOT EXISTS support_ticket_meta (
                channel_id TEXT PRIMARY KEY,
                guild_id TEXT NOT NULL,
                priority TEXT NOT NULL DEFAULT 'normal',
                sla_target_minutes INTEGER NOT NULL DEFAULT 240,
                paused INTEGER NOT NULL DEFAULT 0,
                first_response_at TEXT,
                updated_at TEXT NOT NULL
            )
            """
        )
        await self.db.execute(
            """
            CREATE TABLE IF NOT EXISTS support_internal_notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                channel_id TEXT NOT NULL,
                guild_id TEXT NOT NULL,
                author_id TEXT NOT NULL,
                note TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        self._ready = True

    async def set_priority(self, guild_id: str, channel_id: str, priority: str) -> dict[str, Any]:
        await self.ensure_tables()
        p = priority.strip().lower()
        if p not in VALID_PRIORITIES:
            raise ValueError(f"Priority must be one of: {', '.join(VALID_PRIORITIES)}")
        sla = DEFAULT_SLA_MINUTES[p]
        now = datetime.now(timezone.utc).isoformat()
        await self.db.execute(
            """
            INSERT INTO support_ticket_meta (channel_id, guild_id, priority, sla_target_minutes, paused, updated_at)
            VALUES (?, ?, ?, ?, 0, ?)
            ON CONFLICT(channel_id) DO UPDATE SET priority = excluded.priority, sla_target_minutes = excluded.sla_target_minutes, updated_at = excluded.updated_at
            """,
            (str(channel_id), str(guild_id), p, sla, now),
        )
        return {"channel_id": str(channel_id), "priority": p, "sla_target_minutes": sla}

    async def add_internal_note(self, guild_id: str, channel_id: str, author_id: str, note: str) -> None:
        await self.ensure_tables()
        now = datetime.now(timezone.utc).isoformat()
        await self.db.execute(
            "INSERT INTO support_internal_notes (channel_id, guild_id, author_id, note, created_at) VALUES (?, ?, ?, ?, ?)",
            (str(channel_id), str(guild_id), str(author_id), note[:1500], now),
        )

    async def get_internal_notes(self, guild_id: str, channel_id: str) -> list[dict[str, Any]]:
        await self.ensure_tables()
        if self.db is None:
            return []
        rows = await self.db.fetchall(
            "SELECT id, author_id, note, created_at FROM support_internal_notes WHERE guild_id = ? AND channel_id = ? ORDER BY id DESC LIMIT 25",
            (str(guild_id), str(channel_id)),
        )
        return [dict(r) for r in rows]
