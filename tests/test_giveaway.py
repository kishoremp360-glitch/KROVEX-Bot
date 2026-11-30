"""Unit tests for KROVEX Scheduled Interactive Giveaway Subsystem."""

from __future__ import annotations

from datetime import datetime, timezone, timedelta
from unittest.mock import AsyncMock, MagicMock, patch
import pytest
import discord

from bot.core.context import UnifiedContext
from bot.cogs.giveaways.cog import Giveaways, GiveawayEnterView, parse_duration_string
from bot.database.models import GiveawayRecord


def test_parse_duration_string():
    """Verify duration parsing across various units and formats."""
    assert parse_duration_string("30s") == 30
    assert parse_duration_string("10m") == 600
    assert parse_duration_string("1h") == 3600
    assert parse_duration_string("2d") == 172800
    assert parse_duration_string("1h30m") == 5400
    assert parse_duration_string("15") == 900  # Raw integer treated as minutes
    assert parse_duration_string("invalid") is None
    assert parse_duration_string("") is None


@pytest.fixture
def mock_bot():
    bot = MagicMock()
    bot.user = MagicMock()
    bot.user.id = 1570428426974662718
    bot.user.name = "KROVEX"
    bot.add_view = MagicMock()
    bot.giveaway_repo = MagicMock()
    bot.giveaway_repo.create_giveaway = AsyncMock(return_value=1)
    bot.giveaway_repo.get_giveaway = AsyncMock()
    bot.giveaway_repo.get_giveaway_by_message = AsyncMock()
    bot.giveaway_repo.get_active_giveaways = AsyncMock(return_value=[])
    bot.giveaway_repo.add_entry = AsyncMock(return_value=True)
    bot.giveaway_repo.remove_entry = AsyncMock(return_value=True)
    bot.giveaway_repo.get_entries = AsyncMock(return_value=[111, 222])
    bot.giveaway_repo.get_entry_count = AsyncMock(return_value=2)
    bot.giveaway_repo.mark_ended = AsyncMock()
    return bot


def _make_ctx(guild_id: int = 999888, author_id: int = 12345):
    ctx = MagicMock(spec=UnifiedContext)
    ctx.guild = MagicMock(spec=discord.Guild)
    ctx.guild.id = guild_id
    ctx.guild.name = "Test Guild"
    ctx.guild.owner_id = author_id
    ctx.channel = MagicMock(spec=discord.TextChannel)
    ctx.channel.id = 777777
    ctx.channel.send = AsyncMock()
    ctx.author = MagicMock(spec=discord.Member)
    ctx.author.id = author_id
    ctx.author.name = "TestHost"
    ctx.author.mention = f"<@{author_id}>"
    ctx.author.guild_permissions.manage_guild = True
    ctx.author.guild_permissions.administrator = True
    ctx.reply = AsyncMock()
    ctx.send_success = AsyncMock()
    ctx.send_error = AsyncMock()
    return ctx


@pytest.mark.asyncio
async def test_giveaway_start(mock_bot):
    """Verify /giveaway start posts embed, binds persistent view, and saves to database."""
    cog = Giveaways(mock_bot)
    ctx = _make_ctx()

    sent_msg = MagicMock(spec=discord.Message)
    sent_msg.id = 888888
    sent_msg.edit = AsyncMock()
    ctx.channel.send.return_value = sent_msg

    await cog._execute_start(ctx, prize="Discord Nitro", duration="10m", winners=1)

    ctx.channel.send.assert_awaited()
    sent_embed = ctx.channel.send.call_args[1]["embed"]
    assert "Discord Nitro" in sent_embed.title
    assert "Hosted By:" in sent_embed.description

    mock_bot.giveaway_repo.create_giveaway.assert_awaited()
    sent_msg.edit.assert_awaited()
    mock_bot.add_view.assert_called()
    ctx.send_success.assert_awaited()


@pytest.mark.asyncio
async def test_giveaway_entry_toggle(mock_bot):
    """Verify clicking entry button enters on first click, and toggles leave on second click."""
    gw_record = GiveawayRecord(
        giveaway_id=1,
        guild_id=999888,
        channel_id=777777,
        message_id=888888,
        prize="Discord Nitro",
        winners_count=1,
        ends_at=datetime.now(timezone.utc) + timedelta(minutes=10),
        host_id=12345,
        ended=False,
    )
    mock_bot.giveaway_repo.get_giveaway.return_value = gw_record

    view = GiveawayEnterView(mock_bot, giveaway_id=1, entry_count=0)

    # First click: enters
    mock_bot.giveaway_repo.add_entry.return_value = True
    interaction = MagicMock(spec=discord.Interaction)
    interaction.user.id = 55555
    interaction.response.send_message = AsyncMock()
    interaction.response.edit_message = AsyncMock()
    interaction.followup.send = AsyncMock()

    await view.entry_button.callback(interaction)

    mock_bot.giveaway_repo.add_entry.assert_awaited_with(1, 55555)
    interaction.followup.send.assert_awaited()
    assert "You have entered" in interaction.followup.send.call_args[0][0]

    # Second click: leaves (toggle)
    mock_bot.giveaway_repo.add_entry.return_value = False
    mock_bot.giveaway_repo.get_entry_count.return_value = 0
    await view.entry_button.callback(interaction)

    mock_bot.giveaway_repo.remove_entry.assert_awaited_with(1, 55555)
    assert "You have left" in interaction.followup.send.call_args[0][0]


@pytest.mark.asyncio
async def test_giveaway_resolution(mock_bot):
    """Verify expired giveaway resolution announces winners and disables view."""
    cog = Giveaways(mock_bot)
    gw = GiveawayRecord(
        giveaway_id=1,
        guild_id=999888,
        channel_id=777777,
        message_id=888888,
        prize="Steam Gift Card",
        winners_count=1,
        ends_at=datetime.now(timezone.utc) - timedelta(minutes=1),
        host_id=12345,
        ended=False,
    )
    mock_bot.giveaway_repo.get_entries.return_value = [999111]

    channel = MagicMock(spec=discord.TextChannel)
    msg = MagicMock(spec=discord.Message)
    msg.edit = AsyncMock()
    channel.fetch_message = AsyncMock(return_value=msg)
    channel.send = AsyncMock()
    mock_bot.get_channel.return_value = channel

    await cog._resolve_giveaway(gw)

    mock_bot.giveaway_repo.mark_ended.assert_awaited_with(1)
    msg.edit.assert_awaited()
    ended_embed = msg.edit.call_args[1]["embed"]
    assert "Giveaway Ended!" in ended_embed.title
    assert "999111" in channel.send.call_args[0][0]


@pytest.mark.asyncio
async def test_giveaway_reroll(mock_bot):
    """Verify rerolling an ended giveaway picks new winners."""
    cog = Giveaways(mock_bot)
    ctx = _make_ctx()
    gw = GiveawayRecord(
        giveaway_id=1,
        guild_id=999888,
        channel_id=777777,
        message_id=888888,
        prize="Nitro Basic",
        winners_count=1,
        ends_at=datetime.now(timezone.utc) - timedelta(days=1),
        host_id=12345,
        ended=True,
    )
    mock_bot.giveaway_repo.get_giveaway_by_message.return_value = gw
    mock_bot.giveaway_repo.get_entries.return_value = [2001, 2002]

    channel = MagicMock(spec=discord.TextChannel)
    channel.send = AsyncMock()
    mock_bot.get_channel.return_value = channel

    await cog._execute_reroll(ctx, "888888", winners=1)

    channel.send.assert_awaited()
    assert "Giveaway Reroll" in channel.send.call_args[0][0]
    ctx.send_success.assert_awaited()
