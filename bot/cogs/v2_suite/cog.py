"""KROVEX V2 Suite — Hybrid commands for Performance, Knowledge Base, and System Operations.
Commands moved to DevPlatformCog in admin/developer.py to avoid /dev group conflict.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import discord
from discord.ext import commands

if TYPE_CHECKING:
    from bot.core.bot import DeathBot


class V2SuiteCog(commands.Cog, name="v2_suite"):
    """Hybrid commands exposing KROVEX V2 backend services.
    Commands registered in DevPlatformCog (/dev group) to avoid group conflicts.
    """

    def __init__(self, bot: "DeathBot") -> None:
        self.bot = bot

    def _is_owner(self, user_id: int) -> bool:
        raw = getattr(getattr(self.bot, "config", None), "owner_ids", []) or []
        return user_id in raw or str(user_id) in {str(x) for x in raw}


async def setup(bot: "DeathBot") -> None:
    # Commands registered in DevPlatformCog
    pass
