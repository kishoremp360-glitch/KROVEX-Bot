from __future__ import annotations

import secrets
from datetime import datetime, timezone
from typing import Any, Optional


class MemoryBrain:
    """SQLite-backed guild- and user-isolated AI Memory & Knowledge Base."""

    def __init__(self, db: Any = None) -> None:
        self.db = db
        self._ready = False

    async def ensure_tables(self) -> None:
        if self._ready or self.db is None:
            return
        await self.db.execute(
            """
            CREATE TABLE IF NOT EXISTS ai_memories (
                id TEXT PRIMARY KEY,
                guild_id TEXT NOT NULL,
                user_id TEXT,
                category TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        await self.db.execute(
            """
            CREATE TABLE IF NOT EXISTS ai_knowledge_entries (
                id TEXT PRIMARY KEY,
                guild_id TEXT NOT NULL,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'general',
                trusted INTEGER NOT NULL DEFAULT 1,
                created_by TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        self._ready = True

    async def add_memory(self, guild_id: str, category: str, content: str, user_id: Optional[str] = None) -> str:
        await self.ensure_tables()
        if category not in ("server", "user", "conversation", "operational"):
            raise ValueError("Invalid memory category.")
        mid = secrets.token_hex(6)
        now = datetime.now(timezone.utc).isoformat()
        await self.db.execute(
            "INSERT INTO ai_memories (id, guild_id, user_id, category, content, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (mid, str(guild_id), str(user_id) if user_id else None, category, content[:1000], now),
        )
        return mid

    async def search_memories(self, guild_id: str, query: str, user_id: Optional[str] = None, limit: int = 10) -> list[dict[str, Any]]:
        await self.ensure_tables()
        like = f"%{query.strip()}%"
        rows = await self.db.fetchall(
            """
            SELECT id, category, content, created_at FROM ai_memories
            WHERE guild_id = ? AND (user_id IS NULL OR user_id = ?) AND content LIKE ?
            ORDER BY created_at DESC LIMIT ?
            """,
            (str(guild_id), str(user_id or ""), like, limit),
        )
        return [dict(r) for r in rows]

    async def clear_user_memories(self, guild_id: str, user_id: str) -> None:
        await self.ensure_tables()
        await self.db.execute(
            "DELETE FROM ai_memories WHERE guild_id = ? AND user_id = ?",
            (str(guild_id), str(user_id)),
        )

    async def add_knowledge(self, guild_id: str, title: str, content: str, created_by: str, category: str = "general") -> str:
        await self.ensure_tables()
        kid = secrets.token_hex(6)
        now = datetime.now(timezone.utc).isoformat()
        await self.db.execute(
            "INSERT INTO ai_knowledge_entries (id, guild_id, title, content, category, trusted, created_by, created_at) VALUES (?, ?, ?, ?, ?, 1, ?, ?)",
            (kid, str(guild_id), title[:120], content[:2000], category[:40], str(created_by), now),
        )
        return kid

    async def search_knowledge(self, guild_id: str, query: str, limit: int = 10) -> list[dict[str, Any]]:
        await self.ensure_tables()
        like = f"%{query.strip()}%"
        rows = await self.db.fetchall(
            """
            SELECT id, title, content, category, created_at FROM ai_knowledge_entries
            WHERE guild_id = ? AND (title LIKE ? OR content LIKE ?)
            ORDER BY created_at DESC LIMIT ?
            """,
            (str(guild_id), like, like, limit),
        )
        return [dict(r) for r in rows]

    async def delete_knowledge(self, guild_id: str, entry_id: str) -> None:
        await self.ensure_tables()
        await self.db.execute(
            "DELETE FROM ai_knowledge_entries WHERE id = ? AND guild_id = ?",
            (entry_id, str(guild_id)),
        )
