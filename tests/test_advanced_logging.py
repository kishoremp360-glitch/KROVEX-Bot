"""Automated tests for Death Bot Advanced Logging Expansion."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch
import pytest
import discord

from bot.core.context import UnifiedContext
from bot.cogs.logging.cog import Logging
from bot.services.logging_service import LoggingService


@pytest.fixture
def mock_bot():
    bot = MagicMock()
    bot.user = MagicMock()
    bot.user.id = 1570428426974662718
    bot.logging_repo = MagicMock()
    bot.logging_repo.get_channel_destinations = AsyncMock(return_value={})
    bot.logging_repo.get_settings = AsyncMock(return_value={
        "guild_id": 111222,
        "mod_log_channel": 101,
        "message_log_channel": 102,
        "member_log_channel": 103,
        "server_log_channel": 104,
        "voice_log_channel": 105,
        "status_log_channel": 106,
        "invite_log_channel": 107,
        "logging_enabled": 1,
    })
    bot.logging_repo.update_settings = AsyncMock()
    bot.logging_repo.reset_settings = AsyncMock()
    bot.logging_repo.set_logging_enabled = AsyncMock()
    bot.logging_repo.is_logging_enabled = AsyncMock(return_value=True)
    bot.logging_repo.toggle_event = AsyncMock()
    bot.logging_repo.is_event_enabled = AsyncMock(return_value=True)
    bot.logging_repo.get_event_toggles = AsyncMock(return_value={"msg_delete": True, "voice_join": True})
    bot.logging_repo.get_recent_logs = AsyncMock(return_value=[])
    bot.logging_repo.clear_logs = AsyncMock(return_value=10)
    bot.logging_repo.log_event = AsyncMock()
    return bot


def _make_ctx(guild_id: int = 111222):
    ctx = MagicMock(spec=UnifiedContext)
    ctx.guild = MagicMock(spec=discord.Guild)
    ctx.guild.id = guild_id
    ctx.guild.name = "Test Guild"
    ctx.author = MagicMock(spec=discord.Member)
    ctx.author.name = "AdminUser"
    ctx.reply = AsyncMock()
    ctx.defer = AsyncMock()
    ctx.send_success = AsyncMock()
    ctx.send_error = AsyncMock()
    return ctx


@pytest.mark.asyncio
async def test_autolog_setup(mock_bot):
    """Test autolog configures all manifest destinations and updates legacy defaults."""
    cog = Logging(mock_bot)
    ctx = _make_ctx()
    from bot.services.logging_manifest import LOG_CHANNEL_MANIFEST

    channel_names = [name for names in LOG_CHANNEL_MANIFEST.values() for name in names]
    channels = {}
    for index, name in enumerate(channel_names, start=1):
        channel = MagicMock(spec=discord.TextChannel)
        channel.id = 9000 + index
        channel.name = name
        channel.send = AsyncMock()
        channel.delete = AsyncMock()
        channels[name] = channel

    with patch("bot.services.logging_setup.provision_logging_channels", new=AsyncMock(return_value=channels)) as provision:
        await cog._execute_autolog(ctx)

    provision.assert_awaited_once_with(ctx.guild, logging_repo=mock_bot.logging_repo)
    assert len(channels) == 77
    assert all(channel.send.await_count == 1 for channel in channels.values())
    mock_bot.logging_repo.update_settings.assert_awaited_once()
    assert mock_bot.logging_repo.update_settings.call_args.kwargs["logging_enabled"] == 1
    ctx.send_success.assert_awaited_once()


@pytest.mark.asyncio
async def test_autolog_reports_destination_delivery_failures(mock_bot):
    """A channel that refuses delivery is reported instead of silently marked healthy."""
    cog = Logging(mock_bot)
    ctx = _make_ctx()
    from bot.services.logging_manifest import LOG_CHANNEL_MANIFEST
    channels = {}
    channel_names = [name for names in LOG_CHANNEL_MANIFEST.values() for name in names]
    for index, channel_name in enumerate(channel_names):
        channel = MagicMock(spec=discord.TextChannel)
        channel.name = channel_name
        channel.id = 8000 + index
        channel.send = AsyncMock(side_effect=discord.Forbidden(MagicMock(), "missing permissions") if index == 4 else None)
        channel.delete = AsyncMock()
        channels[channel_name] = channel

    with patch("bot.services.logging_setup.provision_logging_channels", new=AsyncMock(return_value=channels)):
        await cog._execute_autolog(ctx)

    ctx.send_error.assert_awaited_once()
    assert "76/77" in ctx.send_error.call_args.args[1]
@pytest.mark.asyncio
async def test_log_reset_preserves_historical_records(mock_bot):
    """Test log reset resets channels/settings without deleting audit records."""
    cog = Logging(mock_bot)
    ctx = _make_ctx()

    await cog._execute_logreset(ctx)

    # Must call reset_settings (which resets channels and toggles)
    mock_bot.logging_repo.reset_settings.assert_awaited_with(111222)
    # Must NOT call clear_logs (which deletes audit records)
    mock_bot.logging_repo.clear_logs.assert_not_called()
    ctx.reply.assert_awaited()


@pytest.mark.asyncio
async def test_log_disable_and_enable(mock_bot):
    """Test log disable and enable toggling."""
    cog = Logging(mock_bot)
    ctx = _make_ctx()

    # Disable
    await cog._execute_logdisable(ctx)
    mock_bot.logging_repo.set_logging_enabled.assert_awaited_with(111222, False)

    # Enable
    await cog._execute_logenable(ctx)
    mock_bot.logging_repo.set_logging_enabled.assert_awaited_with(111222, True)


@pytest.mark.asyncio
async def test_voice_logging_events(mock_bot):
    """Test voice join, leave, move, and mute/deafen logging."""
    service = LoggingService(mock_bot)

    guild = MagicMock(spec=discord.Guild)
    guild.id = 111222
    member = MagicMock(spec=discord.Member)
    member.guild = guild
    member.id = 555
    member.mention = "<@555>"

    ch1 = MagicMock(spec=discord.VoiceChannel)
    ch1.id = 201
    ch1.name = "General VC"
    ch2 = MagicMock(spec=discord.VoiceChannel)
    ch2.id = 202
    ch2.name = "Gaming VC"

    log_ch = MagicMock(spec=discord.TextChannel)
    log_ch.send = AsyncMock()
    guild.get_channel.return_value = log_ch

    # 1. Join VC
    before = MagicMock(channel=None, mute=False, deaf=False)
    after = MagicMock(channel=ch1, mute=False, deaf=False)
    await service.on_voice_state_update(member, before, after)
    log_ch.send.assert_awaited()
    log_ch.send.reset_mock()

    # 2. Move VC
    before = MagicMock(channel=ch1, mute=False, deaf=False)
    after = MagicMock(channel=ch2, mute=False, deaf=False)
    await service.on_voice_state_update(member, before, after)
    log_ch.send.assert_awaited()
    log_ch.send.reset_mock()

    # 3. Server Mute
    before = MagicMock(channel=ch2, mute=False, deaf=False)
    after = MagicMock(channel=ch2, mute=True, deaf=False)
    await service.on_voice_state_update(member, before, after)
    log_ch.send.assert_awaited()


@pytest.mark.asyncio
async def test_member_status_presence_logging(mock_bot):
    """Test member status transition logging and rate-limit guard."""
    service = LoggingService(mock_bot)

    guild = MagicMock(spec=discord.Guild)
    guild.id = 111222
    member_before = MagicMock(spec=discord.Member)
    member_before.guild = guild
    member_before.id = 444
    member_before.bot = False
    member_before.status = discord.Status.offline

    member_after = MagicMock(spec=discord.Member)
    member_after.guild = guild
    member_after.id = 444
    member_after.bot = False
    member_after.status = discord.Status.online
    member_after.mention = "<@444>"

    log_ch = MagicMock(spec=discord.TextChannel)
    log_ch.send = AsyncMock()
    guild.get_channel.return_value = log_ch

    # 1. First status update -> logged
    await service.on_presence_update(member_before, member_after)
    log_ch.send.assert_awaited()
    log_ch.send.reset_mock()

    # 2. Immediate second status update (< 30s) -> ignored by rate-limit shield
    await service.on_presence_update(member_before, member_after)
    log_ch.send.assert_not_called()

