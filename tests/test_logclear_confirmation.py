import asyncio
from unittest.mock import AsyncMock, MagicMock

from bot.cogs.logging.cog import Logging


def run_async(coro):
    return asyncio.run(coro)


class _FakeView:
    def __init__(self, confirmed):
        self.confirmed = confirmed
    async def wait(self):
        return


def test_logclear_requires_confirmation(monkeypatch):
    async def _test():
        bot = MagicMock()
        bot.logging_repo = MagicMock()
        bot.logging_repo.clear_logs = AsyncMock(return_value=5)
        cog = Logging.__new__(Logging)
        cog.bot = bot

        guild = MagicMock(); guild.id = 1
        author = MagicMock(); author.id = 10
        ctx = MagicMock(); ctx.guild=guild; ctx.author=author
        ctx.send_success=AsyncMock(); ctx.reply=AsyncMock()

        monkeypatch.setattr('bot.cogs.logging.cog.LogClearConfirmView', lambda *a, **k: _FakeView(False))
        await cog._execute_logclear(ctx, None)
        bot.logging_repo.clear_logs.assert_not_awaited()
        ctx.send_success.assert_not_awaited()

        ctx2 = MagicMock(); ctx2.guild=guild; ctx2.author=author
        ctx2.send_success=AsyncMock(); ctx2.reply=AsyncMock()
        monkeypatch.setattr('bot.cogs.logging.cog.LogClearConfirmView', lambda *a, **k: _FakeView(True))
        await cog._execute_logclear(ctx2, 'msg_delete')
        bot.logging_repo.clear_logs.assert_awaited_once_with(1, 'msg_delete')
        ctx2.send_success.assert_awaited_once()
    run_async(_test())
