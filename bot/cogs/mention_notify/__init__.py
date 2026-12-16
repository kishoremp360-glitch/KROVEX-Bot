from .cog import MentionNotifyCog


async def setup(bot):
    await bot.add_cog(MentionNotifyCog(bot))
