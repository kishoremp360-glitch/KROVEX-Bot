import asyncio
from unittest.mock import AsyncMock, MagicMock

from bot.cogs.moderation.appeals import ModerationAppeals


def run_async(coro):
    return asyncio.run(coro)


def test_appeal_status_requires_admin_runtime():
    async def _test():
        bot = MagicMock()
        bot.appeal_repo = MagicMock()
        cog = ModerationAppeals(bot)
        interaction = MagicMock()
        interaction.guild = MagicMock(); interaction.guild.owner_id = 1
        interaction.user = MagicMock(); interaction.user.id = 2
        interaction.user.guild_permissions.administrator = False
        interaction.response.send_message = AsyncMock()
        await cog.appeal_status.callback(cog, interaction)
        interaction.response.send_message.assert_awaited_once()
        assert 'Administrator permission required' in interaction.response.send_message.call_args.args[0]
        bot.appeal_repo.get_settings.assert_not_called()
    run_async(_test())


def test_appeal_view_requires_manage_messages_runtime():
    async def _test():
        bot = MagicMock()
        bot.appeal_repo = MagicMock()
        cog = ModerationAppeals(bot)
        interaction = MagicMock()
        interaction.guild = MagicMock(); interaction.guild.owner_id = 1; interaction.guild.id = 10
        interaction.user = MagicMock(); interaction.user.id = 2
        perms = MagicMock(); perms.manage_messages=False; perms.administrator=False
        interaction.user.guild_permissions = perms
        interaction.response.send_message = AsyncMock()
        await cog.appeal_view.callback(cog, interaction, 5)
        interaction.response.send_message.assert_awaited_once()
        assert 'Manage Messages permission required' in interaction.response.send_message.call_args.args[0]
        bot.appeal_repo.get_appeal.assert_not_called()
    run_async(_test())
