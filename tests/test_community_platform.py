"""Tests for Phase 6 Community & Leveling Platform (Missions, Badges, Polls)."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from bot.cogs.social.cog import Social
from bot.database.sqlite_manager import SQLiteDatabaseManager
from bot.services.community_platform import CommunityPlatformService


def _make_interaction(guild: MagicMock, *, admin: bool = False) -> MagicMock:
    user = MagicMock(spec=discord.Member)
    user.id = 2001
    user.display_name = "Tester"
    user.mention = "<@2001>"
    perms = discord.Permissions.none()
    perms.administrator = admin
    user.guild_permissions = perms

    inter = MagicMock(spec=discord.Interaction)
    inter.guild = guild
    inter.user = user
    inter.channel = MagicMock()
    inter.response = MagicMock()
    inter.response.is_done.return_value = True
    inter.response.defer = AsyncMock()
    inter.followup = MagicMock()
    inter.followup.send = AsyncMock()
    return inter


@pytest.mark.asyncio
async def test_community_missions_badges_and_polls(tmp_path) -> None:
    db = SQLiteDatabaseManager(tmp_path / "phase6.db")
    await db.connect()
    try:
        svc = CommunityPlatformService(db)
        level_repo = SimpleNamespace(add_xp=AsyncMock())
        user_repo = SimpleNamespace(update_balance=AsyncMock())

        missions = await svc.list_missions(101)
        assert len(missions) == 3

        ok1, _, rewards = await svc.claim_mission(101, 2001, "daily_checkin", level_repo=level_repo, user_repo=user_repo)
        assert ok1 is True
        assert rewards["xp"] == 50
        assert rewards["coins"] == 25
        level_repo.add_xp.assert_awaited_once_with(101, 2001, 50)
        user_repo.update_balance.assert_awaited_once_with(2001, 25)

        # Duplicate claim in same period rejected
        ok2, _, _ = await svc.claim_mission(101, 2001, "daily_checkin", level_repo=level_repo, user_repo=user_repo)
        assert ok2 is False

        # Auto-awarded mission_starter badge
        badges = await svc.list_badges(101, 2001)
        assert any(b["badge_code"] == "mission_starter" for b in badges)

        # Polls
        poll_id = await svc.create_poll(101, 2001, "Best mode?", ["Ranked", "Casual"])
        ok_v, _, poll = await svc.vote_poll(101, poll_id, 2001, 2)
        assert ok_v is True
        assert poll["votes"]["2001"] == 1

        ok_bad, _, _ = await svc.vote_poll(101, poll_id, 2001, 9)
        assert ok_bad is False
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_social_cog_phase6_commands(tmp_path) -> None:
    db = SQLiteDatabaseManager(tmp_path / "phase6_cog.db")
    await db.connect()
    try:
        bot = SimpleNamespace(
            db_manager=db,
            level_repo=SimpleNamespace(add_xp=AsyncMock()),
            user_repo=SimpleNamespace(update_balance=AsyncMock()),
        )
        cog = Social(bot)  # type: ignore[arg-type]
        guild = MagicMock(spec=discord.Guild)
        guild.id = 888
        guild.name = "KROVEX Community"

        await cog.missions_slash.callback(cog, _make_interaction(guild))
        await cog.claim_slash.callback(cog, _make_interaction(guild), "daily_checkin")
        await cog.badges_slash.callback(cog, _make_interaction(guild), None)
        await cog.poll_slash.callback(cog, _make_interaction(guild), "Next event?", "Trivia, Music")
        await cog.vote_slash.callback(cog, _make_interaction(guild), 1, 1)

        target = MagicMock(spec=discord.Member)
        target.id = 3001
        target.mention = "<@3001>"
        await cog.awardbadge_slash.callback(cog, _make_interaction(guild, admin=True), target, "og", "🏆 OG")
        badges = await CommunityPlatformService(db).list_badges(guild.id, target.id)
        assert len(badges) == 1
    finally:
        await db.close()
