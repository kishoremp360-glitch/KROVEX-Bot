"""Tests for Phase 8 Gaming & Entertainment (Trivia Tournaments & Anime Watchlist)."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from bot.cogs.minigames.cog import MinigamesCog
from bot.cogs.social.cog import Social
from bot.database.sqlite_manager import SQLiteDatabaseManager
from bot.services.entertainment_platform import EntertainmentService


def _make_interaction(guild: MagicMock, *, mod: bool = True) -> MagicMock:
    user = MagicMock(spec=discord.Member)
    user.id = 4001
    user.display_name = "Gamer"
    user.mention = "<@4001>"
    perms = discord.Permissions.none()
    perms.manage_messages = mod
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
async def test_tournaments_and_watchlist_service(tmp_path) -> None:
    db = SQLiteDatabaseManager(tmp_path / "phase8.db")
    await db.connect()
    try:
        svc = EntertainmentService(db)
        tid = await svc.create_tournament(10, 4001, "Anime Trivia Cup", category="anime")
        assert tid >= 1
        assert await svc.record_tournament_score(10, tid, 4001, points_delta=20) is True
        standings = await svc.get_tournament_standings(10, tid)
        assert standings is not None
        assert standings["standings"][0]["points"] == 20
        assert await svc.close_tournament(10, tid) is True
        assert await svc.record_tournament_score(10, tid, 4001, points_delta=10) is False

        await svc.add_to_watchlist(10, 4001, "Steins;Gate", status="completed", rating=10)
        wl = await svc.list_watchlist(10, 4001)
        assert len(wl) == 1 and wl[0]["rating"] == 10
        assert await svc.remove_from_watchlist(10, 4001, "steins;gate") is True
        assert await svc.list_watchlist(10, 4001) == []

        recs = svc.recommend_anime("sci-fi")
        assert all(r["genre"] == "sci-fi" for r in recs)
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_phase8_cog_commands(tmp_path) -> None:
    db = SQLiteDatabaseManager(tmp_path / "phase8_cog.db")
    await db.connect()
    try:
        bot = SimpleNamespace(db_manager=db)
        guild = MagicMock(spec=discord.Guild)
        guild.id = 99
        guild.name = "Gaming Guild"

        m_cog = MinigamesCog(bot)  # type: ignore[arg-type]
        s_cog = Social(bot)  # type: ignore[arg-type]

        await m_cog.slash_tournament.callback(m_cog, _make_interaction(guild), "create", "Friday Quiz")
        await m_cog.slash_tournament.callback(m_cog, _make_interaction(guild), "score", None, 1, None, 15)
        i_stand = _make_interaction(guild)
        await m_cog.slash_tournament.callback(m_cog, i_stand, "standings", None, 1)
        assert "Friday Quiz" in str(i_stand.followup.send.call_args.kwargs["embeds"][0].title)

        await s_cog.watchlist_slash.callback(s_cog, _make_interaction(guild), "add", "Frieren", "watching", 10)
        i_wl = _make_interaction(guild)
        await s_cog.watchlist_slash.callback(s_cog, i_wl, "list")
        assert "Frieren" in str(i_wl.followup.send.call_args.kwargs["embeds"][0].description)
        await s_cog.animerec_slash.callback(s_cog, _make_interaction(guild), "fantasy")
    finally:
        await db.close()
