from __future__ import annotations

import discord
from discord.ext import commands


class CommunityProfileV2Cog(commands.Cog, name="CommunityProfileV2"):
    """Unified member gamification profile and atomic quest claim commands."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    # NOTE: profile command intentionally not registered here.
    # Canonical profile command lives in bot.cogs.social.cog (Social cog).
    # Keeping this cog loadable avoids extension errors while preventing duplicate registration.


async def setup(bot: commands.Bot) -> None:
    if bot.get_cog("CommunityProfileV2") is None:
        await bot.add_cog(CommunityProfileV2Cog(bot))