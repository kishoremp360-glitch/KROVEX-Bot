"""Senior QA Attack Simulation & Reliability Chaos Tests for KROVEX Security."""

import asyncio
from datetime import datetime, timezone, timedelta
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from bot.services.security_service import SecurityService


def _make_bot():
    bot = MagicMock()
    bot.user = MagicMock(id=9990001)
    bot.user.name = "KROVEX"
    bot.config = MagicMock(owner_ids=[1110001])
    bot.owner_ids = [1110001]
    bot.db = None
    bot.joingate_repo = None
    bot.security_repo = MagicMock()
    bot.security_repo.log_incident = AsyncMock()
    return bot


@pytest.mark.asyncio
async def test_attack_sim_20_rapid_joins_triggers_raid_and_auto_lockdown():
    """Simulate a 20-member raid burst and verify auto-lockdown + raid incident logging."""
    bot = _make_bot()
    bot.security_repo.get_or_create_settings = AsyncMock(return_value={
        "enabled": 1,
        "anti_raid": 1,
        "anti_bot": 1,
        "response_level": 4,
        "auto_lockdown_enabled": 1,
        "join_rate_max": 5,
        "join_rate_seconds": 10,
        "account_age_threshold_hours": 24,
        "whitelist_users": [],
        "whitelist_roles": [],
        "event_punishments": {"anti_raid": "timeout"},
    })
    service = SecurityService(bot)

    guild = MagicMock(id=1001, name="Raid Target", owner_id=77777)
    guild.owner = MagicMock(send=AsyncMock())
    guild.default_role = MagicMock()
    guild.get_member = MagicMock(return_value=None)
    ch = MagicMock(id=2001, name="general")
    ch.overwrites_for = MagicMock(return_value=discord.PermissionOverwrite(send_messages=None))
    ch.set_permissions = AsyncMock()
    guild.text_channels = [ch]
    guild.me = MagicMock(top_role=MagicMock(position=10))
    guild.me.guild_permissions = discord.Permissions(moderate_members=True)

    async def _join(idx: int):
        m = MagicMock(spec=discord.Member)
        m.id = 5000 + idx
        m.name = f"raider_{90000 + idx}"
        m.display_name = m.name
        m.bot = False
        m.avatar = None
        m.created_at = datetime.now(timezone.utc) - timedelta(minutes=5)
        m.guild = guild
        m.roles = []
        m.top_role = MagicMock(position=1)
        m.timeout = AsyncMock()
        await service.on_member_join(m)

    await asyncio.gather(*(_join(i) for i in range(20)))
    assert any(
        call.args[2] == "raid_detected"
        for call in bot.security_repo.log_incident.call_args_list
    )
    ch.set_permissions.assert_awaited()


@pytest.mark.asyncio
async def test_reliability_discord_403_and_429_never_crash_engine():
    """Verify 403 Forbidden and generic API exceptions during punishment fail safely."""
    bot = _make_bot()
    service = SecurityService(bot)

    guild = MagicMock(id=1002, name="Chaos Guild", owner_id=77777)
    guild.me = MagicMock(top_role=MagicMock(position=10))
    guild.me.guild_permissions = discord.Permissions(ban_members=True, moderate_members=True)
    guild.ban = AsyncMock(side_effect=discord.Forbidden(MagicMock(status=403), "Missing Permissions"))

    member = MagicMock(spec=discord.Member, id=8888, top_role=MagicMock(position=1))
    member.timeout = AsyncMock(side_effect=RuntimeError("429 Too Many Requests"))

    # Neither 403 nor 429-like exception should propagate unhandled
    await service._apply_punishment(guild, member, "ban", "Simulated 403")
    await service._apply_punishment(guild, member, "timeout", "Simulated 429")


@pytest.mark.asyncio
async def test_reliability_voice_hopping_disruption_detection():
    """Verify rapid voice channel hopping triggers voice_disruption timeout."""
    bot = _make_bot()
    bot.security_repo.get_or_create_settings = AsyncMock(return_value={
        "enabled": 1,
        "anti_raid": 1,
        "whitelist_users": [],
        "whitelist_roles": [],
    })
    service = SecurityService(bot)

    guild = MagicMock(id=1003, name="Voice Guild", owner_id=77777)
    guild.me = MagicMock(top_role=MagicMock(position=10))
    guild.me.guild_permissions = discord.Permissions(moderate_members=True)

    member = MagicMock(spec=discord.Member, id=6123, bot=False, guild=guild, roles=[])
    member.top_role = MagicMock(position=1)
    member.timeout = AsyncMock()

    before = MagicMock(spec=discord.VoiceState, channel=MagicMock(id=1))
    after = MagicMock(spec=discord.VoiceState, channel=MagicMock(id=2))

    for _ in range(5):
        await service.on_voice_state_update(member, before, after)

    member.timeout.assert_awaited_once()
    assert bot.security_repo.log_incident.call_args[0][2] == "voice_disruption"


@pytest.mark.asyncio
async def test_reliability_db_unavailable_during_lockdown_expiry():
    """Verify process_expired_lockdowns fails safely when database is unavailable."""
    bot = _make_bot()
    bot.db = None
    service = SecurityService(bot)
    assert await service.process_expired_lockdowns() == 0

    bot.db = MagicMock()
    bot.db.fetchall = AsyncMock(side_effect=RuntimeError("SQLite locked"))
    assert await service.process_expired_lockdowns() == 0
