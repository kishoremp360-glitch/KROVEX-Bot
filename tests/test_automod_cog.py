"""Unit tests for the Advanced AutoMod Cog and Service."""

import asyncio
import json
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock
import pytest
import discord

from bot.cogs.automod.cog import AutoMod
from bot.services.automod_service import AutoModService, INVITE_PATTERN, URL_PATTERN
from bot.core.context import UnifiedContext


@pytest.fixture
def mock_bot():
    bot = MagicMock()
    bot.user = MagicMock()
    bot.user.id = 1570428426974662718
    bot.db = MagicMock()
    bot.db_manager = bot.db
    bot.db.fetchone = AsyncMock(return_value={
        "guild_id": 111111,
        "enabled": 1,
        "bad_words_enabled": 1,
        "bad_words_list": json.dumps(["badword1", "badword2"]),
        "invites_blocked": 1,
        "links_blocked": 0,
        "caps_enabled": 1,
        "caps_min_chars": 10,
        "caps_percentage": 70,
        "emojis_enabled": 1,
        "emoji_limit": 8,
        "mention_limit": 5,
        "repeat_enabled": 1,
        "repeat_threshold": 3,
        "flood_interval_seconds": 1.0,
        "log_channel_id": None,
        "exempt_roles": "[]",
        "exempt_channels": "[]",
    })
    bot.db.execute = AsyncMock()
    bot.db.fetchall = AsyncMock(return_value=[])
    return bot


@pytest.mark.asyncio
async def test_automod_overview(mock_bot):
    """Test automod overview embed display."""
    cog = AutoMod(mock_bot)
    ctx = MagicMock(spec=UnifiedContext)
    ctx.guild = MagicMock()
    ctx.guild.id = 111111
    ctx.guild.name = "Test Guild"
    ctx.reply = AsyncMock()

    await cog._execute_automod(ctx)
    ctx.reply.assert_awaited_once()
    kwargs = ctx.reply.call_args[1]
    assert "embed" in kwargs
    embed = kwargs["embed"]
    assert "AutoMod Status" in embed.title


@pytest.mark.asyncio
async def test_badwords_add_and_remove(mock_bot):
    """Test adding and removing bad words to the automod list."""
    cog = AutoMod(mock_bot)
    ctx = MagicMock(spec=UnifiedContext)
    ctx.guild = MagicMock()
    ctx.guild.id = 111111
    ctx.reply = AsyncMock()
    ctx.send_success = AsyncMock()

    # Add bad word
    await cog._execute_badwordsadd(ctx, "forbiddenword")
    mock_bot.db.execute.assert_awaited()

    # Remove bad word
    mock_bot.db.execute.reset_mock()
    await cog._execute_badwordsremove(ctx, "badword1")
    mock_bot.db.execute.assert_awaited()


@pytest.mark.asyncio
async def test_capslimit_bounds(mock_bot):
    """Test capslimit validates percentage bounds (50-100)."""
    cog = AutoMod(mock_bot)
    ctx = MagicMock(spec=UnifiedContext)
    ctx.guild = MagicMock()
    ctx.guild.id = 111111
    ctx.reply = AsyncMock()
    ctx.send_success = AsyncMock()
    ctx.send_error = AsyncMock()

    # Valid percentage
    await cog._execute_capslimit(ctx, 80)
    mock_bot.db.execute.assert_awaited()

    # Invalid percentage (too low)
    await cog._execute_capslimit(ctx, 20)
    ctx.send_error.assert_awaited_with("Out of Range", "Percentage must be between 50 and 100.")


def test_automod_regex_patterns():
    """Test invite and URL pattern detection."""
    assert INVITE_PATTERN.search("Come join https://discord.gg/testcode today!") is not None
    assert INVITE_PATTERN.search("Check discordapp.com/invite/abcdef for info") is not None
    assert INVITE_PATTERN.search("Hello world, no invite here") is None

    assert URL_PATTERN.search("visit https://malicious-site.com/payload.exe now") is not None
    assert URL_PATTERN.search("just regular conversation") is None


def test_automod_admin_exemption():
    """Test administrators are exempt from automod filters."""
    bot = MagicMock()
    service = AutoModService(bot)

    admin_member = MagicMock(spec=discord.Member)
    admin_member.guild_permissions.administrator = True
    channel = MagicMock(spec=discord.TextChannel)
    channel.id = 12345

    assert service._is_exempt(admin_member, channel, [], []) is True


@pytest.mark.asyncio
async def test_automod_punishment_escalation_ladder():
    """Test that repeated infractions within 24 hours trigger automated ladder escalation to timeout."""
    bot = MagicMock()
    bot.db = MagicMock()
    # Mock user having 4 existing violations in the past 24 hours -> 5th infraction
    bot.db.fetchone = AsyncMock(return_value={"cnt": 4})

    service = AutoModService(bot)

    message = MagicMock(spec=discord.Message)
    message.guild = MagicMock(spec=discord.Guild)
    message.guild.id = 999999
    message.guild.name = "Test Guild"
    message.author = MagicMock(spec=discord.Member)
    message.author.id = 888888
    message.author.timeout = AsyncMock()
    message.channel = MagicMock(spec=discord.TextChannel)
    message.channel.send = AsyncMock()
    message.delete = AsyncMock()

    # Apply base "warn" action
    applied = await service._apply_action(message, action="warn", reason="Bad words filter")

    # Message must be deleted
    message.delete.assert_awaited_once()
    # Action must be escalated to 1-hour timeout (3600 seconds)
    message.author.timeout.assert_awaited_once()
    timeout_reason = message.author.timeout.call_args[1].get("reason", "")
    assert "Automated Punishment Ladder" in timeout_reason
    assert "1 hour" in str(message.channel.send.call_args) or "60m" in str(message.channel.send.call_args)
    assert applied == "timeout_60m+delete"


@pytest.mark.asyncio
async def test_automod_logs_failed_timeout_as_failed():
    bot = MagicMock()
    bot.db = MagicMock()
    bot.db.fetchone = AsyncMock(return_value={"cnt": 0})
    service = AutoModService(bot)

    message = MagicMock(spec=discord.Message)
    message.guild = MagicMock(spec=discord.Guild, id=999999)
    message.author = MagicMock(spec=discord.Member, id=888888)
    message.author.timeout = AsyncMock(side_effect=discord.Forbidden(MagicMock(), "missing permission"))
    message.channel = MagicMock(spec=discord.TextChannel)
    message.channel.send = AsyncMock()
    message.delete = AsyncMock()

    applied = await service._apply_action(message, action="timeout", reason="test")
    assert applied == "timeout_5m_failed+delete:Forbidden"


@pytest.mark.asyncio
async def test_automod_safe_simulation_matches_length_and_blocked_domain_without_actions():
    bot = MagicMock()
    bot.db = MagicMock()
    bot.db.fetchone = AsyncMock(return_value={
        "enabled": 1,
        "max_message_length": 8,
        "blocked_domains": '["bad.example"]',
        "actions_json": '{"message_length":"delete","blocked_domain":"ban"}',
    })
    bot.db.fetchall = AsyncMock(return_value=[])
    service = AutoModService(bot)

    hits = await service.evaluate_message(123, "visit https://sub.bad.example now")

    assert [(hit["rule"], hit["action"]) for hit in hits] == [
        ("message_length", "delete"),
        ("blocked_domain", "ban"),
    ]
    assert not service._flood_tracker
    assert not service._mention_tracker


@pytest.mark.asyncio
async def test_automod_claims_each_message_event_once_but_allows_edits():
    service = AutoModService(MagicMock())
    message = MagicMock(spec=discord.Message)
    message.id = 987654
    message.guild = MagicMock(spec=discord.Guild, id=123456)
    message.content = "first version"

    results = await asyncio.gather(
        service._claim_message_event(message),
        service._claim_message_event(message),
    )
    assert sum(results) == 1

    message.content = "edited version"
    assert await service._claim_message_event(message) is True
    assert await service._claim_message_event(message) is False


@pytest.mark.asyncio
async def test_automod_escalates_on_third_violation():
    bot = MagicMock()
    bot.db = MagicMock()
    bot.db.fetchone = AsyncMock(return_value={"cnt": 2})
    service = AutoModService(bot)

    message = MagicMock(spec=discord.Message)
    message.guild = MagicMock(spec=discord.Guild, id=999999)
    message.author = MagicMock(spec=discord.Member, id=888888)
    message.author.timeout = AsyncMock()
    message.channel = MagicMock(spec=discord.TextChannel)
    message.channel.send = AsyncMock()
    message.delete = AsyncMock()

    applied = await service._apply_action(message, action="warn", reason="test")
    assert applied == "timeout_10m+delete"
    assert message.author.timeout.await_count == 1


@pytest.mark.asyncio
async def test_automod_escalates_existing_timeout_action():
    bot = MagicMock()
    bot.db = MagicMock()
    bot.db.fetchone = AsyncMock(return_value={"cnt": 2})
    service = AutoModService(bot)

    message = MagicMock(spec=discord.Message)
    message.guild = MagicMock(spec=discord.Guild, id=999999)
    message.author = MagicMock(spec=discord.Member, id=888888)
    message.author.timeout = AsyncMock()
    message.channel = MagicMock(spec=discord.TextChannel)
    message.channel.send = AsyncMock()
    message.delete = AsyncMock()

    applied = await service._apply_action(message, action="timeout", duration_seconds=60, reason="test")
    assert applied == "timeout_10m+delete"
    timeout_until = message.author.timeout.await_args.args[0]
    assert timeout_until > datetime.now(timezone.utc)


@pytest.mark.asyncio
async def test_automodrules_lists_real_rule_id(mock_bot):
    """Custom-rule listing must use the real schema's rule_id column."""
    cog = AutoMod(mock_bot)
    mock_bot.db.fetchall = AsyncMock(return_value=[{
        "rule_id": 7,
        "name": "Block spam",
        "rule_type": "word",
        "pattern": "spam",
        "action": "delete",
        "enabled": 1,
    }])
    ctx = MagicMock(spec=UnifiedContext)
    ctx.guild = MagicMock()
    ctx.guild.id = 111111
    ctx.defer = AsyncMock()
    ctx.reply = AsyncMock()

    await cog._execute_automodrules(ctx)

    sql = mock_bot.db.fetchall.await_args.args[0]
    assert "ORDER BY rule_id" in sql
    embed = ctx.reply.call_args.kwargs["embed"]
    assert "#7" in embed.fields[0].name


@pytest.mark.asyncio
async def test_rule_crud_uses_rule_id_and_persists_runtime_columns(mock_bot):
    """Rule add/remove must write/read the same columns the enforcer uses."""
    cog = AutoMod(mock_bot)
    ctx = MagicMock(spec=UnifiedContext)
    ctx.guild = MagicMock()
    ctx.guild.id = 111111
    ctx.send_success = AsyncMock()
    ctx.send_error = AsyncMock()

    await cog._execute_automodruleadd(ctx, "Block spam", "WORD", "spam", "WARN")
    insert_sql = mock_bot.db.execute.await_args.args[0]
    insert_params = mock_bot.db.execute.await_args.args[1]
    assert "duration_seconds" in insert_sql
    assert "enabled" in insert_sql
    assert insert_params[2] == "word"
    assert insert_params[4] == "warn"

    mock_bot.db.execute.reset_mock()
    mock_bot.db.fetchone = AsyncMock(return_value={"name": "Block spam"})
    await cog._execute_automodruleremove(ctx, 7)
    delete_sql = mock_bot.db.execute.await_args.args[0]
    delete_params = mock_bot.db.execute.await_args.args[1]
    assert "rule_id=?" in delete_sql
    assert delete_params == (7, 111111)


@pytest.mark.asyncio
async def test_floodlimit_persists_runtime_columns(mock_bot):
    """floodlimit must update both the legacy threshold and the live flood counter."""
    cog = AutoMod(mock_bot)
    ctx = MagicMock(spec=UnifiedContext)
    ctx.guild = MagicMock()
    ctx.guild.id = 111111
    ctx.send_success = AsyncMock()
    ctx.send_error = AsyncMock()

    await cog._execute_floodlimit(ctx, 5, 7)

    sql, params = mock_bot.db.execute.await_args.args
    assert "repeat_threshold" in sql
    assert "flood_messages" in sql
    assert "flood_interval_seconds" in sql
    assert params == (5, 5, 7, 111111)


@pytest.mark.asyncio
async def test_automodexempt_duplicate_add_is_not_reported_as_success(mock_bot):
    """A no-op exemption change must not claim a successful mutation."""
    cog = AutoMod(mock_bot)
    ctx = MagicMock(spec=UnifiedContext)
    ctx.guild = MagicMock()
    ctx.guild.id = 111111
    role = MagicMock()
    role.id = 222
    ctx.guild.get_role.return_value = role
    ctx.send_info = AsyncMock()
    ctx.send_error = AsyncMock()
    ctx.send_success = AsyncMock()
    mock_bot.db.fetchone = AsyncMock(return_value={
        "exempt_roles": json.dumps([222]),
        "exempt_channels": "[]",
    })

    await cog._execute_automodexempt(ctx, "add", "<@&222>")

    mock_bot.db.execute.assert_not_awaited()
    ctx.send_info.assert_awaited()
    ctx.send_success.assert_not_awaited()


@pytest.mark.asyncio
async def test_disabled_mention_and_flood_filters_do_not_enforce():
    """Toggles must genuinely gate the live message-inspection pipeline."""
    bot = MagicMock()
    bot.config = MagicMock(owner_ids=[])
    bot.owner_ids = []
    bot.db = MagicMock()
    bot.db.fetchone = AsyncMock(return_value={
        "enabled": 1,
        "mentions_enabled": 0,
        "flood_enabled": 0,
        "phishing_protection": 1,
        "zalgo_blocked": 1,
    })
    bot.db.execute = AsyncMock()
    bot.db.fetchall = AsyncMock(return_value=[])
    service = AutoModService(bot)
    service._apply_action = AsyncMock(return_value="blocked")
    service._log_violation = AsyncMock()

    message = MagicMock(spec=discord.Message)
    message.guild = MagicMock()
    message.guild.id = 999999
    message.guild.owner_id = 123
    message.author = MagicMock(spec=discord.Member)
    message.author.id = 888888
    message.author.bot = False
    message.author.guild_permissions = MagicMock(administrator=False)
    message.author.roles = []
    message.channel = MagicMock(spec=discord.TextChannel)
    message.channel.id = 555
    message.content = "hello there"
    message.attachments = []
    message.stickers = []
    message.mentions = [MagicMock(), MagicMock(), MagicMock(), MagicMock(), MagicMock(), MagicMock()]
    message.role_mentions = []

    await service._inspect_message(message, check_flood=True)

    service._apply_action.assert_not_awaited()
    service._log_violation.assert_not_awaited()
