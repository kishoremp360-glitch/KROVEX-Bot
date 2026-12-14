"""Tests for Phase 7 Developer Platform (/dev & /owner)."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from bot.cogs.admin.developer import DevPlatformCog, OwnerModuleCog
from bot.core.event_bus import EventBus
from bot.core.module_registry import ModuleRegistry
from bot.core.task_registry import TaskRegistry


def _make_interaction(user_id: int) -> MagicMock:
    user = MagicMock(spec=discord.Member)
    user.id = user_id
    inter = MagicMock(spec=discord.Interaction)
    inter.guild = MagicMock(spec=discord.Guild)
    inter.user = user
    inter.channel = MagicMock()
    inter.response = MagicMock()
    inter.response.is_done.return_value = True
    inter.response.defer = AsyncMock()
    inter.followup = MagicMock()
    inter.followup.send = AsyncMock()
    return inter


@pytest.mark.asyncio
async def test_dev_platform_and_owner_module_controls(monkeypatch) -> None:
    monkeypatch.setattr("bot.cogs.admin.developer.is_bot_owner", lambda uid: uid == 999)
    reg = ModuleRegistry()
    bot = SimpleNamespace(
        module_registry=reg,
        event_bus=EventBus(),
        task_registry=TaskRegistry(),
        db_manager=SimpleNamespace(is_connected=True),
        soul_provider=None,
        music_service=None,
        workflow_engine=object(),
        latency=0.042,
        guilds=[1, 2],
    )
    dev_cog = DevPlatformCog(bot)  # type: ignore[arg-type]
    owner_cog = OwnerModuleCog(bot)  # type: ignore[arg-type]

    i_mods = _make_interaction(100)
    await dev_cog.dev_modules.callback(dev_cog, i_mods)
    assert "Module Registry" in str(i_mods.followup.send.call_args.kwargs["embeds"][0].title)

    await dev_cog.dev_module_info.callback(dev_cog, _make_interaction(100), "logging")
    await dev_cog.dev_module_health.callback(dev_cog, _make_interaction(100))
    await dev_cog.dev_integrations.callback(dev_cog, _make_interaction(100))
    await dev_cog.dev_api_status.callback(dev_cog, _make_interaction(100))

    # Non-owner rejected
    i_non_owner = _make_interaction(100)
    await owner_cog.owner_module.callback(owner_cog, i_non_owner, "disable", "economy")
    assert "Owner Only" in str(i_non_owner.followup.send.call_args.kwargs["embeds"][0].title)
    assert reg.get("economy").enabled is True

    # Core protected
    i_core = _make_interaction(999)
    await owner_cog.owner_module.callback(owner_cog, i_core, "disable", "core")
    assert "Protected Module" in str(i_core.followup.send.call_args.kwargs["embeds"][0].title)

    # Owner toggles allowlisted module
    await owner_cog.owner_module.callback(owner_cog, _make_interaction(999), "disable", "economy")
    assert reg.get("economy").enabled is False
    await owner_cog.owner_module.callback(owner_cog, _make_interaction(999), "enable", "economy")
    assert reg.get("economy").enabled is True
