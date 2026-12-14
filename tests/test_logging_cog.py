"""Unit tests for Logging cog and service."""

from unittest.mock import AsyncMock, MagicMock
import pytest
import discord

from bot.cogs.logging.cog import Logging
from bot.services.logging_service import LoggingService, _sanitize
from bot.core.context import UnifiedContext


@pytest.fixture
def mock_bot():
    bot = MagicMock()
    bot.user = MagicMock()
    bot.user.id = 1570428426974662718
    bot.logging_repo = MagicMock()
    bot.logging_repo.get_settings = AsyncMock(return_value={
        "mod_log_channel": 111,
        "message_log_channel": 222,
        "member_log_channel": 333,
        "server_log_channel": 444,
        "voice_log_channel": 555,
    })
    bot.logging_repo.update_settings = AsyncMock()
    bot.logging_repo.toggle_event = AsyncMock()
    bot.logging_repo.get_event_toggles = AsyncMock(return_value={"msg_delete": True})
    bot.logging_repo.get_recent_logs = AsyncMock(return_value=[])
    bot.logging_repo.clear_logs = AsyncMock(return_value=5)
    return bot


def _make_ctx():
    ctx = MagicMock(spec=UnifiedContext)
    ctx.guild = MagicMock()
    ctx.guild.id = 111111
    ctx.guild.name = "Logging Server"
    ctx.author = MagicMock(spec=discord.Member)
    ctx.reply = AsyncMock()
    ctx.send_success = AsyncMock()
    ctx.send_error = AsyncMock()
    return ctx


@pytest.mark.asyncio
async def test_logchannel_and_status(mock_bot):
    """Test logchannel assignment and logstatus embed."""
    cog = Logging(mock_bot)
    ctx = _make_ctx()
    mock_ch = MagicMock(spec=discord.TextChannel)
    mock_ch.id = 777

    # Set channel
    await cog._execute_logchannel(ctx, "messages", mock_ch)
    mock_bot.logging_repo.update_settings.assert_awaited_with(111111, message_log_channel=777)
    ctx.send_success.assert_awaited()

    # Show status
    await cog._execute_logstatus(ctx)
    ctx.reply.assert_awaited()


@pytest.mark.asyncio
async def test_log_toggles_and_clear(mock_bot):
    """Test event toggling and log clearance."""
    cog = Logging(mock_bot)
    ctx = _make_ctx()

    # Toggle event
    await cog._execute_logtoggle(ctx, "msg_delete", "disable")
    mock_bot.logging_repo.toggle_event.assert_awaited_with(111111, "msg_delete", False)

    # Clear logs
    await cog._execute_logclear(ctx)
    mock_bot.logging_repo.clear_logs.assert_awaited_with(111111, None)


def test_token_sanitization():
    """Test secret and token redaction from message logs."""
    raw = "Here is my secret token: sample_mock_token_string_24.mock06.sample_mock_secret_string_27chars do not share"
    sanitized = _sanitize(raw)
    assert "sample_mock_token_string_24" not in sanitized
    assert "[REDACTED_TOKEN]" in sanitized



@pytest.mark.asyncio
async def test_logstatus_test_channel_delivers_without_recording_event(mock_bot):
    """Test /logs logstatus test_channel sends a labeled test embed without logging a real event."""
    mock_bot.logging_repo.log_event = AsyncMock()
    cog = Logging(mock_bot)
    ctx = _make_ctx()
    target = MagicMock(spec=discord.TextChannel)
    target.id = 888999
    target.mention = "<#888999>"
    target.send = AsyncMock()

    await cog._execute_logstatus(ctx, test_channel=target)

    target.send.assert_awaited_once()
    sent_embed = target.send.call_args.kwargs["embed"]
    assert "Cyber Void Logging Test" in sent_embed.title
    mock_bot.logging_repo.log_event.assert_not_awaited()
    ctx.send_success.assert_awaited_once()


@pytest.mark.asyncio
async def test_logging_service_legacy_channel_fallback(mock_bot):
    """Test LoggingService falls back to alternate channel name if normal channel is not yet created."""
    mock_bot.logging_repo.get_channel_destinations = AsyncMock(return_value={})
    service = LoggingService(mock_bot)
    guild = MagicMock(spec=discord.Guild)
    guild.id = 222333
    legacy_ch = MagicMock(spec=discord.TextChannel)
    legacy_ch.name = "identity-arrivals"
    guild.text_channels = [legacy_ch]

    resolved = await service._get_channel(guild, "members", "member_join")
    assert resolved is legacy_ch


@pytest.mark.asyncio
async def test_global_error_handler_emits_bot_error_audit():
    """Test GlobalErrorHandler dispatches krovex_audit_event for unhandled errors."""
    from bot.core.error_handler import GlobalErrorHandler

    bot = MagicMock()
    bot.dispatch = MagicMock()
    handler = GlobalErrorHandler(bot)

    ctx = MagicMock()
    ctx.guild = MagicMock(spec=discord.Guild)
    ctx.guild.id = 333444
    ctx.author = MagicMock()
    ctx.author.id = 555666
    ctx.command = MagicMock()
    ctx.command.qualified_name = "boom"
    ctx.reply = AsyncMock()

    await handler.handle_prefix_error(ctx, RuntimeError("kaboom"))

    bot.dispatch.assert_called_once()
    args = bot.dispatch.call_args.args
    assert args[0] == "krovex_audit_event"
    assert args[1] is ctx.guild
    assert args[2] == "bot_error"


@pytest.mark.asyncio
async def test_log_notification_mute_button_toggles_silent_mode(mock_bot):
    """Test Mute Log Notifications button updates silent_notifications in logging_repo."""
    from bot.cogs.logging.cog import LogNotificationMuteView

    view = LogNotificationMuteView(mock_bot, guild_id=111111, is_muted=False)
    interaction = MagicMock(spec=discord.Interaction)
    interaction.user = MagicMock(spec=discord.Member)
    interaction.user.guild_permissions = discord.Permissions(administrator=True)
    interaction.response = MagicMock()
    interaction.response.edit_message = AsyncMock()
    interaction.followup = MagicMock()
    interaction.followup.send = AsyncMock()

    await view.toggle_mute_btn.callback(interaction)

    mock_bot.logging_repo.update_settings.assert_awaited_once_with(111111, silent_notifications=1)
    assert view.is_muted is True
    assert view.toggle_mute_btn.label == "Unmute Log Notifications"


@pytest.mark.asyncio
async def test_logging_service_sends_silent_when_notifications_muted(mock_bot):
    """Test LoggingService passes silent=True when silent_notifications is enabled."""
    mock_bot.logging_repo.get_settings = AsyncMock(return_value={"silent_notifications": 1})
    mock_bot.logging_repo.is_logging_enabled = AsyncMock(return_value=True)
    mock_bot.logging_repo.is_event_enabled = AsyncMock(return_value=True)
    mock_bot.logging_repo.get_channel_destinations = AsyncMock(return_value={})
    mock_bot.logging_repo.log_event = AsyncMock()

    service = LoggingService(mock_bot)
    guild = MagicMock(spec=discord.Guild)
    guild.id = 444555
    target_ch = MagicMock(spec=discord.TextChannel)
    target_ch.id = 999111
    target_ch.name = "member-join-logs"
    target_ch.send = AsyncMock()
    guild.text_channels = [target_ch]

    embed = discord.Embed(title="Member Joined")
    await service._emit_log(guild, "members", "member_join", embed, "Joined")

    target_ch.send.assert_awaited_once()
    assert target_ch.send.call_args.kwargs.get("silent") is True
