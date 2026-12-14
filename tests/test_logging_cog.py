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


@pytest.mark.asyncio
async def test_autolog_ask_picker_shows_category_selector(mock_bot):
    """Test /logs autolog interactive picker asks owner to choose which log categories to create."""
    from bot.cogs.logging.cog import LogCategoryPickerView

    cog = Logging(mock_bot)
    ctx = _make_ctx()
    ctx.defer = AsyncMock()

    await cog._execute_autolog(ctx, ask_picker=True)

    ctx.reply.assert_awaited_once()
    view = ctx.reply.call_args.kwargs.get("view")
    assert isinstance(view, LogCategoryPickerView)
    assert len(view.category_select.options) == 12


@pytest.mark.asyncio
async def test_provision_logging_channels_filters_selected_categories():
    """Test selective provisioning creates only the categories picked by the owner."""
    from bot.services.logging_setup import provision_logging_channels_with_summary

    guild = MagicMock(spec=discord.Guild)
    guild.id = 777888
    guild.roles = []
    guild.categories = []
    guild.text_channels = []
    guild.default_role = MagicMock(spec=discord.Role)
    me = MagicMock(spec=discord.Member)
    me.guild_permissions = discord.Permissions(
        manage_channels=True, view_channel=True, send_messages=True, embed_links=True
    )
    guild.me = me

    async def fake_create_channel(name, topic=None, overwrites=None, reason=None):
        ch = MagicMock(spec=discord.TextChannel)
        ch.name = name
        ch.id = abs(hash(name)) % 100000
        ch.category_id = 1
        ch.set_permissions = AsyncMock()
        return ch

    async def fake_create_category(name, overwrites=None, reason=None):
        cat = MagicMock(spec=discord.CategoryChannel)
        cat.name = name
        cat.overwrites = overwrites or {}
        cat.create_text_channel = AsyncMock(side_effect=fake_create_channel)
        return cat

    guild.create_category = AsyncMock(side_effect=fake_create_category)

    channels, summary = await provision_logging_channels_with_summary(
        guild, categories=["member", "security"]
    )

    assert summary["categories_created"] == 2
    assert guild.create_category.await_count == 2
    created_cats = [call.args[0] for call in guild.create_category.await_args_list]
    assert created_cats == ["MEMBER LOGS", "SECURITY LOGS"]
    assert "member-join-logs" in channels
    assert "anti-nuke-logs" in channels
    assert "ban-logs" not in channels


@pytest.mark.asyncio
async def test_log_delete_only_removes_krovex_managed_channels(mock_bot):
    """Test /logs delete removes only KROVEX logging channels/categories and leaves unrelated channels intact."""
    mock_bot.logging_repo.delete_channel_destinations = AsyncMock(return_value=6)
    cog = Logging(mock_bot)

    guild = MagicMock(spec=discord.Guild)
    guild.id = 555666
    guild.me = MagicMock(spec=discord.Member)
    guild.me.guild_permissions = discord.Permissions(manage_channels=True)

    log_ch = MagicMock(spec=discord.TextChannel)
    log_ch.name = "member-join-logs"
    log_ch.delete = AsyncMock()
    alt_ch = MagicMock(spec=discord.TextChannel)
    alt_ch.name = "identity-arrivals"
    alt_ch.delete = AsyncMock()
    unrelated_ch = MagicMock(spec=discord.TextChannel)
    unrelated_ch.name = "general"
    unrelated_ch.delete = AsyncMock()
    guild.text_channels = [log_ch, alt_ch, unrelated_ch]

    log_cat = MagicMock(spec=discord.CategoryChannel)
    log_cat.name = "MEMBER LOGS"
    log_cat.channels = []
    log_cat.delete = AsyncMock()
    unrelated_cat = MagicMock(spec=discord.CategoryChannel)
    unrelated_cat.name = "COMMUNITY"
    unrelated_cat.channels = [unrelated_ch]
    unrelated_cat.delete = AsyncMock()
    guild.categories = [log_cat, unrelated_cat]

    ok, title, summary = await cog._run_log_delete(guild, categories=["member"])

    assert ok is True
    log_ch.delete.assert_awaited_once()
    alt_ch.delete.assert_awaited_once()
    unrelated_ch.delete.assert_not_awaited()
    log_cat.delete.assert_awaited_once()
    unrelated_cat.delete.assert_not_awaited()
    mock_bot.logging_repo.delete_channel_destinations.assert_awaited_once()


@pytest.mark.asyncio
async def test_voice_self_mute_and_self_deafen_emit_logs(mock_bot):
    """Test on_voice_state_update logs self_mute and self_deaf changes to voice-mute-logs and voice-deafen-logs."""
    mock_bot.logging_repo.is_logging_enabled = AsyncMock(return_value=True)
    mock_bot.logging_repo.is_event_enabled = AsyncMock(return_value=True)
    mock_bot.logging_repo.get_channel_destinations = AsyncMock(return_value={})
    mock_bot.logging_repo.log_event = AsyncMock()

    service = LoggingService(mock_bot)
    guild = MagicMock(spec=discord.Guild)
    guild.id = 888999
    mute_ch = MagicMock(spec=discord.TextChannel)
    mute_ch.id = 1001
    mute_ch.name = "voice-mute-logs"
    mute_ch.send = AsyncMock()
    deaf_ch = MagicMock(spec=discord.TextChannel)
    deaf_ch.id = 1002
    deaf_ch.name = "voice-deafen-logs"
    deaf_ch.send = AsyncMock()
    guild.text_channels = [mute_ch, deaf_ch]

    member = MagicMock(spec=discord.Member)
    member.id = 123456
    member.bot = False
    member.display_name = "Rai"
    member.name = "rai"
    member.mention = "<@123456>"
    member.guild = guild

    vc = MagicMock(spec=discord.VoiceChannel)
    vc.id = 555
    vc.name = "General"

    before = MagicMock(spec=discord.VoiceState)
    before.channel = vc
    before.mute = False
    before.deaf = False
    before.self_mute = False
    before.self_deaf = False
    before.self_stream = False

    after = MagicMock(spec=discord.VoiceState)
    after.channel = vc
    after.mute = False
    after.deaf = False
    after.self_mute = True
    after.self_deaf = True
    after.self_stream = False

    await service.on_voice_state_update(member, before, after)

    mute_ch.send.assert_awaited_once()
    deaf_ch.send.assert_awaited_once()
