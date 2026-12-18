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
    bot.get_cog = MagicMock(return_value=None)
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
