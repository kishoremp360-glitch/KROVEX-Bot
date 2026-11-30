"""Unit tests for KROVEX Starboard Subsystem (Carl-bot Parity)."""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from pathlib import Path
import tempfile
from unittest.mock import AsyncMock, MagicMock
import pytest
import discord

from bot.cogs.starboard.cog import Starboard
from bot.database.models import StarboardEntry, StarboardSettings
from bot.database.repositories import StarboardRepository
from bot.database.sqlite_manager import SQLiteDatabaseManager


async def create_test_db() -> SQLiteDatabaseManager:
    tmp_dir = tempfile.mkdtemp()
    db_path = Path(tmp_dir) / "test_starboard.sqlite"
    db = SQLiteDatabaseManager(db_path=db_path)
    await db.connect()
    return db


@pytest.mark.asyncio
async def test_starboard_repository():
    db = await create_test_db()
    try:
        repo = StarboardRepository(db)
        guild_id = 999111

        # 1. Initial settings is None
        assert await repo.get_settings(guild_id) is None

        # 2. Upsert settings
        settings = StarboardSettings(
            guild_id=guild_id,
            enabled=True,
            channel_id=555000,
            threshold=5,
            emoji="🌟",
            self_star=True,
        )
        await repo.upsert_settings(settings)

        # 3. Retrieve settings
        fetched = await repo.get_settings(guild_id)
        assert fetched is not None
        assert fetched.enabled is True
        assert fetched.channel_id == 555000
        assert fetched.threshold == 5
        assert fetched.emoji == "🌟"
        assert fetched.self_star is True

        # 4. Save and retrieve entry
        entry = StarboardEntry(
            guild_id=guild_id,
            orig_channel_id=123,
            orig_message_id=456,
            starboard_message_id=789,
            star_count=5,
        )
        await repo.save_entry(entry)

        fetched_entry = await repo.get_entry(guild_id, 456)
        assert fetched_entry is not None
        assert fetched_entry.starboard_message_id == 789
        assert fetched_entry.star_count == 5

        by_sb = await repo.get_entry_by_starboard_msg(guild_id, 789)
        assert by_sb is not None
        assert by_sb.orig_message_id == 456

        # 5. Delete entry
        await repo.delete_entry(guild_id, 456)
        assert await repo.get_entry(guild_id, 456) is None
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_starboard_on_reaction_add_threshold():
    db = await create_test_db()
    try:
        repo = StarboardRepository(db)
        guild_id = 123456
        sb_channel_id = 888999
        orig_channel_id = 111222
        orig_msg_id = 333444

        await repo.upsert_settings(StarboardSettings(
            guild_id=guild_id,
            enabled=True,
            channel_id=sb_channel_id,
            threshold=3,
            emoji="⭐",
            self_star=False,
        ))

        bot = MagicMock()
        bot.starboard_repo = repo

        cog = Starboard(bot)

        # Mock original channel & message
        orig_channel = MagicMock(spec=discord.TextChannel)
        orig_channel.id = orig_channel_id
        orig_channel.mention = f"<#{orig_channel_id}>"

        author = MagicMock(spec=discord.User)
        author.id = 999000
        author.display_name = "StarUser"
        author.display_avatar = MagicMock(url="https://example.com/avatar.png")

        orig_msg = MagicMock(spec=discord.Message)
        orig_msg.id = orig_msg_id
        orig_msg.channel = orig_channel
        orig_msg.author = author
        orig_msg.content = "This is a stellar message!"
        orig_msg.attachments = []
        orig_msg.jump_url = f"https://discord.com/channels/{guild_id}/{orig_channel_id}/{orig_msg_id}"
        orig_msg.created_at = datetime.now(timezone.utc)

        # Reaction count = 3
        reaction = MagicMock(spec=discord.Reaction)
        reaction.emoji = "⭐"
        reaction.count = 3
        orig_msg.reactions = [reaction]

        orig_channel.fetch_message = AsyncMock(return_value=orig_msg)

        # Mock starboard channel
        sb_channel = MagicMock(spec=discord.TextChannel)
        sb_channel.id = sb_channel_id
        sent_sb_msg = MagicMock(spec=discord.Message)
        sent_sb_msg.id = 777666
        sb_channel.send = AsyncMock(return_value=sent_sb_msg)

        bot.get_channel.side_effect = lambda cid: orig_channel if cid == orig_channel_id else (sb_channel if cid == sb_channel_id else None)

        # Trigger reaction add (reactor is someone else, not author)
        payload = MagicMock(spec=discord.RawReactionActionEvent)
        payload.guild_id = guild_id
        payload.channel_id = orig_channel_id
        payload.message_id = orig_msg_id
        payload.user_id = 555444  # Other user
        payload.emoji = MagicMock()
        payload.emoji.__str__.return_value = "⭐"
        payload.emoji.name = "⭐"

        await cog.on_raw_reaction_add(payload)

        # Verify message sent to starboard channel and saved in DB
        sb_channel.send.assert_awaited_once()
        entry = await repo.get_entry(guild_id, orig_msg_id)
        assert entry is not None
        assert entry.starboard_message_id == 777666
        assert entry.star_count == 3
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_starboard_on_reaction_remove_deletes_when_below_threshold():
    db = await create_test_db()
    try:
        repo = StarboardRepository(db)
        guild_id = 123456
        sb_channel_id = 888999
        orig_channel_id = 111222
        orig_msg_id = 333444
        sb_msg_id = 777666

        await repo.upsert_settings(StarboardSettings(
            guild_id=guild_id,
            enabled=True,
            channel_id=sb_channel_id,
            threshold=3,
            emoji="⭐",
        ))

        # Pre-seed entry in DB
        await repo.save_entry(StarboardEntry(
            guild_id=guild_id,
            orig_channel_id=orig_channel_id,
            orig_message_id=orig_msg_id,
            starboard_message_id=sb_msg_id,
            star_count=3,
        ))

        bot = MagicMock()
        bot.starboard_repo = repo
        cog = Starboard(bot)

        # Message now only has 2 reactions (below threshold 3)
        orig_channel = MagicMock(spec=discord.TextChannel)
        orig_msg = MagicMock(spec=discord.Message)
        reaction = MagicMock(spec=discord.Reaction)
        reaction.emoji = "⭐"
        reaction.count = 2
        orig_msg.reactions = [reaction]
        orig_channel.fetch_message = AsyncMock(return_value=orig_msg)

        sb_channel = MagicMock(spec=discord.TextChannel)
        sb_msg = MagicMock(spec=discord.Message)
        sb_msg.delete = AsyncMock()
        sb_channel.fetch_message = AsyncMock(return_value=sb_msg)

        bot.get_channel.side_effect = lambda cid: orig_channel if cid == orig_channel_id else (sb_channel if cid == sb_channel_id else None)

        payload = MagicMock(spec=discord.RawReactionActionEvent)
        payload.guild_id = guild_id
        payload.channel_id = orig_channel_id
        payload.message_id = orig_msg_id
        payload.user_id = 555444
        payload.emoji = MagicMock()
        payload.emoji.__str__.return_value = "⭐"
        payload.emoji.name = "⭐"

        await cog.on_raw_reaction_remove(payload)

        # Starboard message should be deleted and entry pruned
        sb_msg.delete.assert_awaited_once()
        assert await repo.get_entry(guild_id, orig_msg_id) is None
    finally:
        await db.close()
