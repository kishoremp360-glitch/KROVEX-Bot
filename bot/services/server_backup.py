from __future__ import annotations

import hashlib
import json
import secrets
from datetime import datetime, timezone
from typing import Any

import discord


class ServerBackupManager:
    """SQLite-backed Discord server structure snapshot, diff, and verification manager."""

    def __init__(self, db: Any) -> None:
        self.db = db
        self._ready = False

    async def ensure_table(self) -> None:
        if self._ready or self.db is None:
            return
        await self.db.execute(
            """
            CREATE TABLE IF NOT EXISTS server_backups (
                id TEXT PRIMARY KEY,
                guild_id TEXT NOT NULL,
                created_by TEXT NOT NULL,
                label TEXT NOT NULL DEFAULT '',
                snapshot_json TEXT NOT NULL,
                sha256 TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        self._ready = True

    @staticmethod
    def capture_guild_snapshot(guild: discord.Guild) -> dict[str, Any]:
        roles = [
            {
                "id": str(r.id),
                "name": r.name,
                "position": r.position,
                "permissions": r.permissions.value,
                "color": r.color.value,
                "hoist": r.hoist,
                "mentionable": r.mentionable,
            }
            for r in sorted(guild.roles, key=lambda x: x.position)
            if not r.is_default()
        ]
        categories = [
            {"id": str(c.id), "name": c.name, "position": c.position}
            for c in sorted(guild.categories, key=lambda x: x.position)
        ]
        channels = [
            {
                "id": str(ch.id),
                "name": ch.name,
                "type": str(ch.type),
                "position": ch.position,
                "category_id": str(ch.category_id) if ch.category_id else None,
                "topic": getattr(ch, "topic", None),
            }
            for ch in sorted(guild.channels, key=lambda x: x.position)
            if not isinstance(ch, discord.CategoryChannel)
        ]
        return {
            "guild_id": str(guild.id),
            "guild_name": guild.name,
            "roles": roles,
            "categories": categories,
            "channels": channels,
        }

    async def create_backup(self, guild: discord.Guild, created_by: str, label: str = "") -> dict[str, Any]:
        await self.ensure_table()
        snap = self.capture_guild_snapshot(guild)
        raw = json.dumps(snap, sort_keys=True)
        digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
        backup_id = secrets.token_hex(6)
        now = datetime.now(timezone.utc).isoformat()
        await self.db.execute(
            "INSERT INTO server_backups (id, guild_id, created_by, label, snapshot_json, sha256, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (backup_id, str(guild.id), str(created_by), label[:64], raw, digest, now),
        )
        return {"id": backup_id, "sha256": digest, "created_at": now, "roles": len(snap["roles"]), "channels": len(snap["channels"])}

    async def list_backups(self, guild_id: str, limit: int = 15) -> list[dict[str, Any]]:
        await self.ensure_table()
        rows = await self.db.fetchall(
            "SELECT id, label, sha256, created_by, created_at FROM server_backups WHERE guild_id = ? ORDER BY created_at DESC LIMIT ?",
            (str(guild_id), limit),
        )
        return [dict(r) for r in rows]

    async def verify_backup(self, guild_id: str, backup_id: str) -> dict[str, Any]:
        await self.ensure_table()
        row = await self.db.fetchone(
            "SELECT snapshot_json, sha256, created_at FROM server_backups WHERE id = ? AND guild_id = ?",
            (backup_id, str(guild_id)),
        )
        if not row:
            raise ValueError("Backup not found for this server.")
        actual = hashlib.sha256(row["snapshot_json"].encode("utf-8")).hexdigest()
        return {"id": backup_id, "valid": actual == row["sha256"], "sha256": row["sha256"], "created_at": row["created_at"]}

    async def diff_against_live(self, guild: discord.Guild, backup_id: str) -> dict[str, Any]:
        await self.ensure_table()
        row = await self.db.fetchone(
            "SELECT snapshot_json FROM server_backups WHERE id = ? AND guild_id = ?",
            (backup_id, str(guild.id)),
        )
        if not row:
            raise ValueError("Backup not found for this server.")
        saved = json.loads(row["snapshot_json"])
        live = self.capture_guild_snapshot(guild)

        saved_roles = {r["name"] for r in saved.get("roles", [])}
        live_roles = {r["name"] for r in live.get("roles", [])}
        saved_ch = {c["name"] for c in saved.get("channels", [])}
        live_ch = {c["name"] for c in live.get("channels", [])}

        return {
            "added_roles": sorted(list(live_roles - saved_roles)),
            "removed_roles": sorted(list(saved_roles - live_roles)),
            "added_channels": sorted(list(live_ch - saved_ch)),
            "removed_channels": sorted(list(saved_ch - live_ch)),
        }
