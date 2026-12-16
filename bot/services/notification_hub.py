"""KROVEX Advanced Notification & Communication Hub V2."""

from __future__ import annotations

import ipaddress
import json
import re
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Optional
from urllib.parse import urlparse

VALID_CATEGORIES = {"security", "moderation", "support", "bot_operations", "community", "owner"}
VALID_PRIORITIES = {"critical": 5, "high": 4, "normal": 3, "low": 2, "informational": 1}


class NotificationSecurityError(Exception):
    """Raised when a webhook URL fails SSRF validation or payload violates security rules."""


class NotificationHubService:
    """Centralized, persistent, priority-aware notification and delivery engine."""

    def __init__(self, db_path: Path, cooldown_seconds: int = 300) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.cooldown_seconds = max(0, int(cooldown_seconds))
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
                CREATE TABLE IF NOT EXISTS notif_messages (
                    notif_id TEXT PRIMARY KEY,
                    guild_id TEXT NOT NULL,
                    recipient_id TEXT NOT NULL,
                    category TEXT NOT NULL,
                    priority TEXT NOT NULL,
                    title TEXT NOT NULL,
                    body TEXT NOT NULL,
                    dedupe_key TEXT NOT NULL DEFAULT '',
                    grouped_count INTEGER NOT NULL DEFAULT 1,
                    is_read INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    expires_at TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_notif_recipient ON notif_messages(guild_id, recipient_id, is_read, created_at DESC);

                CREATE TABLE IF NOT EXISTS notif_deliveries (
                    delivery_id TEXT PRIMARY KEY,
                    notif_id TEXT NOT NULL,
                    channel TEXT NOT NULL,
                    status TEXT NOT NULL,
                    attempts INTEGER NOT NULL DEFAULT 1,
                    last_error TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS notif_preferences (
                    guild_id TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    min_priority TEXT NOT NULL DEFAULT 'informational',
                    quiet_start_hour INTEGER,
                    quiet_end_hour INTEGER,
                    channels_json TEXT NOT NULL DEFAULT '["dashboard"]',
                    PRIMARY KEY (guild_id, user_id)
                );

                CREATE TABLE IF NOT EXISTS notif_templates (
                    guild_id TEXT NOT NULL,
                    template_key TEXT NOT NULL,
                    title_tpl TEXT NOT NULL,
                    body_tpl TEXT NOT NULL,
                    PRIMARY KEY (guild_id, template_key)
                );
                """
            )

    @staticmethod
    def sanitize_text(text: str) -> str:
        """Strip mass-mention injections and redact common secret patterns."""
        cleaned = text.replace("@everyone", "@\u200beveryone").replace("@here", "@\u200bhere")
        cleaned = re.sub(r"(?i)(token|password|secret|api_key)\s*[:=]\s*\S+", r"\1=[REDACTED]", cleaned)
        return cleaned

    @staticmethod
    def validate_webhook_url(url: str) -> str:
        """Enforce HTTPS and block localhost/private/link-local SSRF targets."""
        parsed = urlparse(url.strip())
        if parsed.scheme != "https" or not parsed.hostname:
            raise NotificationSecurityError("Webhook URL must use HTTPS with a valid hostname.")
        host = parsed.hostname.lower()
        if host in {"localhost", "127.0.0.1", "::1"} or host.endswith(".local"):
            raise NotificationSecurityError(f"Unsafe webhook host rejected: {host}")
        try:
            ip = ipaddress.ip_address(host)
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
                raise NotificationSecurityError(f"Private/reserved webhook IP rejected: {host}")
        except ValueError:
            pass
        return url.strip()

    def set_preferences(
        self,
        guild_id: str,
        user_id: int | str,
        min_priority: str = "informational",
        quiet_start_hour: Optional[int] = None,
        quiet_end_hour: Optional[int] = None,
        channels: Optional[list[str]] = None,
    ) -> None:
        if min_priority not in VALID_PRIORITIES:
            raise ValueError(f"Invalid priority: {min_priority}")
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO notif_preferences
                (guild_id, user_id, min_priority, quiet_start_hour, quiet_end_hour, channels_json)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (str(guild_id), str(user_id), min_priority, quiet_start_hour, quiet_end_hour, json.dumps(channels or ["dashboard"])),
            )

    def _is_quiet_hours(self, pref: Optional[sqlite3.Row], now_hour: int) -> bool:
        if not pref or pref["quiet_start_hour"] is None or pref["quiet_end_hour"] is None:
            return False
        start, end = int(pref["quiet_start_hour"]), int(pref["quiet_end_hour"])
        if start <= end:
            return start <= now_hour < end
        return now_hour >= start or now_hour < end

    async def send_notification(
        self,
        guild_id: str,
        recipient_id: int | str,
        category: str,
        priority: str,
        title: str,
        body: str,
        dedupe_key: str = "",
        channels: Optional[list[str]] = None,
        delivery_fn: Optional[Callable[[str, dict[str, Any]], bool]] = None,
        now: Optional[datetime] = None,
    ) -> dict[str, Any]:
        if category not in VALID_CATEGORIES:
            raise ValueError(f"Invalid category: {category}")
        if priority not in VALID_PRIORITIES:
            raise ValueError(f"Invalid priority: {priority}")

        now_dt = now or datetime.now(timezone.utc)
        safe_title = self.sanitize_text(title)[:200]
        safe_body = self.sanitize_text(body)[:2000]

        with self._connect() as conn:
            pref = conn.execute(
                "SELECT * FROM notif_preferences WHERE guild_id = ? AND user_id = ?",
                (str(guild_id), str(recipient_id)),
            ).fetchone()

            # Critical alerts bypass quiet hours and min_priority suppression
            if priority != "critical" and pref:
                if VALID_PRIORITIES[priority] < VALID_PRIORITIES.get(pref["min_priority"], 1):
                    return {"status": "suppressed", "reason": "below_min_priority"}
                if self._is_quiet_hours(pref, now_dt.hour):
                    return {"status": "suppressed", "reason": "quiet_hours"}

            if dedupe_key and self.cooldown_seconds > 0:
                cutoff = (now_dt - timedelta(seconds=self.cooldown_seconds)).isoformat()
                existing = conn.execute(
                    "SELECT notif_id, grouped_count FROM notif_messages WHERE guild_id = ? AND recipient_id = ? AND dedupe_key = ? AND created_at >= ?",
                    (str(guild_id), str(recipient_id), dedupe_key, cutoff),
                ).fetchone()
                if existing:
                    conn.execute(
                        "UPDATE notif_messages SET grouped_count = grouped_count + 1 WHERE notif_id = ?",
                        (existing["notif_id"],),
                    )
                    return {"status": "grouped", "notif_id": existing["notif_id"], "grouped_count": existing["grouped_count"] + 1}

            notif_id = f"ntf_{secrets.token_hex(6)}"
            conn.execute(
                """
                INSERT INTO notif_messages
                (notif_id, guild_id, recipient_id, category, priority, title, body, dedupe_key, grouped_count, is_read, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, 0, ?)
                """,
                (notif_id, str(guild_id), str(recipient_id), category, priority, safe_title, safe_body, dedupe_key, now_dt.isoformat()),
            )

            target_channels = channels or (json.loads(pref["channels_json"]) if pref else ["dashboard"])
            deliveries: list[dict[str, Any]] = []
            for ch in target_channels:
                ok = True if ch == "dashboard" else (bool(delivery_fn(ch, {"notif_id": notif_id, "title": safe_title, "body": safe_body})) if delivery_fn else False)
                status = "delivered" if ok else "failed"
                err = "" if ok else "Provider rejected or unavailable"
                d_id = f"dlv_{secrets.token_hex(5)}"
                conn.execute(
                    "INSERT INTO notif_deliveries (delivery_id, notif_id, channel, status, attempts, last_error, updated_at) VALUES (?, ?, ?, ?, 1, ?, ?)",
                    (d_id, notif_id, ch, status, err, now_dt.isoformat()),
                )
                deliveries.append({"delivery_id": d_id, "channel": ch, "status": status})

        return {"status": "sent", "notif_id": notif_id, "deliveries": deliveries}

    def list_notifications(self, guild_id: str, recipient_id: int | str, unread_only: bool = False, limit: int = 50) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if unread_only:
                rows = conn.execute(
                    "SELECT * FROM notif_messages WHERE guild_id = ? AND recipient_id = ? AND is_read = 0 ORDER BY created_at DESC LIMIT ?",
                    (str(guild_id), str(recipient_id), limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM notif_messages WHERE guild_id = ? AND recipient_id = ? ORDER BY created_at DESC LIMIT ?",
                    (str(guild_id), str(recipient_id), limit),
                ).fetchall()
        return [dict(r) for r in rows]

    def mark_read(self, guild_id: str, recipient_id: int | str, notif_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE notif_messages SET is_read = 1 WHERE guild_id = ? AND recipient_id = ? AND notif_id = ?",
                (str(guild_id), str(recipient_id), notif_id),
            )
            return cur.rowcount > 0
