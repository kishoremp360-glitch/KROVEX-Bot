from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
import discord

from bot.core.bot import DeathBot
from bot.config import BotConfig


def _make_bot(dev_guild_id=None, allow_global=False):
    bot = DeathBot(config=BotConfig.from_env(validate=False))
    bot.config = SimpleNamespace(
        **{**bot.config.__dict__, "dev_guild_id": dev_guild_id, "allow_global_command_sync": allow_global}
    )
    bot.tree.copy_global_to = MagicMock()
    bot.tree.sync = AsyncMock(return_value=[object(), object(), object()])
    return bot


@pytest.mark.asyncio
async def test_dev_guild_sync_success():
    bot = _make_bot(dev_guild_id=1560990395666538529, allow_global=False)
    result = await bot.sync_app_commands()

    bot.tree.copy_global_to.assert_called_once()
    bot.tree.sync.assert_awaited_once()
    assert result["dev_guild_sync_attempted"] is True
    assert result["dev_guild_sync_success"] is True
    assert result["dev_guild_commands_synced"] == 3
    assert result["dev_guild_id"] == 1560990395666538529
    assert result["global_sync_attempted"] is False
    assert result["global_sync_success"] is False
    assert result["global_sync_skipped"] is True
    assert result["errors"] == []


@pytest.mark.asyncio
async def test_global_sync_success_only_when_enabled():
    bot = _make_bot(dev_guild_id=None, allow_global=True)
    result = await bot.sync_app_commands()

    bot.tree.copy_global_to.assert_not_called()
    bot.tree.sync.assert_awaited_once_with()
    assert result["dev_guild_sync_attempted"] is False
    assert result["dev_guild_sync_skipped"] is True
    assert result["global_sync_attempted"] is True
    assert result["global_sync_success"] is True
    assert result["global_commands_synced"] == 3


@pytest.mark.asyncio
async def test_both_skipped_when_no_dev_guild_and_global_disabled():
    bot = _make_bot(dev_guild_id=None, allow_global=False)
    result = await bot.sync_app_commands()

    bot.tree.copy_global_to.assert_not_called()
    bot.tree.sync.assert_not_awaited()
    assert result["dev_guild_sync_attempted"] is False
    assert result["dev_guild_sync_skipped"] is True
    assert result["global_sync_attempted"] is False
    assert result["global_sync_skipped"] is True
    assert result["skipped_reason"] == "DEV_GUILD_ID is not configured"


@pytest.mark.asyncio
async def test_dev_sync_failure_returns_error_and_no_global_attempt():
    bot = _make_bot(dev_guild_id=123, allow_global=True)
    bot.tree.sync = AsyncMock(side_effect=RuntimeError("guild sync boom"))
    result = await bot.sync_app_commands()

    assert result["dev_guild_sync_attempted"] is True
    assert result["dev_guild_sync_success"] is False
    assert result["global_sync_attempted"] is False
    assert result["global_sync_success"] is False
    assert result["errors"] and "guild sync boom" in result["errors"][0]


@pytest.mark.asyncio
async def test_global_sync_failure_after_dev_success_is_partial_failure():
    bot = _make_bot(dev_guild_id=123, allow_global=True)
    bot.tree.sync = AsyncMock(side_effect=[[object()], RuntimeError("global boom")])
    result = await bot.sync_app_commands()

    assert result["dev_guild_sync_attempted"] is True
    assert result["dev_guild_sync_success"] is True
    assert result["dev_guild_commands_synced"] == 1
    assert result["global_sync_attempted"] is True
    assert result["global_sync_success"] is False
    assert result["errors"] and "global boom" in result["errors"][0]


def _embed_text(embed: discord.Embed) -> str:
    parts = [embed.title or "", embed.description or ""]
    for f in embed.fields:
        parts.append(f.name or "")
        parts.append(f.value or "")
    return "\n".join(parts)


@pytest.mark.asyncio
async def test_owner_message_reports_dev_success_not_global():
    bot = _make_bot(dev_guild_id=1560990395666538529, allow_global=False)
    result = await bot.sync_app_commands()

    from bot.cogs.admin.owner_panel import OwnerDashboardCog
    cog = OwnerDashboardCog.__new__(OwnerDashboardCog)
    embed = cog._build_sync_result_embed(result)
    text = _embed_text(embed)

    assert "Development Slash Commands Synchronized" in (embed.title or "")
    assert "Global slash commands were synchronized successfully" not in text
    assert "Global slash command tree successfully synchronized" not in text
    assert "1560990395666538529" in text
    assert "ALLOW_GLOBAL_COMMAND_SYNC=false" in text


@pytest.mark.asyncio
async def test_owner_message_reports_no_sync_when_skipped():
    bot = _make_bot(dev_guild_id=None, allow_global=False)
    result = await bot.sync_app_commands()

    from bot.cogs.admin.owner_panel import OwnerDashboardCog
    cog = OwnerDashboardCog.__new__(OwnerDashboardCog)
    embed = cog._build_sync_result_embed(result)
    text = _embed_text(embed)

    assert "No Slash Commands Synchronized" in (embed.title or "")
    assert "DEV_GUILD_ID is not configured" in text
    assert "Global slash commands were synchronized successfully" not in text


@pytest.mark.asyncio
async def test_owner_message_reports_failure_without_false_success():
    result = {
        "dev_guild_sync_attempted": True,
        "dev_guild_id": 123,
        "dev_guild_sync_success": False,
        "dev_guild_commands_synced": 0,
        "global_sync_attempted": False,
        "global_sync_success": False,
        "global_commands_synced": 0,
        "global_sync_skipped": True,
        "dev_guild_sync_skipped": False,
        "skipped_reason": None,
        "errors": ["boom"],
    }
    from bot.cogs.admin.owner_panel import OwnerDashboardCog
    bot = _make_bot(dev_guild_id=123, allow_global=False)
    cog = OwnerDashboardCog.__new__(OwnerDashboardCog)
    embed = cog._build_sync_result_embed(result)
    text = _embed_text(embed)

    assert "Failed" in (embed.title or "")
    assert "Global slash commands were synchronized successfully" not in text
    assert "boom" in text
