"""Advanced Moderation Platform service helpers for KROVEX Phase 3."""
from __future__ import annotations

from typing import Any, Dict, Optional
from urllib.parse import urlparse

import discord

from bot.core.event_bus import KrovexEvent
from bot.utils.embeds import EmbedBuilder

BRAND_PURPLE = 0x8B5CF6
SUCCESS_COLOR = 0x22C55E
WARNING_COLOR = 0xF59E0B
ERROR_COLOR = 0xEF4444


def validate_evidence_url(url: str) -> tuple[bool, str]:
    """Validate that an evidence link is an http(s) URL."""
    cleaned = (url or "").strip()
    if not cleaned or len(cleaned) > 512:
        return False, "Evidence URL must be between 1 and 512 characters."
    parsed = urlparse(cleaned)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return False, "Evidence URL must start with http:// or https:// and include a host."
    return True, cleaned


async def emit_moderation_event(
    bot: Any,
    event_name: str,
    *,
    guild_id: int,
    actor_id: Optional[int] = None,
    payload: Optional[Dict[str, Any]] = None,
) -> None:
    """Safely publish a moderation platform event to the KROVEX EventBus if available."""
    bus = getattr(bot, "event_bus", None)
    if bus is None:
        return
    try:
        await bus.emit(
            KrovexEvent(
                event_type=event_name,
                guild_id=guild_id,
                actor_id=actor_id,
                payload=payload or {},
            )
        )
    except Exception:
        pass


def build_case_detail_embed(case: Dict[str, Any]) -> discord.Embed:
    """Render an extended moderation case embed with notes, evidence, and status."""
    status = str(case.get("status") or ("active" if case.get("active", 1) else "resolved"))
    color = BRAND_PURPLE if status == "active" else (WARNING_COLOR if status == "reversed" else SUCCESS_COLOR)
    embed = EmbedBuilder.base(
        title=f"📁 Moderation Case #{case['case_id']} • {case.get('action', 'ACTION')}",
        description=(
            f"**Target:** <@{case['user_id']}> (`{case['user_id']}`)\n"
            f"**Moderator:** <@{case['moderator_id']}> (`{case['moderator_id']}`)\n"
            f"**Status:** `{status.upper()}`\n"
            f"**Reason:** {case.get('reason') or 'No reason provided'}"
        ),
        color=color,
    )
    if case.get("mod_notes"):
        embed.add_field(name="Moderator Notes", value=str(case["mod_notes"])[:1024], inline=False)
    if case.get("evidence_url"):
        embed.add_field(name="Evidence", value=str(case["evidence_url"])[:1024], inline=False)
    if case.get("reversed_by"):
        embed.add_field(
            name="Resolution / Reversal",
            value=f"By <@{case['reversed_by']}> — {case.get('reversal_reason') or 'No note'}",
            inline=False,
        )
    if case.get("created_at"):
        embed.set_footer(text=f"Created: {case['created_at']}")
    return embed
