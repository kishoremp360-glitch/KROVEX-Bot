import pytest
import discord
from bot.config import BotConfig
from bot.core.bot import DeathBot


@pytest.mark.asyncio
async def test_profile_command_no_duplicate_registration():
    bot = DeathBot(config=BotConfig.from_env(validate=False))
    # load the two extensions that previously conflicted
    await bot.load_extension("bot.cogs.social.cog")
    await bot.load_extension("bot.cogs.social.profile_v2")

    # prefix command: canonical profile should exist once
    cmd = bot.get_command("profile")
    assert cmd is not None
    assert cmd.cog_name == "Social"

    # slash: /social profile exists under the Social group; no top-level "profile"
    social = discord.utils.get(bot.tree.get_commands(), name="social")
    assert social is not None
    names = [c.name for c in social.commands]
    assert names.count("profile") == 1
    assert discord.utils.get(bot.tree.get_commands(), name="profile") is None

    # reload should not create duplicates
    await bot.reload_extension("bot.cogs.social.profile_v2")
    await bot.reload_extension("bot.cogs.social.cog")
    cmd2 = bot.get_command("profile")
    assert cmd2 is not None
    assert cmd2.cog_name == "Social"
    social2 = discord.utils.get(bot.tree.get_commands(), name="social")
    assert [c.name for c in social2.commands].count("profile") == 1
