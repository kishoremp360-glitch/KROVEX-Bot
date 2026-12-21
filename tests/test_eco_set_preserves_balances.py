import asyncio
from unittest.mock import AsyncMock, MagicMock
from pathlib import Path

from bot.cogs.economy.cog import EconomyCog
from bot.database.sqlite_manager import SQLiteDatabaseManager
from bot.database.repositories.sqlite_repos import EconomyRepository


def run_async(coro):
    return asyncio.run(coro)


def test_eco_set_bank_preserves_wallet(tmp_path: Path):
    async def _test():
        db_file = tmp_path / "test_economy_set_bank.sqlite"
        manager = SQLiteDatabaseManager(db_path=db_file)
        await manager.connect()
        repo = EconomyRepository(manager)

        bot = MagicMock()
        bot.economy_repo = repo
        cog = EconomyCog(bot)

        guild = MagicMock(); guild.id = 1001
        author = MagicMock(); author.id = 1; author.guild_permissions.administrator = True
        member = MagicMock(); member.id = 2001; member.mention = "<@2001>"
        ctx = MagicMock(); ctx.guild = guild; ctx.author = author
        ctx.send_error = AsyncMock(); ctx.send_success = AsyncMock(); ctx.reply = AsyncMock()

        await repo.add_money(1001, 2001, 500, "wallet")
        await repo.add_money(1001, 2001, 200, "bank")

        await cog._execute_set(ctx, member, 999, "bank")
        bal = await repo.get_balance(1001, 2001)
        assert bal["wallet"] == 500
        assert bal["bank"] == 999

        await cog._execute_set(ctx, member, 123, "wallet")
        bal2 = await repo.get_balance(1001, 2001)
        assert bal2["wallet"] == 123
        assert bal2["bank"] == 999

        await manager.close()

    run_async(_test())
