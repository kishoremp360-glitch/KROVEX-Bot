"""Phase 6 Community & Leveling Platform Service: Missions, Badges, and Polls."""
from __future__ import annotations

from datetime import datetime, timezone
import json
from typing import Any, Dict, List, Optional, Tuple

DEFAULT_MISSIONS = (
    ("daily_checkin", "Daily Check-In", "daily", 50, 25),
    ("weekly_supporter", "Weekly Community Supporter", "weekly", 200, 100),
    ("community_builder", "Community Builder", "weekly", 150, 75),
)


class CommunityPlatformService:
    """Guild-scoped missions, achievement badges, and community polls."""

    def __init__(self, db: Any) -> None:
        self.db = db

    @staticmethod
    def period_key(period: str) -> str:
        now = datetime.now(timezone.utc)
        if period == "weekly":
            iso = now.isocalendar()
            return f"{iso.year}-W{iso.week:02d}"
        return now.strftime("%Y-%m-%d")

    async def ensure_default_missions(self, guild_id: int) -> None:
        for code, title, period, xp, coins in DEFAULT_MISSIONS:
            await self.db.execute(
                """INSERT OR IGNORE INTO community_missions (guild_id, code, title, period, reward_xp, reward_coins)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (guild_id, code, title, period, xp, coins),
            )

    async def list_missions(self, guild_id: int) -> List[Dict[str, Any]]:
        await self.ensure_default_missions(guild_id)
        rows = await self.db.fetchall(
            "SELECT * FROM community_missions WHERE guild_id = ? AND enabled = 1 ORDER BY id ASC",
            (guild_id,),
        )
        return [dict(r) for r in rows]

    async def claim_mission(
        self,
        guild_id: int,
        user_id: int,
        mission_code: str,
        *,
        level_repo: Any = None,
        user_repo: Any = None,
    ) -> Tuple[bool, str, Dict[str, int]]:
        await self.ensure_default_missions(guild_id)
        row = await self.db.fetchone(
            "SELECT * FROM community_missions WHERE guild_id = ? AND code = ? AND enabled = 1",
            (guild_id, mission_code.strip().lower()),
        )
        if not row:
            return False, f"Mission `{mission_code}` was not found.", {}

        mission = dict(row)
        pkey = self.period_key(mission["period"])
        existing = await self.db.fetchone(
            """SELECT 1 FROM community_mission_claims
               WHERE guild_id = ? AND user_id = ? AND mission_code = ? AND period_key = ?""",
            (guild_id, user_id, mission["code"], pkey),
        )
        if existing:
            return False, f"You already claimed **{mission['title']}** for `{pkey}`.", {}

        await self.db.execute(
            """INSERT INTO community_mission_claims (guild_id, user_id, mission_code, period_key)
               VALUES (?, ?, ?, ?)""",
            (guild_id, user_id, mission["code"], pkey),
        )
        xp = int(mission["reward_xp"])
        coins = int(mission["reward_coins"])
        if level_repo and hasattr(level_repo, "add_xp"):
            try:
                await level_repo.add_xp(guild_id, user_id, xp)
            except Exception:
                pass
        if user_repo and hasattr(user_repo, "update_balance"):
            try:
                await user_repo.update_balance(user_id, coins)
            except Exception:
                pass

        await self.award_badge(guild_id, user_id, "mission_starter", "🎯 Mission Starter")
        return True, f"Claimed **{mission['title']}** (`+{xp} XP`, `+{coins} Coins`).", {"xp": xp, "coins": coins}

    async def award_badge(
        self,
        guild_id: int,
        user_id: int,
        badge_code: str,
        badge_label: str,
        *,
        awarded_by: Optional[int] = None,
    ) -> None:
        await self.db.execute(
            """INSERT OR IGNORE INTO community_badges (guild_id, user_id, badge_code, badge_label, awarded_by)
               VALUES (?, ?, ?, ?, ?)""",
            (guild_id, user_id, badge_code.strip().lower()[:40], badge_label.strip()[:80], awarded_by),
        )

    async def list_badges(self, guild_id: int, user_id: int) -> List[Dict[str, Any]]:
        rows = await self.db.fetchall(
            "SELECT * FROM community_badges WHERE guild_id = ? AND user_id = ? ORDER BY awarded_at DESC",
            (guild_id, user_id),
        )
        return [dict(r) for r in rows]

    async def create_poll(
        self,
        guild_id: int,
        created_by: int,
        question: str,
        options: List[str],
    ) -> int:
        cleaned_opts = [o.strip()[:100] for o in options if o.strip()][:6]
        if len(cleaned_opts) < 2:
            raise ValueError("Polls require at least 2 non-empty options.")
        cursor = await self.db.execute(
            "INSERT INTO community_polls (guild_id, question, options_json, votes_json, created_by) VALUES (?, ?, ?, '{}', ?)",
            (guild_id, question.strip()[:240], json.dumps(cleaned_opts), created_by),
        )
        rowid = getattr(cursor, "lastrowid", 0)
        return rowid if isinstance(rowid, int) else 0

    async def get_poll(self, guild_id: int, poll_id: int) -> Optional[Dict[str, Any]]:
        row = await self.db.fetchone(
            "SELECT * FROM community_polls WHERE guild_id = ? AND id = ?",
            (guild_id, poll_id),
        )
        if not row:
            return None
        data = dict(row)
        data["options"] = json.loads(data.get("options_json") or "[]")
        data["votes"] = json.loads(data.get("votes_json") or "{}")
        return data

    async def vote_poll(
        self,
        guild_id: int,
        poll_id: int,
        user_id: int,
        option_index: int,
    ) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        poll = await self.get_poll(guild_id, poll_id)
        if not poll:
            return False, f"Poll `#{poll_id}` was not found.", None
        if poll.get("closed"):
            return False, f"Poll `#{poll_id}` is closed.", poll
        options = poll["options"]
        if option_index < 1 or option_index > len(options):
            return False, f"Choose an option number between 1 and {len(options)}.", poll
        votes = poll["votes"]
        votes[str(user_id)] = option_index - 1
        await self.db.execute(
            "UPDATE community_polls SET votes_json = ? WHERE guild_id = ? AND id = ?",
            (json.dumps(votes), guild_id, poll_id),
        )
        poll["votes"] = votes
        return True, f"Recorded vote for **{options[option_index - 1]}**.", poll
