"""KROVEX Advanced Configuration & Control Center V2."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional


class ConfigValidationError(Exception):
    """Raised when a configuration value fails type, enum, or dependency validation."""


class ConfigScopeError(Exception):
    """Raised when a server administrator attempts to modify a global-only or locked security setting."""


@dataclass(frozen=True)
class ConfigDefinition:
    key: str
    display_name: str
    category: str
    data_type: str  # bool | int | str | enum
    default: Any
    scope: str = "server"  # global | server
    choices: tuple[str, ...] = ()
    min_val: Optional[int] = None
    max_val: Optional[int] = None
    requires_restart: bool = False
    global_only: bool = False


BUILTIN_DEFINITIONS: list[ConfigDefinition] = [
    ConfigDefinition("general.language", "Default Language", "general", "enum", "en", scope="server", choices=("en", "ta", "es", "fr")),
    ConfigDefinition("general.timezone", "Default Timezone", "general", "str", "Asia/Kolkata", scope="server"),
    ConfigDefinition("community.leveling_enabled", "Leveling Enabled", "community", "bool", True, scope="server"),
    ConfigDefinition("security.anti_nuke_enabled", "Anti-Nuke Protection", "moderation_security", "bool", True, scope="server"),
    ConfigDefinition("security.spam_threshold", "Spam Threshold", "moderation_security", "int", 5, scope="server", min_val=2, max_val=50),
    ConfigDefinition("ai.enabled", "SOUL AI Enabled", "ai_soul", "bool", True, scope="server"),
    ConfigDefinition("automation.max_concurrency", "Automation Max Concurrency", "automation", "int", 5, scope="global", min_val=1, max_val=50, global_only=True),
    ConfigDefinition("vault.retention_days", "Vault Backup Retention (Days)", "vault_backups", "int", 30, scope="global", min_val=1, max_val=365, global_only=True),
]

BUILTIN_PROFILES: dict[str, dict[str, Any]] = {
    "balanced_community": {"community.leveling_enabled": True, "security.anti_nuke_enabled": True, "security.spam_threshold": 5},
    "strict_moderation": {"community.leveling_enabled": True, "security.anti_nuke_enabled": True, "security.spam_threshold": 3},
    "minimal_resource": {"community.leveling_enabled": False, "ai.enabled": False},
}


class ConfigCenterService:
    """Centralized, typed, versioned configuration registry with global/server inheritance."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._definitions: dict[str, ConfigDefinition] = {d.key: d for d in BUILTIN_DEFINITIONS}
        self._listeners: dict[str, list[Callable[[str, Any], None]]] = {}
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
                CREATE TABLE IF NOT EXISTS cfg_values (
                    scope TEXT NOT NULL,
                    key TEXT NOT NULL,
                    value_json TEXT NOT NULL,
                    version INTEGER NOT NULL DEFAULT 1,
                    updated_by TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (scope, key)
                );
                CREATE TABLE IF NOT EXISTS cfg_versions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    scope TEXT NOT NULL,
                    key TEXT NOT NULL,
                    version INTEGER NOT NULL,
                    old_value_json TEXT NOT NULL,
                    new_value_json TEXT NOT NULL,
                    actor_id TEXT NOT NULL,
                    reason TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_cfg_versions ON cfg_versions(scope, key, version DESC);
                """
            )

    def register_listener(self, key: str, callback: Callable[[str, Any], None]) -> None:
        self._listeners.setdefault(key, []).append(callback)

    def _validate(self, key: str, value: Any) -> Any:
        defn = self._definitions.get(key)
        if not defn:
            raise ConfigValidationError(f"Unknown configuration key: {key}")
        if defn.data_type == "bool":
            if not isinstance(value, bool):
                raise ConfigValidationError(f"{key} must be a boolean.")
        elif defn.data_type == "int":
            if isinstance(value, bool) or not isinstance(value, int):
                raise ConfigValidationError(f"{key} must be an integer.")
            if defn.min_val is not None and value < defn.min_val:
                raise ConfigValidationError(f"{key} must be >= {defn.min_val}.")
            if defn.max_val is not None and value > defn.max_val:
                raise ConfigValidationError(f"{key} must be <= {defn.max_val}.")
        elif defn.data_type == "str":
            if not isinstance(value, str) or not value.strip():
                raise ConfigValidationError(f"{key} must be a non-empty string.")
        elif defn.data_type == "enum":
            if value not in defn.choices:
                raise ConfigValidationError(f"{key} must be one of {defn.choices}.")
        return value

    def get(self, key: str, scope: str = "global") -> Any:
        defn = self._definitions.get(key)
        if not defn:
            raise ConfigValidationError(f"Unknown configuration key: {key}")
        with self._connect() as conn:
            if scope != "global":
                row = conn.execute("SELECT value_json FROM cfg_values WHERE scope = ? AND key = ?", (scope, key)).fetchone()
                if row:
                    return json.loads(row["value_json"])
            g_row = conn.execute("SELECT value_json FROM cfg_values WHERE scope = 'global' AND key = ?", (key,)).fetchone()
            if g_row:
                return json.loads(g_row["value_json"])
        return defn.default

    def set(self, key: str, value: Any, scope: str = "global", actor_id: int | str = 0, reason: str = "", is_bot_owner: bool = False) -> dict[str, Any]:
        defn = self._definitions.get(key)
        if not defn:
            raise ConfigValidationError(f"Unknown configuration key: {key}")
        if (scope == "global" or defn.global_only) and not is_bot_owner:
            raise ConfigScopeError(f"Only Bot Owner can modify global setting: {key}")
        validated = self._validate(key, value)
        old_val = self.get(key, scope=scope)
        now = datetime.now(timezone.utc).isoformat()

        with self._connect() as conn:
            row = conn.execute("SELECT version FROM cfg_values WHERE scope = ? AND key = ?", (scope, key)).fetchone()
            new_ver = (int(row["version"]) + 1) if row else 1
            conn.execute(
                "INSERT OR REPLACE INTO cfg_values (scope, key, value_json, version, updated_by, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                (scope, key, json.dumps(validated), new_ver, str(actor_id), now),
            )
            conn.execute(
                "INSERT INTO cfg_versions (scope, key, version, old_value_json, new_value_json, actor_id, reason, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (scope, key, new_ver, json.dumps(old_val), json.dumps(validated), str(actor_id), reason, now),
            )

        for cb in self._listeners.get(key, []):
            cb(scope, validated)

        return {"key": key, "scope": scope, "value": validated, "version": new_ver, "requires_restart": defn.requires_restart}

    def rollback(self, key: str, target_version: int, scope: str = "global", actor_id: int | str = 0, is_bot_owner: bool = False) -> dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT new_value_json FROM cfg_versions WHERE scope = ? AND key = ? AND version = ?",
                (scope, key, target_version),
            ).fetchone()
        if not row:
            raise ConfigValidationError(f"Version {target_version} not found for {key} in {scope}.")
        return self.set(key, json.loads(row["new_value_json"]), scope=scope, actor_id=actor_id, reason=f"rollback_to_v{target_version}", is_bot_owner=is_bot_owner)

    def get_history(self, key: str, scope: str = "global", limit: int = 20) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM cfg_versions WHERE scope = ? AND key = ? ORDER BY version DESC LIMIT ?",
                (scope, key, limit),
            ).fetchall()
        return [dict(r) for r in rows]

    def preview_profile(self, profile_name: str, scope: str = "global") -> dict[str, Any]:
        profile = BUILTIN_PROFILES.get(profile_name)
        if not profile:
            raise ConfigValidationError(f"Unknown profile: {profile_name}")
        changes = [{"key": k, "current": self.get(k, scope=scope), "proposed": v} for k, v in profile.items()]
        return {"profile": profile_name, "scope": scope, "changes": changes}
