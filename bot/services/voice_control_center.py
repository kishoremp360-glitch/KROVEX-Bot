"""KROVEX Premium Voice & Channel Control Center V2."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

STAFF_PERMISSION_GROUPS: dict[str, set[str]] = {
    "voice_viewer": {"voice.view"},
    "voice_moderator": {"voice.view", "member.mute", "member.deafen", "member.move", "member.disconnect"},
    "voice_manager": {"voice.view", "channel.lock", "channel.ghost", "channel.hide", "channel.limit", "channel.bitrate"},
    "chat_moderator": {"voice.view", "chat.manage"},
    "channel_manager": {"voice.view", "channel.settings"},
    "owner_utilities": {"voice.view", "owner.24_7", "owner.perm_sync"},
}


class VoiceControlError(Exception):
    """Base error for Voice & Channel Control Center."""


class VoiceAuthorizationError(VoiceControlError):
    """Raised on unauthorized voice control or privilege escalation attempt."""


class VoiceControlCenterService:
    """Shared backend service for Discord Voice Control & Web Dashboard."""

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
                CREATE TABLE IF NOT EXISTS vc_staff_access (
                    guild_id TEXT NOT NULL,
                    target_id TEXT NOT NULL,
                    groups_json TEXT NOT NULL,
                    granted_by TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (guild_id, target_id)
                );
                CREATE TABLE IF NOT EXISTS vc_channel_state (
                    guild_id TEXT NOT NULL,
                    channel_id TEXT NOT NULL,
                    locked INTEGER NOT NULL DEFAULT 0,
                    ghost INTEGER NOT NULL DEFAULT 0,
                    hidden INTEGER NOT NULL DEFAULT 0,
                    user_limit INTEGER NOT NULL DEFAULT 0,
                    bitrate INTEGER NOT NULL DEFAULT 64000,
                    chat_enabled INTEGER NOT NULL DEFAULT 1,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (guild_id, channel_id)
                );
                CREATE TABLE IF NOT EXISTS vc_audit_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    guild_id TEXT NOT NULL,
                    actor_id TEXT NOT NULL,
                    action TEXT NOT NULL,
                    target_id TEXT NOT NULL,
                    details TEXT NOT NULL DEFAULT ''
                );
                """
            )

    def _audit(self, guild_id: str, actor_id: int | str, action: str, target_id: str, details: str = "") -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO vc_audit_log (timestamp, guild_id, actor_id, action, target_id, details) VALUES (?, ?, ?, ?, ?, ?)",
                (datetime.now(timezone.utc).isoformat(), str(guild_id), str(actor_id), action, str(target_id), details),
            )

    def assign_staff_groups(self, guild_id: str, target_id: int | str, groups: list[str], actor_id: int | str, is_owner: bool) -> dict[str, Any]:
        if not is_owner:
            raise VoiceAuthorizationError("Only Server Owner or Bot Owner can manage voice staff access.")
        for g in groups:
            if g not in STAFF_PERMISSION_GROUPS:
                raise VoiceControlError(f"Unknown permission group: {g}")
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO vc_staff_access (guild_id, target_id, groups_json, granted_by, updated_at) VALUES (?, ?, ?, ?, ?)",
                (str(guild_id), str(target_id), json.dumps(groups), str(actor_id), datetime.now(timezone.utc).isoformat()),
            )
        self._audit(guild_id, actor_id, "STAFF_ACCESS_UPDATE", str(target_id), f"groups={groups}")
        return {"guild_id": str(guild_id), "target_id": str(target_id), "groups": groups}

    def has_permission(self, guild_id: str, user_id: int | str, perm: str, is_owner: bool = False) -> bool:
        if is_owner:
            return True
        with self._connect() as conn:
            row = conn.execute(
                "SELECT groups_json FROM vc_staff_access WHERE guild_id = ? AND target_id = ?",
                (str(guild_id), str(user_id)),
            ).fetchone()
        if not row:
            return False
        groups = json.loads(row["groups_json"])
        return any(perm in STAFF_PERMISSION_GROUPS.get(g, set()) for g in groups)

    def update_channel_control(
        self,
        guild_id: str,
        channel_id: str,
        actor_id: int | str,
        is_owner: bool = False,
        locked: Optional[bool] = None,
        ghost: Optional[bool] = None,
        hidden: Optional[bool] = None,
        user_limit: Optional[int] = None,
        bitrate: Optional[int] = None,
        chat_enabled: Optional[bool] = None,
    ) -> dict[str, Any]:
        if not self.has_permission(guild_id, actor_id, "channel.lock", is_owner=is_owner) and not self.has_permission(guild_id, actor_id, "chat.manage", is_owner=is_owner):
            raise VoiceAuthorizationError("Missing voice/chat control permission.")
        if user_limit is not None and not (0 <= user_limit <= 99):
            raise VoiceControlError("user_limit must be between 0 and 99.")
        if bitrate is not None and not (8000 <= bitrate <= 384000):
            raise VoiceControlError("bitrate must be between 8000 and 384000.")

        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM vc_channel_state WHERE guild_id = ? AND channel_id = ?", (str(guild_id), str(channel_id))).fetchone()
            cur = dict(row) if row else {"locked": 0, "ghost": 0, "hidden": 0, "user_limit": 0, "bitrate": 64000, "chat_enabled": 1}
            if locked is not None:
                cur["locked"] = 1 if locked else 0
            if ghost is not None:
                cur["ghost"] = 1 if ghost else 0
            if hidden is not None:
                cur["hidden"] = 1 if hidden else 0
            if user_limit is not None:
                cur["user_limit"] = int(user_limit)
            if bitrate is not None:
                cur["bitrate"] = int(bitrate)
            if chat_enabled is not None:
                cur["chat_enabled"] = 1 if chat_enabled else 0
            conn.execute(
                """
                INSERT OR REPLACE INTO vc_channel_state
                (guild_id, channel_id, locked, ghost, hidden, user_limit, bitrate, chat_enabled, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (str(guild_id), str(channel_id), cur["locked"], cur["ghost"], cur["hidden"], cur["user_limit"], cur["bitrate"], cur["chat_enabled"], now),
            )
        self._audit(guild_id, actor_id, "CHANNEL_CONTROL", channel_id, json.dumps(cur))
        return {"guild_id": str(guild_id), "channel_id": str(channel_id), **cur}
