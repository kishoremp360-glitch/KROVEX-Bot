"""Tests for KROVEX P0 Hotfix — Owner Panel Invalid Emoji Failure."""

from __future__ import annotations

import discord

from bot.utils.emojis import resolve_safe_component_emoji


def test_resolve_safe_component_emoji() -> None:
    assert resolve_safe_component_emoji("⚡") == "⚡"
    custom = resolve_safe_component_emoji("<:krovex:123456789012345678>")
    assert isinstance(custom, discord.PartialEmoji)
    assert custom.id == 123456789012345678
    assert custom.name == "krovex"

    # Invalid ASCII / malformed / empty fall back safely
    assert resolve_safe_component_emoji("invalid_emoji_name", fallback="⚡") == "⚡"
    assert resolve_safe_component_emoji("<:bad:0>", fallback="🛡️") == "🛡️"
    assert resolve_safe_component_emoji("", fallback="⚡") == "⚡"
    assert resolve_safe_component_emoji(None, fallback=None) is None
