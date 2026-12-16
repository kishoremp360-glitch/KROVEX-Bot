"""KROVEX Advanced User Profile & Personalization V2."""

from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlparse

APPROVED_ACCENTS = {"#7C3AED", "#06B6D4", "#10B981", "#F59E0B", "#EF4444", "#6366F1"}
VALID_VISIBILITY = {"public", "server_members", "private"}
VALID_LAYOUTS = {"standard", "compact", "showcase"}


class ProfileValidationError(Exception):
    """Raised when profile input fails sanitization, palette, or URL validation."""


class ProfilePrivacyError(Exception):
    """Raised when a viewer is not authorized to access a private profile."""


class UserProfileService:
    """Centralized, privacy-controlled user profile and personalization service."""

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
                CREATE TABLE IF NOT EXISTS user_profiles (
                    user_id TEXT PRIMARY KEY,
                    display_name TEXT NOT NULL DEFAULT '',
                    bio TEXT NOT NULL DEFAULT '',
                    accent_color TEXT NOT NULL DEFAULT '#7C3AED',
                    layout TEXT NOT NULL DEFAULT 'standard',
                    links_json TEXT NOT NULL DEFAULT '[]',
                    featured_badges_json TEXT NOT NULL DEFAULT '[]',
                    visibility TEXT NOT NULL DEFAULT 'server_members',
                    language TEXT NOT NULL DEFAULT 'en',
                    ai_personalization INTEGER NOT NULL DEFAULT 1,
                    favorite_modules_json TEXT NOT NULL DEFAULT '[]',
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS user_server_profiles (
                    guild_id TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    nickname_note TEXT NOT NULL DEFAULT '',
                    shortcuts_json TEXT NOT NULL DEFAULT '[]',
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (guild_id, user_id)
                );
                """
            )

    @staticmethod
    def _sanitize_text(text: str, max_len: int = 300) -> str:
        cleaned = re.sub(r"<[^>]+>", "", text or "")
        return cleaned.strip()[:max_len]

    @staticmethod
    def _validate_links(links: list[str]) -> list[str]:
        validated: list[str] = []
        for url in links[:5]:
            parsed = urlparse(url.strip())
            if parsed.scheme != "https" or not parsed.hostname:
                raise ProfileValidationError(f"Profile link must use HTTPS: {url}")
            validated.append(url.strip())
        return validated

    def update_profile(
        self,
        user_id: int | str,
        display_name: Optional[str] = None,
        bio: Optional[str] = None,
        accent_color: Optional[str] = None,
        layout: Optional[str] = None,
        visibility: Optional[str] = None,
        links: Optional[list[str]] = None,
        language: Optional[str] = None,
        ai_personalization: Optional[bool] = None,
        favorite_modules: Optional[list[str]] = None,
    ) -> dict[str, Any]:
        uid = str(user_id)
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            existing = conn.execute("SELECT * FROM user_profiles WHERE user_id = ?", (uid,)).fetchone()
            cur = dict(existing) if existing else {
                "user_id": uid,
                "display_name": "",
                "bio": "",
                "accent_color": "#7C3AED",
                "layout": "standard",
                "links_json": "[]",
                "featured_badges_json": "[]",
                "visibility": "server_members",
                "language": "en",
                "ai_personalization": 1,
                "favorite_modules_json": "[]",
            }

            if accent_color is not None:
                if accent_color not in APPROVED_ACCENTS:
                    raise ProfileValidationError(f"Accent color {accent_color} is not in the approved palette.")
                cur["accent_color"] = accent_color
            if layout is not None:
                if layout not in VALID_LAYOUTS:
                    raise ProfileValidationError(f"Invalid layout: {layout}")
                cur["layout"] = layout
            if visibility is not None:
                if visibility not in VALID_VISIBILITY:
                    raise ProfileValidationError(f"Invalid visibility: {visibility}")
                cur["visibility"] = visibility
            if display_name is not None:
                cur["display_name"] = self._sanitize_text(display_name, 64)
            if bio is not None:
                cur["bio"] = self._sanitize_text(bio, 300)
            if links is not None:
                cur["links_json"] = json.dumps(self._validate_links(links))
            if language is not None:
                cur["language"] = self._sanitize_text(language, 10) or "en"
            if ai_personalization is not None:
                cur["ai_personalization"] = 1 if ai_personalization else 0
            if favorite_modules is not None:
                cur["favorite_modules_json"] = json.dumps([self._sanitize_text(m, 32) for m in favorite_modules[:10]])

            conn.execute(
                """
                INSERT OR REPLACE INTO user_profiles
                (user_id, display_name, bio, accent_color, layout, links_json, featured_badges_json,
                 visibility, language, ai_personalization, favorite_modules_json, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    uid,
                    cur["display_name"],
                    cur["bio"],
                    cur["accent_color"],
                    cur["layout"],
                    cur["links_json"],
                    cur["featured_badges_json"],
                    cur["visibility"],
                    cur["language"],
                    cur["ai_personalization"],
                    cur["favorite_modules_json"],
                    now,
                ),
            )
        return self.get_profile(uid, viewer_id=uid, same_server=True)

    def get_profile(self, target_user_id: int | str, viewer_id: int | str, same_server: bool = False) -> dict[str, Any]:
        uid = str(target_user_id)
        vid = str(viewer_id)
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM user_profiles WHERE user_id = ?", (uid,)).fetchone()
        if not row:
            return {"user_id": uid, "visibility": "server_members", "bio": "", "accent_color": "#7C3AED", "exists": False}

        vis = row["visibility"]
        if uid != vid:
            if vis == "private":
                raise ProfilePrivacyError("This profile is private.")
            if vis == "server_members" and not same_server:
                raise ProfilePrivacyError("This profile is visible only to server members.")

        data = dict(row)
        data["links"] = json.loads(data.pop("links_json"))
        data["featured_badges"] = json.loads(data.pop("featured_badges_json"))
        data["favorite_modules"] = json.loads(data.pop("favorite_modules_json"))
        data["ai_personalization"] = bool(data["ai_personalization"])
        data["exists"] = True
        return data

    def search_profiles(self, query: str, limit: int = 20) -> list[dict[str, Any]]:
        q = f"%{query.strip()}%"
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT user_id, display_name, bio, accent_color, visibility FROM user_profiles WHERE visibility != 'private' AND (display_name LIKE ? OR bio LIKE ?) LIMIT ?",
                (q, q, limit),
            ).fetchall()
        return [dict(r) for r in rows]

    def export_user_data(self, user_id: int | str) -> dict[str, Any]:
        uid = str(user_id)
        profile = self.get_profile(uid, viewer_id=uid, same_server=True)
        with self._connect() as conn:
            srv_rows = conn.execute("SELECT * FROM user_server_profiles WHERE user_id = ?", (uid,)).fetchall()
        return {"profile": profile, "server_profiles": [dict(r) for r in srv_rows]}

    def reset_profile(self, user_id: int | str) -> None:
        uid = str(user_id)
        with self._connect() as conn:
            conn.execute("DELETE FROM user_profiles WHERE user_id = ?", (uid,))
            conn.execute("DELETE FROM user_server_profiles WHERE user_id = ?", (uid,))
