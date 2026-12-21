import asyncio
from unittest.mock import AsyncMock, MagicMock
from pathlib import Path

from bot.cogs.economy.cog import EconomyCog
from bot.database.sqlite_manager import SQLiteDatabaseManager
from bot.database.repositories.sqlite_repos import EconomyRepository


def run_async(coro):
    return asyncio.run(coro)


class _FakeView:
    def __init__(self, confirmed):
        self.confirmed = confirmed
    async def wait(self):
        return


def test_eco_reset_guild_requires_confirmation(tmp_path: Path, monkeypatch):
    async def _test():
        db_file = tmp_path / "test_economy_reset.sqlite"
        manager = SQLiteDatabaseManager(db_path=db_file)
        await manager.connect()
        repo = EconomyRepository(manager)
        await repo.add_money(1001, 2001, 500, "wallet")

        bot = MagicMock(); bot.economy_repo = repo
        cog = EconomyCog(bot)
        guild = MagicMock(); guild.id = 1001
        author = MagicMock(); author.id = 1; author.guild_permissions.administrator = True
        ctx = MagicMock(); ctx.guild = guild; ctx.author = author
        ctx.send_error = AsyncMock(); ctx.send_success = AsyncMock(); ctx.reply = AsyncMock()

        # cancelled
        monkeypatch.setattr('bot.cogs.economy.cog.ResetConfirmView', lambda *a, **k: _FakeView(False))
        await cog._execute_reset(ctx, None)
        bal = await repo.get_balance(1001, 2001)
        assert bal['wallet'] == 500
        ctx.send_success.assert_not_awaited()

        # confirmed
        ctx2 = MagicMock(); ctx2.guild = guild; ctx2.author = author
        ctx2.send_error = AsyncMock(); ctx2.send_success = AsyncMock(); ctx2.reply = AsyncMock()
        monkeypatch.setattr('bot.cogs.economy.cog.ResetConfirmView', lambda *a, **k: _FakeView(True))
        await cog._execute_reset(ctx2, None)
        bal2 = await repo.get_balance(1001, 2001)
        assert bal2['wallet'] == 0
        ctx2.send_success.assert_awaited_once()

        await manager.close()

    run_async(_test())
