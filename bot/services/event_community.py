"""KROVEX Advanced Event & Community Experience V2."""

from __future__ import annotations

import json
import secrets
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

EVENT_CATEGORIES = {
    "community_hangout",
    "gaming_session",
    "tournament",
    "study_session",
    "voice_event",
    "movie_night",
    "music_session",
    "qa_session",
    "giveaway",
    "official_announcement",
}


class EventError(Exception):
    """Base error for event & tournament operations."""


class EventCommunityService:
    """Centralized, guild-isolated event, RSVP/waitlist, attendance, and tournament service."""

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
                CREATE TABLE IF NOT EXISTS events (
                    event_id TEXT PRIMARY KEY,
                    guild_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    category TEXT NOT NULL,
                    start_time TEXT NOT NULL,
                    end_time TEXT NOT NULL DEFAULT '',
                    timezone TEXT NOT NULL DEFAULT 'UTC',
                    organizer_id TEXT NOT NULL,
                    capacity INTEGER NOT NULL DEFAULT 0,
                    channel_id TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'scheduled',
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_events_guild ON events(guild_id, start_time);

                CREATE TABLE IF NOT EXISTS event_registrations (
                    event_id TEXT NOT NULL,
                    guild_id TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    registered_at TEXT NOT NULL,
                    PRIMARY KEY (event_id, user_id)
                );

                CREATE TABLE IF NOT EXISTS event_attendance (
                    event_id TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    checked_in_by TEXT NOT NULL,
                    checked_in_at TEXT NOT NULL,
                    PRIMARY KEY (event_id, user_id)
                );

                CREATE TABLE IF NOT EXISTS tournaments (
                    tournament_id TEXT PRIMARY KEY,
                    guild_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    format TEXT NOT NULL DEFAULT 'single_elimination',
                    organizer_id TEXT NOT NULL,
                    participants_json TEXT NOT NULL DEFAULT '[]',
                    status TEXT NOT NULL DEFAULT 'open',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS tournament_matches (
                    match_id TEXT PRIMARY KEY,
                    tournament_id TEXT NOT NULL,
                    round_num INTEGER NOT NULL,
                    player1_id TEXT NOT NULL,
                    player2_id TEXT NOT NULL,
                    winner_id TEXT NOT NULL DEFAULT '',
                    verified_by TEXT NOT NULL DEFAULT ''
                );
                """
            )

    def create_event(
        self,
        guild_id: str,
        name: str,
        category: str,
        start_time: str,
        organizer_id: int | str,
        capacity: int = 0,
        description: str = "",
        tz_name: str = "UTC",
        channel_id: str = "",
    ) -> dict[str, Any]:
        event_id = f"evt_{secrets.token_hex(6)}"
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO events
                (event_id, guild_id, name, description, category, start_time, timezone, organizer_id, capacity, channel_id, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'scheduled', ?)
                """,
                (event_id, str(guild_id), name.strip()[:120], description.strip()[:1000], category, start_time, tz_name, str(organizer_id), max(0, int(capacity)), str(channel_id), now),
            )
        return self.get_event(guild_id, event_id)  # type: ignore[return-value]

    def get_event(self, guild_id: str, event_id: str) -> Optional[dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM events WHERE guild_id = ? AND event_id = ?", (str(guild_id), event_id)).fetchone()
        return dict(row) if row else None

    def list_events(self, guild_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM events WHERE guild_id = ? ORDER BY start_time ASC", (str(guild_id),)).fetchall()
        return [dict(r) for r in rows]

    def register_user(self, guild_id: str, event_id: str, user_id: int | str) -> dict[str, Any]:
        evt = self.get_event(guild_id, event_id)
        if not evt:
            raise EventError("Event not found in this server.")
        if evt["status"] == "cancelled":
            raise EventError("Event is cancelled.")

        uid = str(user_id)
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            existing = conn.execute("SELECT status FROM event_registrations WHERE event_id = ? AND user_id = ?", (event_id, uid)).fetchone()
            if existing:
                raise EventError(f"User already registered with status '{existing['status']}'.")

            going_count = conn.execute("SELECT COUNT(*) FROM event_registrations WHERE event_id = ? AND status = 'going'", (event_id,)).fetchone()[0]
            cap = int(evt["capacity"])
            rsvp_status = "waitlist" if (cap > 0 and going_count >= cap) else "going"
            conn.execute(
                "INSERT INTO event_registrations (event_id, guild_id, user_id, status, registered_at) VALUES (?, ?, ?, ?, ?)",
                (event_id, str(guild_id), uid, rsvp_status, now),
            )
        return {"event_id": event_id, "user_id": uid, "status": rsvp_status}

    def leave_event(self, guild_id: str, event_id: str, user_id: int | str) -> dict[str, Any]:
        uid = str(user_id)
        promoted_user: Optional[str] = None
        with self._connect() as conn:
            row = conn.execute("SELECT status FROM event_registrations WHERE event_id = ? AND guild_id = ? AND user_id = ?", (event_id, str(guild_id), uid)).fetchone()
            if not row:
                raise EventError("Registration not found.")
            was_going = row["status"] == "going"
            conn.execute("DELETE FROM event_registrations WHERE event_id = ? AND user_id = ?", (event_id, uid))
            if was_going:
                nxt = conn.execute(
                    "SELECT user_id FROM event_registrations WHERE event_id = ? AND status = 'waitlist' ORDER BY registered_at ASC LIMIT 1",
                    (event_id,),
                ).fetchone()
                if nxt:
                    promoted_user = nxt["user_id"]
                    conn.execute("UPDATE event_registrations SET status = 'going' WHERE event_id = ? AND user_id = ?", (event_id, promoted_user))
        return {"event_id": event_id, "removed": uid, "promoted_user": promoted_user}

    def check_in(self, guild_id: str, event_id: str, user_id: int | str, checked_in_by: int | str) -> dict[str, Any]:
        if not self.get_event(guild_id, event_id):
            raise EventError("Event not found.")
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO event_attendance (event_id, user_id, checked_in_by, checked_in_at) VALUES (?, ?, ?, ?)",
                (event_id, str(user_id), str(checked_in_by), now),
            )
        return {"event_id": event_id, "user_id": str(user_id), "checked_in": True}

    def create_tournament_bracket(self, guild_id: str, name: str, organizer_id: int | str, participants: list[str]) -> dict[str, Any]:
        if len(participants) < 2:
            raise EventError("At least 2 participants are required.")
        t_id = f"trn_{secrets.token_hex(5)}"
        now = datetime.now(timezone.utc).isoformat()
        matches: list[dict[str, Any]] = []
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO tournaments (tournament_id, guild_id, name, organizer_id, participants_json, status, created_at) VALUES (?, ?, ?, ?, ?, 'active', ?)",
                (t_id, str(guild_id), name.strip()[:100], str(organizer_id), json.dumps(participants), now),
            )
            for i in range(0, len(participants) - 1, 2):
                m_id = f"m_{secrets.token_hex(4)}"
                p1, p2 = participants[i], participants[i + 1]
                conn.execute(
                    "INSERT INTO tournament_matches (match_id, tournament_id, round_num, player1_id, player2_id) VALUES (?, ?, 1, ?, ?)",
                    (m_id, t_id, p1, p2),
                )
                matches.append({"match_id": m_id, "player1": p1, "player2": p2})
        return {"tournament_id": t_id, "matches": matches}
