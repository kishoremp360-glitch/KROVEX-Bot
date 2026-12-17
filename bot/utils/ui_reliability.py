"""KROVEX Global Discord UI & Interaction Reliability V2."""

from __future__ import annotations

import logging
import time
from typing import Any, Optional

import discord

from bot.utils.emojis import resolve_safe_component_emoji

logger = logging.getLogger("death_bot.ui_reliability")


def validate_select_options(options: list[discord.SelectOption]) -> list[discord.SelectOption]:
    """Validate and normalize SelectOption labels, descriptions, values, emojis, and 1-25 limit."""
    if not options:
        return [discord.SelectOption(label="No options available", value="none")]
    validated: list[discord.SelectOption] = []
    for opt in options[:25]:
        label = (opt.label or "Option").strip()[:100]
        value = (opt.value or label).strip()[:100]
        desc = opt.description.strip()[:100] if opt.description else None
        emoji = resolve_safe_component_emoji(opt.emoji, fallback=None)
        validated.append(
            discord.SelectOption(
                label=label,
                value=value,
                description=desc,
                emoji=emoji,
                default=opt.default,
            )
        )
    return validated


def validate_button_spec(label: Optional[str], custom_id: Optional[str]) -> tuple[Optional[str], Optional[str]]:
    """Enforce Discord button label (<=80) and custom_id (<=100) limits."""
    clean_label = label.strip()[:80] if label else None
    clean_cid = custom_id.strip()[:100] if custom_id else None
    return clean_label, clean_cid


async def safe_defer(interaction: discord.Interaction, *, ephemeral: bool = True) -> bool:
    """Safely defer an interaction if not already responded; returns False on expired/NotFound."""
    try:
        if not interaction.response.is_done():
            await interaction.response.defer(ephemeral=ephemeral)
        return True
    except (discord.NotFound, discord.HTTPException) as exc:
        logger.warning("safe_defer failed (interaction_id=%s): %s", getattr(interaction, "id", "?"), exc)
        return False


async def safe_respond(
    interaction: discord.Interaction,
    content: Optional[str] = None,
    *,
    embed: Optional[discord.Embed] = None,
    view: Optional[discord.ui.View] = None,
    ephemeral: bool = True,
) -> bool:
    """Respond or followup without double-acknowledgement or crashing on expired interactions."""
    kwargs: dict[str, Any] = {"ephemeral": ephemeral}
    if content is not None:
        kwargs["content"] = content
    if embed is not None:
        kwargs["embed"] = embed
    if view is not None:
        kwargs["view"] = view
    try:
        if interaction.response.is_done():
            await interaction.followup.send(**kwargs)
        else:
            await interaction.response.send_message(**kwargs)
        return True
    except (discord.NotFound, discord.HTTPException) as exc:
        logger.warning("safe_respond failed (interaction_id=%s): %s", getattr(interaction, "id", "?"), exc)
        return False


class InteractionDebounce:
    """Prevents duplicate/rapid-click callback execution per (user_id, custom_id)."""

    def __init__(self, cooldown_seconds: float = 1.5) -> None:
        self.cooldown_seconds = max(0.1, float(cooldown_seconds))
        self._last_seen: dict[tuple[int, str], float] = {}

    def allow(self, user_id: int, custom_id: str, now_ts: Optional[float] = None) -> bool:
        now = now_ts if now_ts is not None else time.monotonic()
        key = (user_id, custom_id)
        last = self._last_seen.get(key)
        if last is not None and (now - last) < self.cooldown_seconds:
            return False
        self._last_seen[key] = now
        return True
