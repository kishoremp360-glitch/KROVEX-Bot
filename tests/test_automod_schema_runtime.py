"""Verify AutoMod commands persist into the real SQLite schema, not mocks."""

import os
import sys
import json
from unittest.mock import AsyncMock, MagicMock

sys.path.insert(0, os.getcwd())

import discord
import pytest

from bot.cogs.automod.cog import AutoMod
from bot.core.context import UnifiedContext
from bot.database.sqlite_manager import SQLiteDatabaseManager
from bot.services.automod_service import AutoModService


REQUIRED_SETTING_COLUMNS = {
    "guild_id",
    "enabled",
    "bad_words_enabled",
    "bad_words_list",
    "invites_blocked",
    "links_blocked",
    "caps_enabled",
    "caps_percentage",
    "emojis_enabled",
    "emoji_limit",
    "mention_limit",
    "mentions_enabled",
    "repeat_enabled",
    "repeat_threshold",
    "flood_enabled",
    "flood_messages",
    "flood_interval_seconds",
    "exempt_roles",
    "exempt_channels",
    "phishing_protection",
    "phishing_allowlist",
    "invite_whitelist",
    "zalgo_blocked",
    "dangerous_attachments_blocked",
}


@pytest.mark.asyncio
async def test_fresh_automod_settings_schema_has_runtime_columns(tmp_path):
    db = SQLiteDatabaseManager(tmp_path / "automod_schema.sqlite")
    await db.connect()
    try:
        rows = await db.fetchall("PRAGMA table_info(automod_settings)")
        columns = {row["name"] for row in rows}
        assert REQUIRED_SETTING_COLUMNS.issubset(columns)
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_floodlimit_and_filter_toggle_persist_to_real_db(tmp_path):
    db = SQLiteDatabaseManager(tmp_path / "automod_runtime.sqlite")
    await db.connect()
    bot = MagicMock()
    bot.db = db
    bot.get_cog = MagicMock(return_value=MagicMock(_inspect_message=AsyncMock()))
    cog = AutoMod(bot)
    ctx = MagicMock(spec=UnifiedContext)
    ctx.guild = MagicMock()
    ctx.guild.id = 424242
    ctx.send_success = AsyncMock()
    ctx.send_error = AsyncMock()
    try:
        await cog._execute_floodlimit(ctx, 5, 7)
        await cog._execute_toggle(ctx, "filterflood", "disable")
        await cog._execute_global_toggle(ctx, "disable")

        row = await db.fetchone("SELECT * FROM automod_settings WHERE guild_id=?", (424242,))
        assert row is not None
        assert row["flood_messages"] == 5
        assert row["repeat_threshold"] == 5
        assert row["flood_interval_seconds"] == 7
        assert row["flood_enabled"] == 0
        assert row["enabled"] == 0

        await cog._execute_global_toggle(ctx, "enable")
        row = await db.fetchone("SELECT enabled FROM automod_settings WHERE guild_id=?", (424242,))
        assert row["enabled"] == 1
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_new_automod_settings_persist_by_guild_and_invalidate_runtime_cache(tmp_path):
    db = SQLiteDatabaseManager(tmp_path / "automod_new_settings.sqlite")
    await db.connect()
    runtime = MagicMock()
    runtime._inspect_message = AsyncMock()
    runtime.invalidate_guild_cache = MagicMock()
    bot = MagicMock()
    bot.db = db
    bot.get_cog = MagicMock(return_value=runtime)
    cog = AutoMod(bot)
    ctx = MagicMock(spec=UnifiedContext)
    ctx.guild = MagicMock()
    ctx.guild.id = 424242
    ctx.send_success = AsyncMock()
    ctx.send_error = AsyncMock()
    ctx.send_info = AsyncMock()
    try:
        await cog._execute_module_config(
            ctx, "mentions", True, limit=4, window=10, window_limit=15
        )
        await cog._execute_blocked_domain(ctx, "add", "https://bad.example/path")
        await cog._execute_limit(ctx, "length", 0)

        row = await db.fetchone(
            "SELECT mentions_enabled, mention_limit, mention_window_seconds, "
            "mention_window_limit, blocked_domains, max_message_length "
            "FROM automod_settings WHERE guild_id=?",
            (424242,),
        )
        assert row["mentions_enabled"] == 1
        assert row["mention_limit"] == 4
        assert row["mention_window_seconds"] == 10
        assert row["mention_window_limit"] == 15
        assert row["blocked_domains"] == '["bad.example"]'
        assert row["max_message_length"] == 0
        assert await db.fetchone(
            "SELECT guild_id FROM automod_settings WHERE guild_id=?", (424243,)
        ) is None
        assert runtime.invalidate_guild_cache.call_count == 3
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_active_mention_commands_persist_settings_used_by_live_engine(tmp_path):
    db = SQLiteDatabaseManager(tmp_path / "automod_mentions_config.sqlite")
    await db.connect()
    bot = MagicMock()
    bot.db = db
    runtime = AutoModService(bot)
    bot.get_cog = MagicMock(return_value=runtime)
    cog = AutoMod(bot)
    ctx = MagicMock(spec=UnifiedContext)
    ctx.guild = MagicMock()
    ctx.guild.id = 575757
    ctx.send_success = AsyncMock()
    ctx.send_error = AsyncMock()
    try:
        await runtime._get_settings(ctx.guild.id)
        await cog._execute_mentionlimit(ctx, 2)
        await cog._execute_action(ctx, "mentions", "timeout")

        loaded = await runtime._get_settings(ctx.guild.id)
        stored = await db.fetchone(
            "SELECT mention_limit, mentions_enabled, actions_json "
            "FROM automod_settings WHERE guild_id=?",
            (ctx.guild.id,),
        )
        assert loaded["mention_limit"] == stored["mention_limit"] == 2
        assert loaded["mentions_enabled"] == stored["mentions_enabled"] == 1
        assert json.loads(loaded["actions_json"])["mentions"] == "timeout"
        assert json.loads(stored["actions_json"])["mentions"] == "timeout"
    finally:
        await db.close()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("failure", "expected_success", "expected_error"),
    [
        (None, 1, ""),
        ("api", 0, "Forbidden"),
        ("notification", 1, "Forbidden"),
        ("missing_permission", 0, "missing_moderate_members"),
        ("hierarchy", 0, "bot_role_hierarchy"),
    ],
)
async def test_live_mention_timeout_logs_actual_outcome(
    tmp_path, failure, expected_success, expected_error
):
    db = SQLiteDatabaseManager(tmp_path / f"automod_mention_timeout_{failure}.sqlite")
    await db.connect()
    bot = MagicMock()
    bot.db = db
    bot.config = type("Config", (), {"owner_ids": []})()
    bot.owner_ids = []
    bot.user.id = 9998
    bot.get_guild = MagicMock(return_value=None)
    bot.dispatch = MagicMock()
    service = AutoModService(bot)
    guild_id = 616161
    await db.execute("INSERT INTO automod_settings (guild_id) VALUES (?)", (guild_id,))
    await db.execute(
        "UPDATE automod_settings SET enabled=1, mentions_enabled=1, mention_limit=2, "
        "actions_json=?, phishing_protection=0, dangerous_attachments_blocked=0, "
        "bad_words_enabled=0, invites_blocked=0, links_blocked=0, caps_enabled=0, "
        "emojis_enabled=0, flood_enabled=0, repeat_enabled=0, zalgo_blocked=0 "
        "WHERE guild_id=?",
        ('{"mentions":"timeout"}', guild_id),
    )

    message = MagicMock(spec=discord.Message)
    message.id = 616162
    message.content = "<@222222222222222222> <@222222222222222222> <@222222222222222222>"
    message.guild = MagicMock(
        spec=discord.Guild, id=guild_id, owner_id=919191, name="AutoMod test"
    )
    message.guild.me = MagicMock(spec=discord.Member)
    message.guild.me.top_role.position = 10
    message.channel = MagicMock(spec=discord.TextChannel, id=616163)
    message.channel.permissions_for.return_value = discord.Permissions(
        moderate_members=failure != "missing_permission",
        manage_messages=True,
    )
    message.channel.send = AsyncMock(
        side_effect=(
            discord.Forbidden(MagicMock(), "send permission missing")
            if failure == "notification"
            else None
        )
    )
    message.author = MagicMock(spec=discord.Member, id=616164, bot=False)
    message.author.guild = message.guild
    message.author.guild_permissions = discord.Permissions(administrator=False)
    message.author.roles = []
    message.author.top_role.position = 1 if failure != "hierarchy" else 10
    if failure == "api":
        message.author.timeout = AsyncMock(
            side_effect=discord.Forbidden(MagicMock(), "missing permission")
        )
    else:
        message.author.timeout = AsyncMock()
    message.delete = AsyncMock()
    message.mentions = []
    message.role_mentions = []
    message.mention_everyone = False
    message.attachments = []
    message.stickers = []

    try:
        await service.on_message(message)
        row = await db.fetchone(
            "SELECT action_taken, action_success, action_error FROM automod_violations "
            "WHERE guild_id=? AND message_id=?",
            (guild_id, message.id),
        )
        assert row is not None
        assert row["action_success"] == expected_success
        assert row["action_error"] == expected_error
        if failure is None:
            assert row["action_taken"] == "timeout_5m+delete"
            message.author.timeout.assert_awaited_once()
        else:
            if failure in {"api", "missing_permission", "hierarchy"}:
                assert "_failed" in row["action_taken"]
            if failure == "notification":
                assert row["action_taken"] == "timeout_5m+delete+notification_failed:Forbidden"
            if failure in {"api", "notification"}:
                message.author.timeout.assert_awaited_once()
            else:
                message.author.timeout.assert_not_awaited()
    finally:
        await db.close()
