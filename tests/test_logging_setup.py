"""Tests for safe, idempotent logging channel provisioning."""

from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from bot.services.logging_manifest import LOG_CHANNEL_COUNT, LOG_CHANNEL_MANIFEST
from bot.services.logging_setup import provision_logging_channels


def _make_guild():
    guild = MagicMock(spec=discord.Guild)
    bot_member = MagicMock(spec=discord.Member)
    bot_member.id = 9001
    bot_member.guild_permissions.manage_channels = True
    bot_member.guild_permissions.view_channel = True
    bot_member.guild_permissions.send_messages = True
    bot_member.guild_permissions.embed_links = True
    guild.me = bot_member
    guild.default_role = MagicMock(spec=discord.Role)
    guild.categories = []
    guild.text_channels = []
    guild.create_category = AsyncMock()

    next_ids = {"category": 100, "channel": 1000}

    async def create_category(name, overwrites=None, reason=None):
        next_ids["category"] += 1
        category = MagicMock(spec=discord.CategoryChannel)
        category.id = next_ids["category"]
        category.name = name
        category.text_channels = []
        category.set_permissions = AsyncMock()

        async def create_text_channel(channel_name, topic=None, overwrites=None, reason=None):
            next_ids["channel"] += 1
            channel = MagicMock(spec=discord.TextChannel)
            channel.id = next_ids["channel"]
            channel.name = channel_name
            channel.category_id = category.id
            channel.category = category
            channel.set_permissions = AsyncMock()
            category.text_channels.append(channel)
            guild.text_channels.append(channel)
            return channel

        category.create_text_channel = AsyncMock(side_effect=create_text_channel)
        guild.categories.append(category)
        return category

    guild.create_category.side_effect = create_category
    return guild


@pytest.mark.asyncio
async def test_provisioning_creates_all_manifest_destinations_and_persists_ids():
    guild = _make_guild()
    logging_repo = MagicMock()
    logging_repo.set_channel_destinations = AsyncMock()

    channels = await provision_logging_channels(guild, logging_repo=logging_repo)

    assert len(LOG_CHANNEL_MANIFEST) == 12
    assert len(channels) == LOG_CHANNEL_COUNT == 77
    assert len(guild.categories) == 12
    assert guild.create_category.await_count == 12
    assert logging_repo.set_channel_destinations.await_count == 1

    records = logging_repo.set_channel_destinations.await_args.args[1]
    assert set(records) == set(channels)
    assert all(records[name][0] == channel.id for name, channel in channels.items())
    assert all(records[name][1] == channel.category_id for name, channel in channels.items())


@pytest.mark.asyncio
async def test_provisioning_is_idempotent_and_reuses_existing_channels():
    guild = _make_guild()

    first = await provision_logging_channels(guild)
    second = await provision_logging_channels(guild)

    assert set(first) == set(second)
    assert len(guild.categories) == 12
    assert len(guild.text_channels) == 77
    assert guild.create_category.await_count == 12


@pytest.mark.asyncio
async def test_new_categories_hide_logs_from_everyone_and_allow_bot_delivery():
    guild = _make_guild()
    await provision_logging_channels(guild)

    first_overwrites = guild.create_category.await_args_list[0].kwargs["overwrites"]
    everyone = first_overwrites[guild.default_role]
    bot = first_overwrites[guild.me]

    assert everyone.view_channel is False
    assert everyone.send_messages is False
    assert bot.view_channel is True
    assert bot.send_messages is True
    assert bot.embed_links is True
    assert bot.read_message_history is True


@pytest.mark.asyncio
async def test_missing_manage_channels_permission_fails_closed():
    guild = _make_guild()
    guild.me.guild_permissions.manage_channels = False

    with pytest.raises(Exception, match="Manage Channels"):
        await provision_logging_channels(guild)

    guild.create_category.assert_not_awaited()


@pytest.mark.asyncio
async def test_new_category_visibility_is_limited_by_staff_role():
    guild = _make_guild()
    owner = MagicMock(spec=discord.Role)
    owner.name = "Owner"
    admin = MagicMock(spec=discord.Role)
    admin.name = "Admin"
    moderator = MagicMock(spec=discord.Role)
    moderator.name = "Moderator"
    helper = MagicMock(spec=discord.Role)
    helper.name = "Helper"
    guild.roles = [owner, admin, moderator, helper]

    await provision_logging_channels(guild)

    categories = {call.args[0]: call.kwargs["overwrites"] for call in guild.create_category.await_args_list}
    message_acl = categories["MESSAGE LOGS"]
    security_acl = categories["SECURITY LOGS"]
    automation_acl = categories["AUTOMATION LOGS"]

    assert message_acl[moderator].view_channel is True
    assert security_acl[moderator].view_channel is not True
    assert security_acl[owner].view_channel is True
    assert automation_acl[helper].view_channel is True
