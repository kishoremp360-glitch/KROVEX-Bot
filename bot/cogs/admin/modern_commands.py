from __future__ import annotations

import discord
from discord.ext import commands


class ModernCommandsCog(commands.Cog, name="ModernCommands"):
    """Clean category-based hybrid command groups (/server, /owner)."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @commands.hybrid_group(name="server", description="Server information and statistics.")
    async def server_group(self, ctx: commands.Context) -> None:
        if ctx.invoked_subcommand is None:
            await ctx.send("Use `/server info` or `/server stats`.", ephemeral=True)

    @server_group.command(name="info", description="Show server overview.")
    async def server_info(self, ctx: commands.Context) -> None:
        if ctx.guild is None:
            return
        g = ctx.guild
        embed = discord.Embed(title=f"🛡️ {g.name}", color=discord.Color(0x8B5CF6))
        embed.add_field(name="Members", value=f"`{g.member_count or 0}`", inline=True)
        embed.add_field(name="Channels", value=f"`{len(g.channels)}`", inline=True)
        embed.add_field(name="Roles", value=f"`{len(g.roles)}`", inline=True)
        if g.icon:
            embed.set_thumbnail(url=str(g.icon.url))
        await ctx.send(embed=embed, ephemeral=True)

    @server_group.command(name="stats", description="Show live server channel and boost stats.")
    async def server_stats(self, ctx: commands.Context) -> None:
        if ctx.guild is None:
            return
        g = ctx.guild
        await ctx.send(
            f"📊 **{g.name}:** `{g.member_count or 0}` members · `{len(g.text_channels)}` text · `{len(g.voice_channels)}` voice · Boost Tier `{g.premium_tier}`",
            ephemeral=True,
        )

    @commands.hybrid_group(name="owner", description="Bot Owner runtime and diagnostics.")
    @commands.is_owner()
    async def owner_group(self, ctx: commands.Context) -> None:
        if ctx.invoked_subcommand is None:
            await ctx.send("Use `/owner status` or `/owner diagnostics`.", ephemeral=True)

    @owner_group.command(name="status", description="Show live bot Gateway and cog status.")
    @commands.is_owner()
    async def owner_status(self, ctx: commands.Context) -> None:
        latency_ms = round(float(getattr(self.bot, "latency", 0.0)) * 1000)
        await ctx.send(
            f"🤖 **KROVEX:** `{len(self.bot.guilds)}` guilds · `{len(self.bot.cogs)}` cogs · `{latency_ms}ms`",
            ephemeral=True,
        )

    @owner_group.command(name="diagnostics", description="Run quick bot runtime diagnostics.")
    @commands.is_owner()
    async def owner_diagnostics(self, ctx: commands.Context) -> None:
        db_ok = getattr(self.bot, "db", None) is not None
        await ctx.send(
            f"🩺 **Diagnostics:** Gateway Ready=`{self.bot.is_ready()}` · SQLite=`{db_ok}`",
            ephemeral=True,
        )


async def setup(bot: commands.Bot) -> None:
    if bot.get_cog("ModernCommands") is None:
        await bot.add_cog(ModernCommandsCog(bot))
