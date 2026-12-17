"""KROVEX V2 Suite — Hybrid commands for Performance, Knowledge Base, and System Operations."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import discord
from discord.ext import commands

if TYPE_CHECKING:
    from bot.core.bot import DeathBot


class V2SuiteCog(commands.Cog, name="v2_suite"):
    """Hybrid commands exposing KROVEX V2 backend services."""

    def __init__(self, bot: "DeathBot") -> None:
        self.bot = bot

    def _is_owner(self, user_id: int) -> bool:
        raw = getattr(getattr(self.bot, "config", None), "owner_ids", []) or []
        return user_id in raw or str(user_id) in {str(x) for x in raw}

    @commands.hybrid_command(name="perf", description="View live KROVEX performance metrics (Owner only).")
    async def perf_status(self, ctx: commands.Context) -> None:
        if not self._is_owner(ctx.author.id):
            await ctx.send("❌ Owner-only command.", ephemeral=True)
            return
        from bot.services.performance_monitor import PerformanceMonitorService
        svc = getattr(self.bot, "_performance_monitor_service", None) or PerformanceMonitorService(Path("db/performance_monitor.sqlite"))
        ov = svc.get_system_overview(gateway_latency_ms=round(float(getattr(self.bot, "latency", 0.0)) * 1000, 2))
        embed = discord.Embed(title="⚡ KROVEX Performance Overview", color=discord.Color.purple())
        embed.add_field(name="Uptime", value=f"{ov['uptime_seconds']}s", inline=True)
        embed.add_field(name="Gateway", value=f"{ov['gateway_latency_ms']} ms", inline=True)
        await ctx.send(embed=embed, ephemeral=True)

    @commands.hybrid_command(name="kb", description="Search KROVEX Knowledge Base documentation.")
    async def kb_lookup(self, ctx: commands.Context, *, query: str) -> None:
        if not query.strip():
            await ctx.send("❌ Please provide a search query.", ephemeral=True)
            return
        from bot.services.knowledge_base import KnowledgeBaseService
        svc = getattr(self.bot, "_knowledge_base_service", None) or KnowledgeBaseService(Path("db/knowledge_base.sqlite"))
        ans = svc.answer_question(query, is_bot_owner=self._is_owner(ctx.author.id))
        embed = discord.Embed(title="📚 KROVEX Knowledge Base", description=ans["answer"], color=discord.Color.teal())
        await ctx.send(embed=embed)


async def setup(bot: "DeathBot") -> None:
    await bot.add_cog(V2SuiteCog(bot))
