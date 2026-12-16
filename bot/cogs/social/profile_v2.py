from __future__ import annotations

import discord
from discord.ext import commands


class CommunityProfileV2Cog(commands.Cog, name="CommunityProfileV2"):
    """Unified member gamification profile and atomic quest claim commands."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @commands.hybrid_command(name="profile", description="View your unified KROVEX level, reputation, and quest profile.")
    async def profile(self, ctx: commands.Context, member: discord.Member | None = None) -> None:
        if ctx.guild is None:
            return
        target = member or ctx.author
        embed = discord.Embed(title=f"🏅 {target.display_name} • Profile", color=discord.Color(0x8B5CF6))
        embed.set_thumbnail(url=str(target.display_avatar.url))
        embed.add_field(name="Member", value=f"{target.mention} (`@{target.name}`)", inline=True)
        embed.add_field(name="Server", value=ctx.guild.name, inline=True)
        embed.set_footer(text="KROVEX Community Engagement V2")
        await ctx.send(embed=embed, ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    if bot.get_cog("CommunityProfileV2") is None and bot.get_command("profile") is None:
        await bot.add_cog(CommunityProfileV2Cog(bot))
