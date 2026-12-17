"""KROVEX Advanced Global Command & Feature Management V2."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional


class FeatureManagementError(Exception):
    """Base error for feature and module management."""


class FeatureDependencyError(FeatureManagementError):
    """Raised when disabling a module would break active dependent modules."""


class EssentialModuleError(FeatureManagementError):
    """Raised when attempting to disable an essential safety/recovery module without confirmation."""


BUILTIN_MODULES: list[dict[str, Any]] = [
    {"module_id": "security", "name": "Security & Anti-Nuke", "category": "Security", "essential": True, "dependencies": []},
    {"module_id": "vault", "name": "Vault & Disaster Recovery", "category": "Vault", "essential": True, "dependencies": []},
    {"module_id": "moderation", "name": "Moderation", "category": "Moderation", "essential": True, "dependencies": []},
    {"module_id": "notifications", "name": "Notification Hub", "category": "Notifications", "essential": False, "dependencies": []},
    {"module_id": "tickets", "name": "Tickets & Support", "category": "Tickets", "essential": False, "dependencies": ["notifications"]},
    {"module_id": "automation", "name": "Workflow Automation", "category": "Automation", "essential": False, "dependencies": ["notifications"]},
    {"module_id": "ai_soul", "name": "SOUL AI & Router", "category": "AI", "essential": False, "dependencies": []},
    {"module_id": "music", "name": "Music V2", "category": "Music", "essential": False, "dependencies": []},
    {"module_id": "analytics", "name": "Analytics & BI", "category": "Analytics", "essential": False, "dependencies": []},
]


class FeatureManagementService:
    """Centralized global & per-server feature/module registry with dependency & precedence enforcement."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.executescript(
                """
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS fm_modules (
                    module_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    category TEXT NOT NULL,
                    essential INTEGER NOT NULL DEFAULT 0,
                    dependencies_json TEXT NOT NULL DEFAULT '[]',
                    enabled INTEGER NOT NULL DEFAULT 1,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS fm_server_overrides (
                    guild_id TEXT NOT NULL,
                    module_id TEXT NOT NULL,
                    enabled INTEGER NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (guild_id, module_id)
                );
                CREATE TABLE IF NOT EXISTS fm_audit_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    actor_id TEXT NOT NULL,
                    scope TEXT NOT NULL,
                    module_id TEXT NOT NULL,
                    action TEXT NOT NULL,
                    details TEXT NOT NULL DEFAULT ''
                );
                """
            )
            for m in BUILTIN_MODULES:
                conn.execute(
                    "INSERT OR IGNORE INTO fm_modules (module_id, name, category, essential, dependencies_json, enabled, updated_at) VALUES (?, ?, ?, ?, ?, 1, ?)",
                    (m["module_id"], m["name"], m["category"], 1 if m["essential"] else 0, json.dumps(m["dependencies"]), now),
                )

    def _audit(self, actor_id: int | str, scope: str, module_id: str, action: str, details: str = "") -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO fm_audit_log (timestamp, actor_id, scope, module_id, action, details) VALUES (?, ?, ?, ?, ?, ?)",
                (datetime.now(timezone.utc).isoformat(), str(actor_id), scope, module_id, action, details),
            )

    def is_enabled(self, module_id: str, guild_id: str = "global") -> bool:
        with self._connect() as conn:
            mod = conn.execute("SELECT enabled FROM fm_modules WHERE module_id = ?", (module_id,)).fetchone()
            if not mod or not mod["enabled"]:
                return False  # Global disable always takes precedence
            if guild_id != "global":
                ovr = conn.execute("SELECT enabled FROM fm_server_overrides WHERE guild_id = ? AND module_id = ?", (str(guild_id), module_id)).fetchone()
                if ovr is not None:
                    return bool(ovr["enabled"])
        return True

    def get_dependents(self, module_id: str) -> list[str]:
        with self._connect() as conn:
            rows = conn.execute("SELECT module_id, dependencies_json FROM fm_modules WHERE enabled = 1").fetchall()
        return [r["module_id"] for r in rows if module_id in json.loads(r["dependencies_json"])]

    def set_global_enabled(self, module_id: str, enabled: bool, actor_id: int | str = 0, confirm_essential: bool = False) -> dict[str, Any]:
        with self._connect() as conn:
            mod = conn.execute("SELECT * FROM fm_modules WHERE module_id = ?", (module_id,)).fetchone()
            if not mod:
                raise FeatureManagementError(f"Unknown module: {module_id}")
            if not enabled:
                if mod["essential"] and not confirm_essential:
                    raise EssentialModuleError(f"Module '{module_id}' is essential and requires explicit confirmation to disable.")
                deps = self.get_dependents(module_id)
                if deps:
                    raise FeatureDependencyError(f"Cannot disable '{module_id}': required by active modules {deps}.")
            conn.execute("UPDATE fm_modules SET enabled = ?, updated_at = ? WHERE module_id = ?", (1 if enabled else 0, datetime.now(timezone.utc).isoformat(), module_id))
        self._audit(actor_id, "global", module_id, "enable" if enabled else "disable")
        return {"module_id": module_id, "scope": "global", "enabled": enabled}

    def set_server_enabled(self, guild_id: str, module_id: str, enabled: bool, actor_id: int | str = 0) -> dict[str, Any]:
        if enabled and not self.is_enabled(module_id, "global"):
            raise FeatureManagementError(f"Module '{module_id}' is disabled globally by the Bot Owner.")
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO fm_server_overrides (guild_id, module_id, enabled, updated_at) VALUES (?, ?, ?, ?)",
                (str(guild_id), module_id, 1 if enabled else 0, datetime.now(timezone.utc).isoformat()),
            )
        self._audit(actor_id, str(guild_id), module_id, "enable" if enabled else "disable")
        return {"module_id": module_id, "scope": str(guild_id), "enabled": enabled}

    def list_modules(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM fm_modules ORDER BY category, name").fetchall()
        return [dict(r) for r in rows]
