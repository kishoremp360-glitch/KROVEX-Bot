import pytest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import discord
from discord import app_commands

from bot.core.error_handler import GlobalErrorHandler


class _Resp:
    def __init__(self):
        self.is_done = MagicMock(return_value=False)
        self.send_message = AsyncMock()
    def is_done(self):
        return False


@pytest.mark.asyncio
async def test_command_not_found_sends_friendly_ephemeral_message():
    bot = SimpleNamespace()
    cog = GlobalErrorHandler(bot)
    interaction = SimpleNamespace()
    interaction.command = None
    interaction.data = {'name': 'status'}
    interaction.guild = SimpleNamespace(id=1560990395666538529)
    interaction.channel = SimpleNamespace(id=1)
    interaction.user = SimpleNamespace(id=2)
    interaction.response = SimpleNamespace(is_done=lambda: False, send_message=AsyncMock())
    interaction.followup = SimpleNamespace(send=AsyncMock())

    err = app_commands.CommandNotFound('status', [])
    await cog.handle_slash_error(interaction, err)

    interaction.response.send_message.assert_awaited_once()
    kwargs = interaction.response.send_message.await_args.kwargs
    assert kwargs.get('ephemeral') is True
    embed = kwargs.get('embed')
    assert embed is not None
    text = (embed.title or '') + '\n' + (embed.description or '')
    assert 'status' in text.lower()
    assert 'not available' in text.lower()
    assert 'Traceback' not in text


@pytest.mark.asyncio
async def test_command_not_found_uses_followup_when_acknowledged():
    bot = SimpleNamespace()
    cog = GlobalErrorHandler(bot)
    interaction = SimpleNamespace()
    interaction.command = None
    interaction.data = {'name': 'automod'}
    interaction.guild = SimpleNamespace(id=1)
    interaction.channel = SimpleNamespace(id=2)
    interaction.user = SimpleNamespace(id=3)
    interaction.response = SimpleNamespace(is_done=lambda: True, send_message=AsyncMock())
    interaction.followup = SimpleNamespace(send=AsyncMock())

    err = app_commands.CommandNotFound('automod', [])
    await cog.handle_slash_error(interaction, err)

    interaction.followup.send.assert_awaited_once()
    interaction.response.send_message.assert_not_awaited()
