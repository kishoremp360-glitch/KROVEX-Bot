import asyncio
from unittest.mock import AsyncMock, MagicMock
from pathlib import Path

from bot.cogs.leveling.cog import LevelingCog, LevelResetConfirmView
from bot.database.sqlite_manager import SQLiteDatabaseManager
from bot.database.repositories.sqlite_repos import LevelRepository


def run_async(coro):
    return asyncio.run(coro)


class _FakeView:
    def __init__(self, confirmed):
        self.confirmed = confirmed
    async def wait(self):
        return


def test_level_reset_confirm_view_blocks_other_user():
    async def _test():
        view = LevelResetConfirmView(actor_id=10, scope_label='server')
        interaction = MagicMock()
        interaction.user.id = 99
        interaction.response.send_message = AsyncMock()
        ok = await view.interaction_check(interaction)
        assert ok is False
        interaction.response.send_message.assert_awaited_once()
    run_async(_test())


def test_levelreset_requires_confirmation_and_cancels(tmp_path: Path, monkeypatch):
    async def _test():
        db_file = tmp_path / "level_reset.sqlite"
        manager = SQLiteDatabaseManager(db_path=db_file)
        await manager.connect()
        repo = LevelRepository(manager)
        await repo.add_xp(1, 100, 500)
        await repo.add_xp(1, 200, 300)

        bot = MagicMock(); bot.level_repo = repo
        cog = LevelingCog.__new__(LevelingCog)
        cog.bot = bot
        # bypass manager check
        async def _mgr(ctx): return True
        cog._is_level_manager = _mgr

        guild = MagicMock(); guild.id = 1
        author = MagicMock(); author.id = 10; author.guild_permissions.administrator = True
        ctx = MagicMock(); ctx.guild=guild; ctx.author=author
        ctx.send_error=AsyncMock(); ctx.send_success=AsyncMock(); ctx.reply=AsyncMock()

        monkeypatch.setattr('bot.cogs.leveling.cog.LevelResetConfirmView', lambda *a, **k: _FakeView(False))
        await cog._execute_levelreset(ctx)
        # data should remain
        row = await repo.get_member(1,100)
        assert row['xp'] == 500
        ctx.send_success.assert_not_awaited()

        ctx2 = MagicMock(); ctx2.guild=guild; ctx2.author=author
        ctx2.send_error=AsyncMock(); ctx2.send_success=AsyncMock(); ctx2.reply=AsyncMock()
        monkeypatch.setattr('bot.cogs.leveling.cog.LevelResetConfirmView', lambda *a, **k: _FakeView(True))
        await cog._execute_levelreset(ctx2)
        row2 = await repo.get_member(1,100)
        assert row2['xp'] == 0
        ctx2.send_success.assert_awaited_once()
        await manager.close()
    run_async(_test())
