"""Unit tests for Logging cog and service."""

from unittest.mock import AsyncMock, MagicMock
import pytest
import discord

from bot.cogs.logging.cog import LogCategoryPickerView, LogNotificationMuteView, Logging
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


@pytest.mark.asyncio
async def test_dashboard_logs_endpoints_and_outbox_retry(tmp_path):
    """Test dashboard /api/guilds/{id}/logs, settings update, and dead-letter retry."""
    import json
    from bot.database.sqlite_manager import SQLiteDatabaseManager
    from bot.database.repositories.sqlite_repos import LoggingRepository
    from bot.dashboard.server import DashboardServer

    db = SQLiteDatabaseManager(db_path=tmp_path / "dash_logs.sqlite")
    await db.connect()
    try:
        repo = LoggingRepository(db)
        delivery_id = await repo.enqueue_log_delivery(9001, "voice_mute", 1234, '{"title":"Mute"}')
        await repo.retry_log_delivery(delivery_id, attempts=9, error="Forbidden", delay_seconds=60, max_attempts=10)
        await repo.log_event(9001, "voice_mute", "VC Self Mute: True", actor_id=42)

        dead = await repo.get_dead_letter_deliveries(9001)
        assert len(dead) == 1
        assert dead[0]["event_name"] == "voice_mute"

        bot = MagicMock()
        bot.logging_repo = repo
        bot.owner_dashboard_audit_repo = None
        bot.config = MagicMock(dashboard_redirect_uri="http://localhost:10000/callback", owner_ids=[1])

        srv = DashboardServer(bot=bot, host="127.0.0.1", port=0)
        srv._authorize_guild_request = AsyncMock(return_value=(9001, None))

        req_get = MagicMock()
        req_get.query = {"event_type": "voice_mute", "limit": "10"}
        resp_get = await srv.handle_guild_logs.__wrapped__(srv, req_get)
        data_get = json.loads(resp_get.text)
        assert data_get["outbox_counts"]["dead"] == 1
        assert len(data_get["recent_logs"]) == 1
        assert len(data_get["dead_letters"]) == 1

        req_post = MagicMock()
        req_post.json = AsyncMock(return_value={"silent_notifications": True})
        resp_post = await srv.handle_guild_logs_settings_update.__wrapped__.__wrapped__(srv, req_post)
        assert json.loads(resp_post.text)["updated"]["silent_notifications"] == 1

        req_retry = MagicMock()
        resp_retry = await srv.handle_guild_logs_retry.__wrapped__.__wrapped__(srv, req_retry)
        assert json.loads(resp_retry.text)["requeued"] == 1
        assert await repo.get_dead_letter_deliveries(9001) == []

        page = await srv.handle_security_dashboard_page(MagicMock())
        assert "Live Audit Logs" in page.text
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_unified_autosetup_arms_security_and_attaches_actions_view():
    """Test /setup auto arms security + automod baselines and attaches UnifiedSetupActionsView."""
    from bot.cogs.admin.setup_wizard import SetupWizard, UnifiedSetupActionsView

    bot = MagicMock()
    bot.config = MagicMock(owner_ids=[111])
    bot.guild_repo = MagicMock(get_or_create=AsyncMock())
    bot.bot_role_service = None
    bot.logging_repo = MagicMock(get_settings=AsyncMock(return_value=MagicMock(mod_log_channel=555)), update_settings=AsyncMock())
    bot.welcome_repo = MagicMock(get_settings=AsyncMock(return_value=MagicMock(welcome_channel_id=666)), update_settings=AsyncMock())
    bot.security_repo = MagicMock(update_settings=AsyncMock())
    bot.automod_repo = MagicMock(update_settings=AsyncMock())

    cog = SetupWizard(bot)
    ctx = _make_ctx()
    ctx.defer = AsyncMock()
    ctx.author.id = 111
    ctx.guild.owner_id = 111
    ctx.guild.me = MagicMock(spec=discord.Member)
    ctx.guild.get_channel = MagicMock(return_value=MagicMock(spec=discord.TextChannel, mention="<#555>"))

    await cog._execute_autosetup(ctx, create_channels=False)

    bot.security_repo.update_settings.assert_awaited_once_with(
        ctx.guild.id, anti_nuke=1, anti_raid=1, anti_spam=1, anti_phishing=1, anti_webhook=1
    )
    bot.automod_repo.update_settings.assert_awaited_once_with(ctx.guild.id, enabled=1)
    ctx.reply.assert_awaited_once()
    assert isinstance(ctx.reply.call_args.kwargs.get("view"), UnifiedSetupActionsView)


@pytest.mark.asyncio
async def test_ticket_staff_resolution_stats_and_stats_embed(tmp_path):
    """Test TicketRepository.get_staff_resolution_stats and /ticket stats Top Staff Resolvers."""
    from bot.database.sqlite_manager import SQLiteDatabaseManager
    from bot.database.repositories.sqlite_repos import TicketRepository
    from bot.cogs.tickets.cog import TicketsCog

    db = SQLiteDatabaseManager(db_path=tmp_path / "tickets_stats.sqlite")
    await db.connect()
    try:
        repo = TicketRepository(db)
        await repo.create_ticket(9100, 5001, 101, "Support")
        await repo.close_ticket(5001, 8001, "Solved")
        await repo.set_rating(5001, 5, "Fast help!")
        await repo.create_ticket(9100, 5002, 102, "Support")
        await repo.close_ticket(5002, 8001, "Done")

        staff_stats = await repo.get_staff_resolution_stats(9100)
        assert len(staff_stats) == 1
        assert staff_stats[0]["staff_id"] == 8001
        assert staff_stats[0]["resolved_count"] == 2
        assert staff_stats[0]["avg_rating"] == 5.0

        bot = MagicMock()
        bot.ticket_repo = repo
        cog = TicketsCog(bot)
        ctx = _make_ctx()
        ctx.guild.id = 9100
        await cog._execute_stats(ctx)

        ctx.reply.assert_awaited_once()
        embed = ctx.reply.call_args.kwargs["embed"]
        field_names = [f.name for f in embed.fields]
        assert "Top Staff Resolvers" in field_names
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_dashboard_snapshot_export_and_liquid_glass_ui(tmp_path):
    """Test /api/guilds/{id}/security/snapshots/export and Liquid Glass UI styling."""
    import json
    from bot.database.sqlite_manager import SQLiteDatabaseManager
    from bot.dashboard.server import DashboardServer

    db = SQLiteDatabaseManager(db_path=tmp_path / "snap_export.sqlite")
    await db.connect()
    try:
        snap_payload = {"roles": [{"name": "Member"}], "channels": [{"name": "general"}], "sha256": "abc123"}
        await db.execute(
            "INSERT INTO guild_structure_snapshots (guild_id, created_by, snapshot_json, sha256) VALUES (?, ?, ?, ?)",
            (9200, 111, json.dumps(snap_payload), "abc123"),
        )
        bot = MagicMock()
        bot.db = db
        bot.config = MagicMock(dashboard_redirect_uri="http://localhost:10000/callback", owner_ids=[1])

        srv = DashboardServer(bot=bot, host="127.0.0.1", port=0)
        srv._authorize_guild_request = AsyncMock(return_value=(9200, None))

        req = MagicMock()
        req.query = {}
        resp = await srv.handle_guild_snapshot_export.__wrapped__(srv, req)
        assert resp.status == 200
        assert "attachment" in resp.headers.get("Content-Disposition", "")
        exported = json.loads(resp.text)
        assert exported["format"] == "krovex-server-template-v1"
        assert exported["sha256"] == "abc123"
        assert exported["structure"]["roles"][0]["name"] == "Member"

        page = await srv.handle_security_dashboard_page(MagicMock())
        assert "backdrop-filter:blur(22px) saturate(180%)" in page.text
        assert "Server Template Export" in page.text
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_leveling_auto_promotion_milestones():
    """Test LevelingCog._apply_community_milestones promotes New Member -> Member -> Regular."""
    from bot.cogs.leveling.cog import LevelingCog

    bot = MagicMock()
    bot.dispatch = MagicMock()
    cog = LevelingCog(bot)
    cog.voice_xp_loop.cancel()

    new_role = MagicMock(spec=discord.Role, id=1, position=2, mention="<@&1>")
    new_role.name = "🌱 New Member"
    member_role = MagicMock(spec=discord.Role, id=2, position=3, mention="<@&2>")
    member_role.name = "✨ Member"
    regular_role = MagicMock(spec=discord.Role, id=3, position=4, mention="<@&3>")
    regular_role.name = "💜 Regular"

    guild = MagicMock(spec=discord.Guild)
    guild.id = 9300
    guild.roles = [new_role, member_role, regular_role]
    guild.me = MagicMock(spec=discord.Member)
    guild.me.guild_permissions = discord.Permissions(manage_roles=True)
    guild.me.top_role = MagicMock(spec=discord.Role, position=20)

    member = MagicMock(spec=discord.Member)
    member.id = 444
    member.display_name = "Rai"
    member.mention = "<@444>"
    member.roles = [new_role]
    member.add_roles = AsyncMock()
    member.remove_roles = AsyncMock()

    target_ch = MagicMock(spec=discord.TextChannel)
    target_ch.send = AsyncMock()

    promoted = await cog._apply_community_milestones(guild, member, new_lvl=5, target_ch=target_ch)
    assert promoted == ["✨ Member"]
    member.add_roles.assert_awaited_once_with(member_role, reason="KROVEX Auto-Promotion Milestone (Level 5)")
    member.remove_roles.assert_awaited_once_with(new_role, reason="Promoted to ✨ Member")
    bot.dispatch.assert_called_once()
    assert bot.dispatch.call_args.args[2] == "role_add"
