"""Verify AutoMod commands persist into the real SQLite schema, not mocks."""

import os
import sys
from unittest.mock import AsyncMock, MagicMock

sys.path.insert(0, os.getcwd())

import pytest

from bot.cogs.automod.cog import AutoMod
from bot.core.context import UnifiedContext
from bot.database.sqlite_manager import SQLiteDatabaseManager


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
