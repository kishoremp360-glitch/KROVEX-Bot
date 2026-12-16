from __future__ import annotations

import discord
from discord.ext import commands

from bot.services.ops_monitor import OpsMonitor


class OpsCog(commands.Cog, name="Ops"):
    """Owner-exclusive Autonomous Operations & Self-Healing commands."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    def _ops(self) -> OpsMonitor:
        m = getattr(self.bot, "_ops_monitor", None)
        if m is None:
            m = OpsMonitor(self.bot)
            self.bot._ops_monitor = m  # type: ignore[attr-defined]
        return m

    @commands.hybrid_group(name="ops", description="Bot Owner operational monitoring and diagnostics.")
    @commands.is_owner()
    async def ops(self, ctx: commands.Context) -> None:
        if ctx.invoked_subcommand is None:
            await ctx.send("Use `/ops status`, `/ops health`, `/ops diagnostics`, or `/ops incidents`.", ephemeral=True)

    @ops.command(name="status", description="Show overall KROVEX operational status.")
    @commands.is_owner()
    async def ops_status(self, ctx: commands.Context) -> None:
        h = self._ops().collect_health()
        await ctx.send(
            f"🛡️ **KROVEX Ops:** Gateway `{h['gateway']}` ({h['latency_ms']}ms) · DB `{h['database']}` · Vault `{h['vault']}` · AI `{h['ai']}`",
            ephemeral=True,
        )

    @ops.command(name="health", description="Run live health checks across all core services.")
    @commands.is_owner()
    async def ops_health(self, ctx: commands.Context) -> None:
        h = self._ops().collect_health()
        embed = discord.Embed(title="🩺 KROVEX Operations Health", color=discord.Color(0x22D3EE))
        for k in ("gateway", "database", "vault", "ai"):
            embed.add_field(name=k.upper(), value=f"`{h[k]}`", inline=True)
        embed.set_footer(text=f"Latency: {h['latency_ms']}ms")
        await ctx.send(embed=embed, ephemeral=True)

    @ops.command(name="diagnostics", description="Run runtime diagnostics.")
    @commands.is_owner()
    async def ops_diagnostics(self, ctx: commands.Context) -> None:
        h = self._ops().collect_health()
        await ctx.send(
            f"🔍 **Diagnostics:** Cogs=`{len(self.bot.cogs)}` · Guilds=`{len(self.bot.guilds)}` · Gateway=`{h['gateway']}`",
            ephemeral=True,
        )

    @ops.command(name="incidents", description="List recent operational incidents.")
    @commands.is_owner()
    async def ops_incidents(self, ctx: commands.Context) -> None:
        rows = await self._ops().list_incidents()
        if not rows:
            await ctx.send("✅ No operational incidents recorded.", ephemeral=True)
            return
        lines = [f"• `{r['id']}` `[{r['severity']}]` **{r['component']}** — {r['classification']} (`{r['status']}`)" for r in rows[:10]]
        await ctx.send("**Ops Incidents:**\n" + "\n".join(lines), ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    if bot.get_cog("Ops") is None:
        await bot.add_cog(OpsCog(bot))
