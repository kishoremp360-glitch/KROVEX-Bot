"""KROVEX Complete Command Naming Cleanup & Missing Command Registry V2."""

from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DISCORD_NAME_RE = re.compile(r"^[a-z0-9_-]{1,32}$")

CANONICAL_COMMAND_MAP: list[dict[str, Any]] = [
    {"old_name": "adminautomod", "new_name": "automod", "category": "Moderation", "aliases": ["am", "adminautomod"], "owner_only": False},
    {"old_name": "securitysecuritystatus", "new_name": "security status", "category": "Security", "aliases": ["secstatus"], "owner_only": False},
    {"old_name": "servermanagement", "new_name": "server", "category": "Server", "aliases": ["srv", "servermanagement"], "owner_only": False},
    {"old_name": "userinformation", "new_name": "userinfo", "category": "Utility", "aliases": ["ui", "whois", "userinformation"], "owner_only": False},
    {"old_name": "membermanagement", "new_name": "member", "category": "Moderation", "aliases": ["mem", "membermanagement"], "owner_only": False},
    {"old_name": "ticketmanagement", "new_name": "ticket", "category": "Tickets", "aliases": ["tkt", "ticketmanagement"], "owner_only": False},
    {"old_name": "musicplayer", "new_name": "play", "category": "Music", "aliases": ["p", "musicplayer"], "owner_only": False},
    {"old_name": "botinformation", "new_name": "botinfo", "category": "General", "aliases": ["about", "botinformation"], "owner_only": False},
    {"old_name": "ownercommands", "new_name": "commands", "category": "Owner", "aliases": ["cmds", "ownercommands"], "owner_only": True},
    {"old_name": "serverconfiguration", "new_name": "config", "category": "Server", "aliases": ["cfg", "serverconfiguration"], "owner_only": False},
]


class CommandCollisionError(Exception):
    """Raised when a command name or alias collides with an existing registration."""


class CommandCleanupService:
    """Centralized command naming cleanup, alias compatibility, and help-menu registry."""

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
                CREATE TABLE IF NOT EXISTS cmd_cleanup_map (
                    new_name TEXT PRIMARY KEY,
                    old_name TEXT NOT NULL,
                    category TEXT NOT NULL,
                    aliases_json TEXT NOT NULL,
                    owner_only INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL
                );
                """
            )
            for item in CANONICAL_COMMAND_MAP:
                conn.execute(
                    "INSERT OR IGNORE INTO cmd_cleanup_map (new_name, old_name, category, aliases_json, owner_only, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (item["new_name"], item["old_name"], item["category"], json.dumps(item["aliases"]), 1 if item["owner_only"] else 0, now),
                )

    @staticmethod
    def validate_slash_name(name: str) -> str:
        root = name.strip().split()[0]
        if not DISCORD_NAME_RE.match(root):
            raise ValueError(f"Invalid Discord command name: {name}")
        return name.strip()

    def register_or_rename(self, old_name: str, new_name: str, category: str, aliases: list[str], owner_only: bool = False) -> dict[str, Any]:
        clean_new = self.validate_slash_name(new_name)
        with self._connect() as conn:
            existing = conn.execute("SELECT new_name, aliases_json FROM cmd_cleanup_map WHERE new_name != ?", (clean_new,)).fetchall()
            used_aliases = {a for r in existing for a in json.loads(r["aliases_json"])}
            for a in aliases:
                if a in used_aliases:
                    raise CommandCollisionError(f"Alias '{a}' collides with another command.")
            conn.execute(
                "INSERT OR REPLACE INTO cmd_cleanup_map (new_name, old_name, category, aliases_json, owner_only, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                (clean_new, old_name, category, json.dumps(aliases), 1 if owner_only else 0, datetime.now(timezone.utc).isoformat()),
            )
        return {"old_name": old_name, "new_name": clean_new, "aliases": aliases}

    def get_help_entries(self, is_bot_owner: bool = False) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM cmd_cleanup_map ORDER BY category, new_name").fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            if r["owner_only"] and not is_bot_owner:
                continue
            d = dict(r)
            d["aliases"] = json.loads(d.pop("aliases_json"))
            out.append(d)
        return out
