from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from bot.cogs.moderation.cog import Moderation
from bot.core.context import UnifiedContext


def _make_ctx(author, guild, bot):
    ctx = MagicMock()
    ctx.author = author
    ctx.guild = guild
    ctx.bot = bot
    ctx.channel = MagicMock()
    ctx.channel.id = 999
    ctx.send = AsyncMock()
    ctx.send_error = AsyncMock()
    ctx.send_success = AsyncMock()
    ctx.defer = AsyncMock()
    ctx.reply = AsyncMock()
    return ctx


@pytest.mark.asyncio
async def test_bulk_timeout_uses_moderate_members_permission_and_minutes():
    guild = MagicMock(spec=discord.Guild)
    guild.id = 123
    guild.owner_id = 999

    bot_member = MagicMock(spec=discord.Member)
    bot_member.id = 500
    bot_member.guild_permissions = SimpleNamespace(moderate_members=True, ban_members=True, kick_members=True)
    bot_member.top_role = SimpleNamespace(position=200)
    guild.me = bot_member

    author = MagicMock(spec=discord.Member)
    author.id = 1
    author.guild_permissions = SimpleNamespace(administrator=True)
    author.top_role = SimpleNamespace(position=100)
    author.guild = guild

    target = MagicMock(spec=discord.Member)
    target.id = 55
    target.mention = '<@55>'
    target.top_role = SimpleNamespace(position=1)
    target.bot = False
    target.timeout = AsyncMock()
    guild.get_member.return_value = target

    bot = MagicMock()
    bot.moderation_repo = MagicMock()
    bot.moderation_repo.add_case = AsyncMock()
    bot.db = MagicMock()
    bot.config = SimpleNamespace(owner_ids=[])

    cog = Moderation(bot)
    cog._dispatch_audit = MagicMock()

    raw_ctx = _make_ctx(author, guild, bot)
    ctx = UnifiedContext.from_prefix(raw_ctx)
    await cog._execute_bulk_action(ctx, 'timeout', '55', 'testing', minutes=25)

    target.timeout.assert_awaited_once()
    kwargs = target.timeout.await_args.kwargs
    assert 'reason' in kwargs
    delta = target.timeout.await_args.args[0] - __import__('datetime').datetime.now(__import__('datetime').timezone.utc)
    assert 24 * 60 <= delta.total_seconds() <= 26 * 60
    raw_ctx.send_error.assert_not_awaited()
