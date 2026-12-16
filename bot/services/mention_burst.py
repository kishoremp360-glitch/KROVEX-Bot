"""KROVEX Mention Alert Anti-Spam & Smart Burst Grouping."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Deque, Dict, List, Optional, Tuple

import discord


@dataclass
class MentionEventRecord:
    message_id: int
    guild_id: int
    channel_id: int
    recipient_id: int
    author_id: int
    author_name: str
    guild_name: str
    channel_name: str
    jump_url: str
    timestamp: float


class MentionBurstDetector:
    """Rolling-window mention burst detector with message-ID idempotency."""

    def __init__(
        self,
        threshold: int = 9,
        window_seconds: float = 10.0,
        cooldown_seconds: float = 10.0,
        max_links: int = 10,
        enabled: bool = True,
    ) -> None:
        self.threshold = max(2, int(threshold))
        self.window_seconds = max(1.0, float(window_seconds))
        self.cooldown_seconds = max(1.0, float(cooldown_seconds))
        self.max_links = max(1, int(max_links))
        self.enabled = enabled
        self._processed_ids: set[int] = set()
        self._windows: Dict[Tuple[int, int], Deque[MentionEventRecord]] = {}
        self._last_summary_at: Dict[Tuple[int, int], float] = {}

    def record_and_evaluate(self, event: MentionEventRecord) -> dict:
        """
        Record a qualifying mention event.
        Returns:
          - {"action": "duplicate"} if message_id was already processed for this (guild, recipient)
          - {"action": "normal"} if below burst threshold
          - {"action": "burst_summary", "events": [...]} if threshold reached & cooldown elapsed
          - {"action": "burst_buffered", "count": N} if in active burst cooldown
        """
        key = (event.guild_id, event.recipient_id)
        dedup_key = hash((event.message_id, event.guild_id, event.recipient_id))
        if dedup_key in self._processed_ids:
            return {"action": "duplicate"}
        self._processed_ids.add(dedup_key)

        if not self.enabled:
            return {"action": "normal"}

        dq = self._windows.setdefault(key, deque())
        cutoff = event.timestamp - self.window_seconds
        while dq and dq[0].timestamp < cutoff:
            dq.popleft()
        dq.append(event)

        if len(dq) < self.threshold:
            return {"action": "normal"}

        last_sent = self._last_summary_at.get(key, 0.0)
        if (event.timestamp - last_sent) >= self.cooldown_seconds:
            self._last_summary_at[key] = event.timestamp
            return {"action": "burst_summary", "events": list(dq)}

        return {"action": "burst_buffered", "count": len(dq)}

    def build_burst_embed(self, events: List[MentionEventRecord]) -> discord.Embed:
        """Build a grouped ⚡ MENTION BURST DETECTED embed with safe links."""
        first = events[0]
        latest = events[-1]
        senders = ", ".join(dict.fromkeys(e.author_name for e in events))[:200]
        links = [f"[Msg #{i+1}]({e.jump_url})" for i, e in enumerate(events[: self.max_links])]
        if len(events) > self.max_links:
            links.append(f"...and {len(events) - self.max_links} more")

        embed = discord.Embed(
            title="⚡ MENTION BURST DETECTED",
            description=(
                f"**{len(events)}** qualifying mentions detected within **{int(self.window_seconds)}s**.\n"
                f"**Server:** {latest.guild_name}\n"
                f"**Channel:** <#{latest.channel_id}> (`#{latest.channel_name}`)\n"
                f"**Senders:** {senders}"
            ),
            color=discord.Color.gold(),
            timestamp=datetime.fromtimestamp(latest.timestamp, tz=timezone.utc),
        )
        embed.add_field(name="Original Messages", value=" • ".join(links), inline=False)
        embed.add_field(
            name="Window",
            value=f"First: <t:{int(first.timestamp)}:T> | Latest: <t:{int(latest.timestamp)}:T>",
            inline=False,
        )
        embed.set_footer(text="KROVEX • MENTION BURST PROTECTION")
        return embed
