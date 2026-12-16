from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any

DISCORD_CMD_NAME_RE = re.compile(r"^[a-z0-9_-]{1,32}$")


class CommandNamingRegistry:
    """SQLite-backed dynamic command naming, alias, and enable/disable registry."""

    def __init__(self, db: Any) -> None:
        self.db = db
        self._ready = False

    async def ensure_table(self) -> None:
        if self._ready or self.db is None:
            return
        await self.db.execute(
            """
            CREATE TABLE IF NOT EXISTS command_naming_registry (
                internal_id TEXT PRIMARY KEY,
                original_name TEXT NOT NULL,
                public_name TEXT NOT NULL,
                aliases_json TEXT NOT NULL DEFAULT '[]',
                category TEXT NOT NULL DEFAULT 'Utility',
                enabled INTEGER NOT NULL DEFAULT 1,
                updated_at TEXT NOT NULL
            )
            """
        )
        self._ready = True

    @staticmethod
    def validate_name(name: str) -> str:
        cleaned = name.strip().lower()
        if not DISCORD_CMD_NAME_RE.match(cleaned):
            raise ValueError("Command name must be 1-32 lowercase chars (a-z, 0-9, -, _).")
        return cleaned

    async def get_all(self) -> dict[str, dict[str, Any]]:
        await self.ensure_table()
        if self.db is None:
            return {}
        rows = await self.db.fetchall("SELECT * FROM command_naming_registry")
        return {
            r["internal_id"]: {
                "internal_id": r["internal_id"],
                "original_name": r["original_name"],
                "public_name": r["public_name"],
                "aliases": json.loads(r["aliases_json"] or "[]"),
                "category": r["category"],
                "enabled": bool(r["enabled"]),
            }
            for r in rows
        }

    async def set_rename(self, internal_id: str, original_name: str, new_name: str) -> dict[str, Any]:
        await self.ensure_table()
        cleaned = self.validate_name(new_name)
        now = datetime.now(timezone.utc).isoformat()
        await self.db.execute(
            """
            INSERT INTO command_naming_registry (internal_id, original_name, public_name, aliases_json, category, enabled, updated_at)
            VALUES (?, ?, ?, '[]', 'Utility', 1, ?)
            ON CONFLICT(internal_id) DO UPDATE SET public_name = excluded.public_name, updated_at = excluded.updated_at
            """,
            (internal_id, original_name, cleaned, now),
        )
        return {"internal_id": internal_id, "original_name": original_name, "public_name": cleaned}

    async def update_aliases(self, internal_id: str, original_name: str, aliases: list[str]) -> list[str]:
        await self.ensure_table()
        cleaned = [self.validate_name(a) for a in aliases if a.strip()]
        deduped = list(dict.fromkeys(cleaned))
        now = datetime.now(timezone.utc).isoformat()
        await self.db.execute(
            """
            INSERT INTO command_naming_registry (internal_id, original_name, public_name, aliases_json, category, enabled, updated_at)
            VALUES (?, ?, ?, ?, 'Utility', 1, ?)
            ON CONFLICT(internal_id) DO UPDATE SET aliases_json = excluded.aliases_json, updated_at = excluded.updated_at
            """,
            (internal_id, original_name, original_name, json.dumps(deduped), now),
        )
        return deduped
