import asyncio
from unittest.mock import AsyncMock, MagicMock
from pathlib import Path
import pytest
import discord

from bot.cogs.economy.cog import EconomyCog
from bot.core.context import UnifiedContext
from bot.database.sqlite_manager import SQLiteDatabaseManager
from bot.database.repositories.sqlite_repos import EconomyRepository


def run_async(coro):
    return asyncio.run(coro)


def test_eco_log_requires_admin(tmp_path: Path):
    async def _test():
        db_file = tmp_path / "test_economy_log_perm.sqlite"
        manager = SQLiteDatabaseManager(db_path=db_file)
        await manager.connect()
        repo = EconomyRepository(manager)

        bot = MagicMock()
        bot.economy_repo = repo
        cog = EconomyCog(bot)

        guild = MagicMock()
        guild.id = 1001
        guild.name = "TestGuild"

        # non-admin
        author = MagicMock()
        author.id = 2001
        author.guild_permissions.administrator = False
        ctx = MagicMock()
        ctx.guild = guild
        ctx.author = author
        ctx.send_error = AsyncMock()
        ctx.reply = AsyncMock()

        # seed a transaction so query would return something if allowed
        await repo.log_transaction(1001, 2001, None, "daily", 100, "system")

        await cog._execute_log(ctx)
        ctx.send_error.assert_awaited_once()
        ctx.reply.assert_not_awaited()

        # admin
        author.guild_permissions.administrator = True
        ctx2 = MagicMock()
        ctx2.guild = guild
        ctx2.author = author
        ctx2.send_error = AsyncMock()
        ctx2.reply = AsyncMock()
        await cog._execute_log(ctx2)
        ctx2.send_error.assert_not_awaited()
        ctx2.reply.assert_awaited_once()

        await manager.close()

    run_async(_test())
