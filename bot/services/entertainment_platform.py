"""Phase 8 Gaming & Entertainment Service: Trivia Tournaments & Anime Watchlist."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

ANIME_RECOMMENDATIONS: List[Dict[str, str]] = [
    {"title": "Steins;Gate", "genre": "sci-fi", "note": "Time-travel thriller with unforgettable character arcs."},
    {"title": "Frieren: Beyond Journey's End", "genre": "fantasy", "note": "Reflective post-adventure fantasy masterpiece."},
    {"title": "Attack on Titan", "genre": "action", "note": "High-stakes tactical action and deep mystery."},
    {"title": "Bocchi the Rock!", "genre": "slice-of-life", "note": "Heartwarming comedy about an anxious guitarist."},
    {"title": "Death Note", "genre": "mystery", "note": "Cat-and-mouse psychological thriller."},
    {"title": "Cyberpunk: Edgerunners", "genre": "sci-fi", "note": "Kinetic neon sci-fi drama."},
    {"title": "Vinland Saga", "genre": "action", "note": "Historical epic about war, vengeance, and redemption."},
    {"title": "Mushishi", "genre": "mystery", "note": "Atmospheric supernatural folklore."},
]

ALLOWED_WATCHLIST_STATUSES = ("plan_to_watch", "watching", "completed")


class EntertainmentService:
    """Manages trivia tournaments and per-user anime watchlists in SQLite."""

    def __init__(self, db: Any) -> None:
        self.db = db

    async def create_tournament(
        self,
        guild_id: int,
        created_by: int,
        title: str,
        category: str = "general",
    ) -> int:
        cursor = await self.db.execute(
            "INSERT INTO trivia_tournaments (guild_id, title, category, created_by) VALUES (?, ?, ?, ?)",
            (guild_id, title.strip()[:120], category.strip()[:40], created_by),
        )
        rowid = getattr(cursor, "lastrowid", 0)
        return rowid if isinstance(rowid, int) else 0

    async def record_tournament_score(
        self,
        guild_id: int,
        tournament_id: int,
        user_id: int,
        *,
        points_delta: int = 10,
        correct_delta: int = 1,
    ) -> bool:
        t_row = await self.db.fetchone(
            "SELECT status FROM trivia_tournaments WHERE guild_id = ? AND id = ?",
            (guild_id, tournament_id),
        )
        if not t_row or t_row["status"] != "open":
            return False
        await self.db.execute(
            """INSERT INTO trivia_tournament_scores (tournament_id, user_id, points, correct_answers)
               VALUES (?, ?, ?, ?)
               ON CONFLICT(tournament_id, user_id) DO UPDATE SET
                   points = points + excluded.points,
                   correct_answers = correct_answers + excluded.correct_answers""",
            (tournament_id, user_id, points_delta, correct_delta),
        )
        return True

    async def get_tournament_standings(self, guild_id: int, tournament_id: int) -> Optional[Dict[str, Any]]:
        t_row = await self.db.fetchone(
            "SELECT * FROM trivia_tournaments WHERE guild_id = ? AND id = ?",
            (guild_id, tournament_id),
        )
        if not t_row:
            return None
        scores = await self.db.fetchall(
            "SELECT user_id, points, correct_answers FROM trivia_tournament_scores WHERE tournament_id = ? ORDER BY points DESC LIMIT 15",
            (tournament_id,),
        )
        return {**dict(t_row), "standings": [dict(r) for r in scores]}

    async def close_tournament(self, guild_id: int, tournament_id: int) -> bool:
        cursor = await self.db.execute(
            "UPDATE trivia_tournaments SET status = 'closed' WHERE guild_id = ? AND id = ? AND status = 'open'",
            (guild_id, tournament_id),
        )
        return bool(getattr(cursor, "rowcount", 0))

    async def add_to_watchlist(
        self,
        guild_id: int,
        user_id: int,
        title: str,
        *,
        status: str = "plan_to_watch",
        rating: Optional[int] = None,
    ) -> None:
        safe_status = status if status in ALLOWED_WATCHLIST_STATUSES else "plan_to_watch"
        safe_rating = max(1, min(10, int(rating))) if rating is not None else None
        await self.db.execute(
            """INSERT INTO anime_watchlist (guild_id, user_id, title, status, rating, updated_at)
               VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
               ON CONFLICT(guild_id, user_id, title) DO UPDATE SET
                   status = excluded.status,
                   rating = COALESCE(excluded.rating, anime_watchlist.rating),
                   updated_at = CURRENT_TIMESTAMP""",
            (guild_id, user_id, title.strip()[:120], safe_status, safe_rating),
        )

    async def list_watchlist(self, guild_id: int, user_id: int) -> List[Dict[str, Any]]:
        rows = await self.db.fetchall(
            "SELECT title, status, rating, updated_at FROM anime_watchlist WHERE guild_id = ? AND user_id = ? ORDER BY updated_at DESC LIMIT 25",
            (guild_id, user_id),
        )
        return [dict(r) for r in rows]

    async def remove_from_watchlist(self, guild_id: int, user_id: int, title: str) -> bool:
        cursor = await self.db.execute(
            "DELETE FROM anime_watchlist WHERE guild_id = ? AND user_id = ? AND LOWER(title) = LOWER(?)",
            (guild_id, user_id, title.strip()),
        )
        return bool(getattr(cursor, "rowcount", 0))

    @staticmethod
    def recommend_anime(genre: Optional[str] = None) -> List[Dict[str, str]]:
        if not genre:
            return ANIME_RECOMMENDATIONS[:5]
        g = genre.strip().lower()
        matches = [a for a in ANIME_RECOMMENDATIONS if a["genre"] == g]
        return matches or ANIME_RECOMMENDATIONS[:5]
