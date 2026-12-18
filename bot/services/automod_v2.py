"""KROVEX AutoMod V2 — Clean, Dashboard-Connected AutoMod Service."""

from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_RULES: dict[str, dict[str, Any]] = {
    "anti_spam": {"enabled": True, "threshold": 5, "action": "timeout"},
    "anti_links": {"enabled": False, "threshold": 1, "action": "delete"},
    "anti_invites": {"enabled": True, "threshold": 1, "action": "delete"},
    "anti_mentions": {"enabled": True, "threshold": 5, "action": "warn"},
    "bad_words": {"enabled": False, "threshold": 1, "action": "delete"},
    "anti_caps": {"enabled": False, "threshold": 70, "action": "delete"},
}
VALID_ACTIONS = {"delete", "warn", "timeout", "kick", "ban", "quarantine"}
MENTION_TOKEN_PATTERN = re.compile(
    r"<@(?:!?|&)\d+>|(?<!\w)@(?:everyone|here)\b",
    re.IGNORECASE,
)


class AutoModV2Service:
    """SQLite-backed AutoMod configuration, whitelist, and dry-run test service."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    @staticmethod
    def count_mentions(message: str) -> int:
        """Count user, role, and mass-mention tokens in raw Discord message text."""
        return len(MENTION_TOKEN_PATTERN.findall(message or ""))

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS automod_v2_config (
                    guild_id TEXT PRIMARY KEY,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    rules_json TEXT NOT NULL,
                    whitelist_roles_json TEXT NOT NULL DEFAULT '[]',
                    whitelist_channels_json TEXT NOT NULL DEFAULT '[]',
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS automod_v2_incidents (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    rule TEXT NOT NULL,
                    action TEXT NOT NULL,
                    outcome TEXT NOT NULL,
                    error TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_automod_inc_guild ON automod_v2_incidents(guild_id, id DESC);
                """
            )

    def get_config(self, guild_id: str) -> dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM automod_v2_config WHERE guild_id = ?", (str(guild_id),)).fetchone()
        if not row:
            return {
                "guild_id": str(guild_id),
                "enabled": True,
                "rules": {k: dict(v) for k, v in DEFAULT_RULES.items()},
                "whitelist_roles": [],
                "whitelist_channels": [],
            }
        return {
            "guild_id": str(guild_id),
            "enabled": bool(row["enabled"]) if "enabled" in row.keys() else True,
            "rules": json.loads(row["rules_json"]),
            "whitelist_roles": json.loads(row["whitelist_roles_json"]),
            "whitelist_channels": json.loads(row["whitelist_channels_json"]),
        }

    def _save_config(self, guild_id: str, cfg: dict[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO automod_v2_config
                (guild_id, enabled, rules_json, whitelist_roles_json, whitelist_channels_json, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    str(guild_id),
                    1 if cfg.get("enabled", True) else 0,
                    json.dumps(cfg["rules"]),
                    json.dumps(cfg["whitelist_roles"]),
                    json.dumps(cfg["whitelist_channels"]),
                    datetime.now(timezone.utc).isoformat(),
                ),
            )

    def toggle_rule(self, guild_id: str, rule: str, enabled: bool) -> dict[str, Any]:
        if rule != "all" and rule not in DEFAULT_RULES:
            raise ValueError(f"Unknown rule: {rule}")
        cfg = self.get_config(guild_id)
        targets = list(DEFAULT_RULES.keys()) if rule == "all" else [rule]
        for r in targets:
            cfg["rules"][r]["enabled"] = bool(enabled)
        self._save_config(guild_id, cfg)
        return {"enabled": bool(enabled)} if rule == "all" else cfg["rules"][rule]

    def configure_rule(self, guild_id: str, rule: str, threshold: int, action: str) -> dict[str, Any]:
        if rule != "all" and rule not in DEFAULT_RULES:
            raise ValueError(f"Unknown rule: {rule}")
        if action not in VALID_ACTIONS:
            raise ValueError(f"Invalid action: {action}")
        cfg = self.get_config(guild_id)
        targets = list(DEFAULT_RULES.keys()) if rule == "all" else [rule]
        for r in targets:
            cfg["rules"][r]["threshold"] = max(1, int(threshold))
            cfg["rules"][r]["action"] = action
        self._save_config(guild_id, cfg)
        return {"threshold": max(1, int(threshold)), "action": action} if rule == "all" else cfg["rules"][rule]

    def update_whitelist(self, guild_id: str, kind: str, target_id: str, add: bool) -> list[str]:
        cfg = self.get_config(guild_id)
        key = "whitelist_roles" if kind == "role" else "whitelist_channels"
        items: list[str] = cfg[key]
        tid = str(target_id)
        if add and tid not in items:
            items.append(tid)
        elif not add and tid in items:
            items.remove(tid)
        self._save_config(guild_id, cfg)
        return items

    def dry_run_test(self, guild_id: str, message: str) -> list[dict[str, Any]]:
        cfg = self.get_config(guild_id)
        triggered: list[dict[str, Any]] = []
        rules = cfg["rules"]
        if rules["anti_invites"]["enabled"] and ("discord.gg/" in message.lower() or "discord.com/invite/" in message.lower()):
            triggered.append({"rule": "anti_invites", "action": rules["anti_invites"]["action"]})
        if rules["anti_links"]["enabled"] and ("http://" in message.lower() or "https://" in message.lower()):
            triggered.append({"rule": "anti_links", "action": rules["anti_links"]["action"]})
        if (
            rules["anti_mentions"]["enabled"]
            and self.count_mentions(message) >= int(rules["anti_mentions"]["threshold"])
        ):
            triggered.append({"rule": "anti_mentions", "action": rules["anti_mentions"]["action"]})
        return triggered


    def set_guild_enabled(self, guild_id: str, enabled: bool) -> bool:
        cfg = self.get_config(guild_id)
        cfg["enabled"] = bool(enabled)
        self._save_config(guild_id, cfg)
        return cfg["enabled"]

    def reset_config(self, guild_id: str) -> dict[str, Any]:
        with self._connect() as conn:
            conn.execute("DELETE FROM automod_v2_config WHERE guild_id = ?", (str(guild_id),))
        return self.get_config(guild_id)

    def record_incident(self, guild_id: str, user_id: int | str, rule: str, action: str, outcome: str, error: str = "") -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO automod_v2_incidents (guild_id, user_id, rule, action, outcome, error, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (str(guild_id), str(user_id), rule, action, outcome, error[:300], datetime.now(timezone.utc).isoformat()),
            )

    def list_incidents(self, guild_id: str, limit: int = 20) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM automod_v2_incidents WHERE guild_id = ? ORDER BY id DESC LIMIT ?",
                (str(guild_id), limit),
            ).fetchall()
        return [dict(r) for r in rows]
