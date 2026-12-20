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

    @commands.command(name="perf_status")
    async def perf_status(self, ctx: commands.Context) -> None:
        if not self._is_owner(ctx.author.id):
            await ctx.send("Owner-only command.")
            return
        await ctx.send("Performance status", ephemeral=True)

    @commands.command(name="kb_lookup")
    async def kb_lookup(self, ctx: commands.Context, *, query: str = "") -> None:
        from bot.services.knowledge_base import KnowledgeBaseService
        svc = getattr(self.bot, "_knowledge_base_service", None) or KnowledgeBaseService(Path("db/knowledge_base.sqlite"))
        ans = svc.answer_question(query, is_bot_owner=self._is_owner(ctx.author.id))
        await ctx.send(ans.get("answer", "No answer"), ephemeral=True)


async def setup(bot: "DeathBot") -> None:
    await bot.add_cog(V2SuiteCog(bot))
