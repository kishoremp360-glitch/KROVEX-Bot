"""Comprehensive Automated Tests for KROVEX Redesigned Real-Time Mention Notification System."""

from __future__ import annotations

import collections
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch
import pytest
import discord

from bot.config import BotConfig
from bot.core.bot import DeathBot
from bot.services.mention_service import MentionService, _sanitize, BRAND_COLOR
from bot.database.sqlite_manager import SQLiteDatabaseManager
from bot.database.repositories.sqlite_repos import MentionSettingsRepository


@pytest.fixture
def mock_bot():
    bot = MagicMock(spec=DeathBot)
    bot.user = MagicMock(spec=discord.ClientUser)
    bot.user.id = 999999999
    bot.user.name = "KROVEX"
    bot.user.display_avatar.url = "https://example.com/bot_avatar.png"
    bot.mention_repo = AsyncMock(spec=MentionSettingsRepository)
    bot.mention_repo.is_enabled = AsyncMock(return_value=True)
    bot.mention_repo.set_enabled = AsyncMock()
    bot.mention_repo.toggle = AsyncMock(return_value=False)
    bot.mention_repo.record_event = AsyncMock(return_value=True)
    bot.mention_repo.get_guild_settings = AsyncMock(return_value={
        "guild_id": 5001,
        "enabled": True,
        "destination_channel_id": None,
        "dm_alerts_enabled": True,
        "ignore_bot_messages": True,
        "ignore_self_mentions": True,
        "notify_direct_mentions": True,
        "notify_role_mentions": True,
        "notify_everyone_mentions": False,
        "ignored_channel_ids": [],
        "ignored_role_ids": [],
    })
    bot.mention_repo.update_guild_settings = AsyncMock()
    return bot


def _make_mock_message(
    content: str = "Hey @user check this out!",
    author_id: int = 1001,
    author_bot: bool = False,
    guild_id: int = 5001,
    channel_id: int = 6001,
    mentions: list = None,
    role_mentions: list = None,
    message_id: int = 7001,
    mention_everyone: bool = False,
    attachments: list = None,
    embeds: list = None,
):
    msg = MagicMock(spec=discord.Message)
    msg.id = message_id
    msg.content = content
    msg.created_at = datetime.now(timezone.utc)
    msg.jump_url = f"https://discord.com/channels/{guild_id}/{channel_id}/{message_id}"
    msg.mention_everyone = mention_everyone
    msg.attachments = attachments or []
    msg.embeds = embeds or []

    # Guild
    msg.guild = MagicMock(spec=discord.Guild)
    msg.guild.id = guild_id
    msg.guild.name = "Test Guild Nexus"
    msg.guild.icon = MagicMock()
    msg.guild.icon.url = "https://example.com/guild_icon.png"

    # Channel
    channel = MagicMock(spec=discord.TextChannel)
    channel.id = channel_id
    channel.name = "general-chat"
    channel.mention = f"<#{channel_id}>"
    msg.channel = channel

    # Author
    author = MagicMock(spec=discord.Member)
    author.id = author_id
    author.name = "AuthorUser"
    author.display_name = "AuthorDisplay"
    author.mention = f"<@{author_id}>"
    author.bot = author_bot
    author.display_avatar.url = "https://example.com/author_avatar.png"
    author.roles = []
    msg.author = author

    # Mentions
    msg.mentions = mentions or []
    msg.role_mentions = role_mentions or []
    return msg


def _make_mock_member(user_id: int = 2001, name: str = "TargetUser", is_bot: bool = False, can_read: bool = True):
    member = MagicMock(spec=discord.Member)
    member.id = user_id
    member.name = name
    member.display_name = name
    member.mention = f"<@{user_id}>"
    member.bot = is_bot
    member.display_avatar.url = f"https://example.com/{name}_avatar.png"
    member.send = AsyncMock()

    # Permissions
    perms = MagicMock()
    perms.read_messages = can_read
    perms.view_channel = can_read
    return member, perms


# ==============================================================================
# 1. EMBED STRUCTURE & REDESIGN TESTS
# ==============================================================================

def test_sanitize_tokens():
    """Verify sensitive tokens are redacted from preview snippets."""
    sample = "Check token sample_mock_token_string_24.mock06.sample_mock_secret_string_27chars"
    sanitized = _sanitize(sample)
    assert "[REDACTED_TOKEN]" in sanitized
    assert "sample_mock_token_string_24" not in sanitized


def test_mention_embed_new_compact_krovex_format(mock_bot):
    """Verify notification embed matches new compact, premium KROVEX Mention Alert specification."""
    service = MentionService(mock_bot)
    target, _ = _make_mock_member(user_id=2001, name="Alice")
    msg = _make_mock_message(content="Hey @Alice look at this clean alert!", mentions=[target])

    embed = service._build_mention_embed(msg, target)

    # 1. Compact Title & Neon purple color
    assert embed.title == "⚡ NEW MENTION"
    assert embed.color.value == BRAND_COLOR

    # 2. Author identity & thumbnail is author avatar (NOT message attachment)
    assert embed.author.name == "AuthorDisplay (@AuthorUser)"
    assert embed.author.icon_url == "https://example.com/author_avatar.png"
    assert embed.thumbnail.url == "https://example.com/author_avatar.png"

    # 3. Clean minimal fields
    field_dict = {f.name: f.value for f in embed.fields}
    assert "Mentioned" in field_dict
    assert "<@2001>" in field_dict["Mentioned"]
    assert "Alice" in field_dict["Mentioned"]

    assert "Server" in field_dict
    assert "**Test Guild Nexus**" in field_dict["Server"]

    assert "Channel" in field_dict
    assert "<#6001>" in field_dict["Channel"]

    assert "Original Message" in field_dict
    assert "> Hey @Alice look at this clean alert!" in field_dict["Original Message"]

    assert "Direct Link" in field_dict
    assert f"[Jump to Message]({msg.jump_url})" in field_dict["Direct Link"]

    # 4. Footer
    assert embed.footer.text == "KROVEX • MENTION ALERT"

    # 5. Absolutely no membership crosses/ticks or voice clutter
    all_text = " ".join([embed.title, embed.description or ""] + [f.name + " " + f.value for f in embed.fields])
    assert "❌" not in all_text
    assert "✅" not in all_text
    assert "Membership" not in all_text
    assert "Voice Channel" not in all_text


def test_missing_avatar_fallback(mock_bot):
    """Verify that author without display_avatar falls back cleanly to default avatar without crashing."""
    service = MentionService(mock_bot)
    target, _ = _make_mock_member(user_id=2001, name="Alice")
    msg = _make_mock_message(mentions=[target])
    msg.author.display_avatar = None
    msg.author.default_avatar = MagicMock()
    msg.author.default_avatar.url = "https://cdn.discordapp.com/embed/avatars/default.png"

    embed = service._build_mention_embed(msg, target)
    assert embed.thumbnail.url == "https://cdn.discordapp.com/embed/avatars/default.png"


def test_attachment_only_message_preview(mock_bot):
    """Verify that messages without text content display attachment indicator cleanly."""
    service = MentionService(mock_bot)
    target, _ = _make_mock_member(user_id=2001, name="Alice")
    att = MagicMock(spec=discord.Attachment)
    att.filename = "krovex_logo.png"
    msg = _make_mock_message(content="", mentions=[target], attachments=[att])

    embed = service._build_mention_embed(msg, target)
    field_dict = {f.name: f.value for f in embed.fields}
    assert "📎 *[Attachment: `krovex_logo.png`]*" in field_dict["Original Message"]
    # Thumbnail must STILL be author avatar, NOT attachment
    assert embed.thumbnail.url == "https://example.com/author_avatar.png"


# ==============================================================================
# 2. EVENT DISPATCH & DEDUPLICATION TESTS
# ==============================================================================

@pytest.mark.asyncio
async def test_single_mention_delivery(mock_bot):
    """Verify single direct mention sends a single DM with the proper embed and view."""
    service = MentionService(mock_bot)
    target, perms = _make_mock_member(user_id=2001, name="Alice")
    msg = _make_mock_message(mentions=[target])
    msg.channel.permissions_for = MagicMock(return_value=perms)

    await service.on_message(msg)

    target.send.assert_awaited_once()
    call_kwargs = target.send.call_args.kwargs
    sent_embed = call_kwargs.get("embed")
    sent_view = call_kwargs.get("view")
    assert sent_embed is not None
    assert sent_embed.title == "⚡ NEW MENTION"
    assert sent_view is not None


@pytest.mark.asyncio
async def test_multiple_mentions_and_duplicate_suppression(mock_bot):
    """Verify multiple unique targets receive DMs, but duplicate mentions within same message are suppressed."""
    service = MentionService(mock_bot)
    target1, perms1 = _make_mock_member(user_id=2001, name="Alice")
    target2, perms2 = _make_mock_member(user_id=2002, name="Bob")

    # Pass target1 twice (duplicate mention in same message)
    msg = _make_mock_message(mentions=[target1, target2, target1])
    msg.channel.permissions_for = MagicMock(side_effect=lambda m: perms1 if m.id == 2001 else perms2)

    await service.on_message(msg)

    target1.send.assert_awaited_once()
    target2.send.assert_awaited_once()


@pytest.mark.asyncio
async def test_multiple_separate_messages(mock_bot):
    """Verify distinct messages with distinct IDs generate legitimate separate alerts."""
    service = MentionService(mock_bot)
    target, perms = _make_mock_member(user_id=2001, name="Alice")

    msg1 = _make_mock_message(message_id=9001, content="First ping", mentions=[target])
    msg2 = _make_mock_message(message_id=9002, content="Second ping", mentions=[target])
    msg1.channel.permissions_for = MagicMock(return_value=perms)
    msg2.channel.permissions_for = MagicMock(return_value=perms)

    await service.on_message(msg1)
    await service.on_message(msg2)

    assert target.send.await_count == 2


@pytest.mark.asyncio
async def test_duplicate_event_processing_suppressed(mock_bot):
    """Verify processing the exact same message twice hits both in-memory and DB deduplication."""
    service = MentionService(mock_bot)
    target, perms = _make_mock_member(user_id=2001)
    msg = _make_mock_message(message_id=8888, mentions=[target])
    msg.channel.permissions_for = MagicMock(return_value=perms)

    # First event
    await service.on_message(msg)
    assert target.send.await_count == 1

    # Second event with exact same message
    await service.on_message(msg)
    assert target.send.await_count == 1


@pytest.mark.asyncio
async def test_ignore_author_self_mention(mock_bot):
    """Verify author mentioning themselves is strictly ignored."""
    service = MentionService(mock_bot)
    author_target, _ = _make_mock_member(user_id=1001, name="AuthorUser")
    msg = _make_mock_message(author_id=1001, mentions=[author_target])

    await service.on_message(msg)

    author_target.send.assert_not_awaited()


@pytest.mark.asyncio
async def test_ignore_bot_mentions(mock_bot):
    """Verify bots mentioned in messages are strictly ignored."""
    service = MentionService(mock_bot)
    bot_target, _ = _make_mock_member(user_id=3001, name="MusicBot", is_bot=True)
    msg = _make_mock_message(mentions=[bot_target])

    await service.on_message(msg)

    bot_target.send.assert_not_awaited()


@pytest.mark.asyncio
async def test_ignore_messages_from_bots_or_dms(mock_bot):
    """Verify messages sent by bots or outside guilds do not trigger notifications."""
    service = MentionService(mock_bot)
    target, _ = _make_mock_member(user_id=2001)

    # 1. Author is bot
    msg_bot = _make_mock_message(author_bot=True, mentions=[target])
    await service.on_message(msg_bot)
    target.send.assert_not_awaited()

    # 2. No guild (DM)
    msg_dm = _make_mock_message(mentions=[target])
    msg_dm.guild = None
    await service.on_message(msg_dm)
    target.send.assert_not_awaited()


# ==============================================================================
# 3. SETTINGS & CONFIGURATION FILTER TESTS
# ==============================================================================

@pytest.mark.asyncio
async def test_role_mentions_delivery(mock_bot):
    """Verify role mentions resolve to member targets when notify_role_mentions is enabled."""
    service = MentionService(mock_bot)
    target, perms = _make_mock_member(user_id=2001, name="RoleMember")

    role = MagicMock(spec=discord.Role)
    role.id = 777
    role.members = [target]

    msg = _make_mock_message(role_mentions=[role])
    msg.channel.permissions_for = MagicMock(return_value=perms)

    await service.on_message(msg)

    target.send.assert_awaited_once()


@pytest.mark.asyncio
async def test_ignored_channels_skipped(mock_bot):
    """Verify messages in ignored channels do not generate mention alerts."""
    service = MentionService(mock_bot)
    mock_bot.mention_repo.get_guild_settings.return_value["ignored_channel_ids"] = [6001]

    target, perms = _make_mock_member(user_id=2001)
    msg = _make_mock_message(channel_id=6001, mentions=[target])
    msg.channel.permissions_for = MagicMock(return_value=perms)

    await service.on_message(msg)

    target.send.assert_not_awaited()


@pytest.mark.asyncio
async def test_ignored_roles_skipped(mock_bot):
    """Verify messages authored by members with ignored roles do not trigger alerts."""
    service = MentionService(mock_bot)
    mock_bot.mention_repo.get_guild_settings.return_value["ignored_role_ids"] = [999]

    role = MagicMock()
    role.id = 999

    target, perms = _make_mock_member(user_id=2001)
    msg = _make_mock_message(mentions=[target])
    msg.author.roles = [role]
    msg.channel.permissions_for = MagicMock(return_value=perms)

    await service.on_message(msg)

    target.send.assert_not_awaited()


@pytest.mark.asyncio
async def test_destination_channel_delivery_consolidated(mock_bot):
    """Verify server destination channel receives single consolidated post for multi-target mention."""
    service = MentionService(mock_bot)
    dest_chan = MagicMock(spec=discord.TextChannel)
    dest_chan.name = "staff-mentions"
    dest_chan.send = AsyncMock()

    mock_bot.mention_repo.get_guild_settings.return_value["destination_channel_id"] = 8001
    mock_bot.mention_repo.get_guild_settings.return_value["dm_alerts_enabled"] = False

    target1, perms1 = _make_mock_member(user_id=2001, name="Alice")
    target2, perms2 = _make_mock_member(user_id=2002, name="Bob")

    msg = _make_mock_message(mentions=[target1, target2])
    msg.guild.get_channel = MagicMock(return_value=dest_chan)

    await service.on_message(msg)

    # Destination channel should be posted to exactly once
    dest_chan.send.assert_awaited_once()
    sent_embed = dest_chan.send.call_args.kwargs.get("embed")
    assert sent_embed is not None
    # Both users listed
    field_dict = {f.name: f.value for f in sent_embed.fields}
    assert "<@2001>" in field_dict["Mentioned"]
    assert "<@2002>" in field_dict["Mentioned"]


@pytest.mark.asyncio
async def test_hidden_channel_permission_gating(mock_bot):
    """Verify users without read_messages permissions do NOT receive mention DMs for hidden channels."""
    service = MentionService(mock_bot)
    target, perms = _make_mock_member(user_id=2001, can_read=False)
    msg = _make_mock_message(mentions=[target])
    msg.channel.permissions_for = MagicMock(return_value=perms)

    await service.on_message(msg)

    target.send.assert_not_awaited()


@pytest.mark.asyncio
async def test_user_opt_out_respected(mock_bot):
    """Verify user opt-out in database stops DMs."""
    service = MentionService(mock_bot)
    mock_bot.mention_repo.is_enabled = AsyncMock(return_value=False)

    target, perms = _make_mock_member(user_id=2001)
    msg = _make_mock_message(mentions=[target])
    msg.channel.permissions_for = MagicMock(return_value=perms)

    await service.on_message(msg)

    target.send.assert_not_awaited()


@pytest.mark.asyncio
async def test_multiple_guilds_isolation(mock_bot):
    """Verify mention settings are strictly isolated between different servers."""
    service = MentionService(mock_bot)
    mock_bot.mention_repo.get_guild_settings = AsyncMock(side_effect=lambda gid: {
        "guild_id": gid,
        "enabled": gid == 5001,  # Enabled in 5001, disabled in 5002
        "destination_channel_id": None,
        "dm_alerts_enabled": True,
        "ignore_bot_messages": True,
        "ignore_self_mentions": True,
        "notify_direct_mentions": True,
        "notify_role_mentions": True,
        "notify_everyone_mentions": False,
        "ignored_channel_ids": [],
        "ignored_role_ids": [],
    })

    target, perms = _make_mock_member(user_id=2001)

    # Guild 5001: enabled
    msg_enabled = _make_mock_message(guild_id=5001, message_id=111, mentions=[target])
    msg_enabled.channel.permissions_for = MagicMock(return_value=perms)
    await service.on_message(msg_enabled)
    assert target.send.await_count == 1

    # Guild 5002: disabled
    msg_disabled = _make_mock_message(guild_id=5002, message_id=222, mentions=[target])
    msg_disabled.channel.permissions_for = MagicMock(return_value=perms)
    await service.on_message(msg_disabled)
    assert target.send.await_count == 1  # Still 1


# ==============================================================================
# 4. REPOSITORY & SLASH COMMAND AUDIT
# ==============================================================================

@pytest.mark.asyncio
async def test_mention_repository_complete_suite(tmp_path):
    """Verify MentionSettingsRepository database persistence, guild settings, and deduplication."""
    db_file = tmp_path / "test_mentions.sqlite"
    db = SQLiteDatabaseManager(db_file)
    await db.connect()

    repo = MentionSettingsRepository(db)

    # 1. User preferences
    assert await repo.is_enabled(12345) is True
    await repo.set_enabled(12345, False)
    assert await repo.is_enabled(12345) is False
    assert await repo.toggle(12345) is True

    # 2. Guild settings
    g_settings = await repo.get_guild_settings(777)
    assert g_settings["enabled"] is True
    assert g_settings["destination_channel_id"] is None

    updated = await repo.update_guild_settings(
        777,
        enabled=False,
        destination_channel_id=888,
        ignored_channel_ids=[101, 102],
    )
    assert updated["enabled"] is False
    assert updated["destination_channel_id"] == 888

    fetched = await repo.get_guild_settings(777)
    assert fetched["enabled"] is False
    assert fetched["destination_channel_id"] == 888
    assert fetched["ignored_channel_ids"] == [101, 102]

    # 3. Persistent deduplication
    assert await repo.record_event(777, 101, 555, 12345) is True
    # Duplicate attempt with same key must return False
    assert await repo.record_event(777, 101, 555, 12345) is False

    await db.close()


@pytest.mark.asyncio
async def test_slash_command_registered_under_limit():
    """Verify /mentions is registered and top-level slash commands remain <= 100."""
    bot = DeathBot(config=BotConfig.from_env(validate=False))
    await bot.load_cogs()
    cog = MentionService(bot)
    await bot.add_cog(cog)

    top_level_cmds = bot.tree.get_commands()
    cmd_names = [cmd.name for cmd in top_level_cmds]

    assert "mentions" in cmd_names
    assert bot.get_command("mentionnotifs") is not None
    assert len(top_level_cmds) <= 100, f"Slash command limit exceeded: {len(top_level_cmds)}/100"
