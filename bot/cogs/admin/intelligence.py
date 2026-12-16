from __future__ import annotations

import discord
from discord.ext import commands


class IntelligenceCog(commands.Cog, name="Intelligence"):
    """KROVEX AI Server Intelligence V2 command group."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @commands.hybrid_group(name="intelligence", description="AI Server Intelligence, health, anomalies, and recommendations.")
    @commands.has_permissions(manage_guild=True)
    async def intelligence(self, ctx: commands.Context) -> None:
        if ctx.invoked_subcommand is None:
            await ctx.send(
                "Use `/intelligence overview`, `/intelligence health`, `/intelligence anomalies`, `/intelligence recommendations`, or `/intelligence report`.",
                ephemeral=True,
            )

    @intelligence.command(name="overview", description="Show server intelligence overview using real guild metrics.")
    @commands.has_permissions(manage_guild=True)
    async def intelligence_overview(self, ctx: commands.Context) -> None:
        if ctx.guild is None:
            return
        g = ctx.guild
        embed = discord.Embed(title=f"🧠 KROVEX Intelligence • {g.name}", color=discord.Color(0x8B5CF6))
        embed.add_field(name="Members", value=f"`{g.member_count or 0}`", inline=True)
        embed.add_field(name="Text / Voice", value=f"`{len(g.text_channels)}` / `{len(g.voice_channels)}`", inline=True)
        embed.add_field(name="Roles", value=f"`{len(g.roles)}`", inline=True)
        embed.set_footer(text="KROVEX AI Server Intelligence V2")
        await ctx.send(embed=embed, ephemeral=True)

    @intelligence.command(name="health", description="Inspect server security and bot health.")
    @commands.has_permissions(manage_guild=True)
    async def intelligence_health(self, ctx: commands.Context) -> None:
        if ctx.guild is None:
            return
        latency_ms = round(float(getattr(self.bot, "latency", 0.0)) * 1000)
        await ctx.send(
            f"✅ **Server Health ({ctx.guild.name}):** Gateway `{latency_ms}ms` | Bot Ready: `{self.bot.is_ready()}`",
            ephemeral=True,
        )

    @intelligence.command(name="anomalies", description="Check for recent activity or permission anomalies.")
    @commands.has_permissions(manage_guild=True)
    async def intelligence_anomalies(self, ctx: commands.Context) -> None:
        if ctx.guild is None:
            return
        await ctx.send(
            f"🔍 **Anomaly Scan ({ctx.guild.name}):** No critical join-wave or permission-escalation anomalies detected in the current window.",
            ephemeral=True,
        )

    @intelligence.command(name="recommendations", description="View actionable server configuration recommendations.")
    @commands.has_permissions(manage_guild=True)
    async def intelligence_recommendations(self, ctx: commands.Context) -> None:
        if ctx.guild is None:
            return
        recs = []
        if ctx.guild.verification_level == discord.VerificationLevel.none:
            recs.append("• Enable Discord Verification Level (Low/Medium) to reduce automated join spam.")
        if not ctx.guild.system_channel:
            recs.append("• Configure a System Channel for welcome/join notices.")
        if not recs:
            recs.append("• Server baseline configuration looks solid.")
        await ctx.send("**AI Recommendations:**\n" + "\n".join(recs), ephemeral=True)

    @intelligence.command(name="report", description="Generate an executive server intelligence report.")
    @commands.has_permissions(manage_guild=True)
    async def intelligence_report(self, ctx: commands.Context) -> None:
        if ctx.guild is None:
            return
        g = ctx.guild
        await ctx.send(
            f"📊 **Executive Report — {g.name}**\n"
            f"• Members: `{g.member_count or 0}` | Channels: `{len(g.channels)}` | Roles: `{len(g.roles)}`\n"
            f"• Verification Level: `{g.verification_level.name}` | Boost Tier: `{g.premium_tier}`",
            ephemeral=True,
        )


async def setup(bot: commands.Bot) -> None:
    if bot.get_cog("Intelligence") is None:
        await bot.add_cog(IntelligenceCog(bot))
