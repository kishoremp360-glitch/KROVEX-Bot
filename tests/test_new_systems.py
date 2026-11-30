"""Unit tests for Social, Voice XP, AutoMod Invites/Zalgo, and Booster Roles."""
from __future__ import annotations

import tempfile
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock
import pytest
import discord

from bot.database.sqlite_manager import SQLiteDatabaseManager
from bot.database.repositories.sqlite_repos import (
    SocialRepository,
    BoosterRepository,
    LevelRepository,
)
from bot.cogs.booster.cog import parse_hex_color, BoosterCog
from bot.services.automod_service import AutoModService, ZALGO_PATTERN, INVITE_PATTERN


async def create_test_db() -> SQLiteDatabaseManager:
    tmp = tempfile.mkdtemp()
    db_path = Path(tmp) / "test_new_subsystems.sqlite"
    db = SQLiteDatabaseManager(db_path=db_path)
    await db.connect()
    return db


@pytest.mark.asyncio
async def test_social_reputation_and_cooldown():
    db = await create_test_db()
    try:
        repo = SocialRepository(db)
        guild_id = 12345
        giver = 1001
        receiver = 2002

        # Cannot rep yourself
        ok, msg, rep = await repo.add_reputation(guild_id, giver, giver)
        assert ok is False
        assert "yourself" in msg

        # Successful rep
        ok, msg, rep = await repo.add_reputation(guild_id, giver, receiver)
        assert ok is True
        assert rep == 1

        # Cooldown immediately after
        ok, msg, rep = await repo.add_reputation(guild_id, giver, receiver)
        assert ok is False
        assert "cooldown" in msg.lower()

        # Get rep
        fetched = await repo.get_reputation(receiver)
        assert fetched == 1
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_social_marriage_and_divorce():
    db = await create_test_db()
    try:
        repo = SocialRepository(db)
        guild_id = 999
        user1 = 111
        user2 = 222

        # Initial state
        assert await repo.get_marriage(guild_id, user1) is None

        # Marry
        await repo.marry(guild_id, user1, user2)
        m = await repo.get_marriage(guild_id, user1)
        assert m is not None
        assert m.partner_id == user2

        # Divorce
        divorced = await repo.divorce(guild_id, user1)
        assert divorced is True
        assert await repo.get_marriage(guild_id, user1) is None
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_voice_xp_progression():
    db = await create_test_db()
    try:
        repo = LevelRepository(db)
        guild_id = 777
        user_id = 888

        # Add voice XP
        total_xp, lvl, leveled = await repo.add_voice_xp(guild_id, user_id, xp_amount=160, minutes=15)
        assert total_xp == 160
        assert lvl == 1
        assert leveled is True

        # Voice leaderboard
        top = await repo.get_voice_leaderboard(guild_id, limit=5)
        assert len(top) == 1
        assert top[0]["user_id"] == user_id
        assert top[0]["voice_minutes"] == 15
        assert top[0]["voice_xp"] == 160
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_booster_repository_and_color_parsing():
    db = await create_test_db()
    try:
        repo = BoosterRepository(db)
        guild_id = 555
        user_id = 444
        role_id = 333

        # Parse hex color
        col = parse_hex_color("#FF007F")
        assert col is not None
        assert col.value == 0xFF007F

        col_invalid = parse_hex_color("not_a_color")
        assert col_invalid is None

        # Save and get booster role
        await repo.save_booster_role(guild_id, user_id, role_id)
        rec = await repo.get_booster_role(guild_id, user_id)
        assert rec is not None
        assert rec.role_id == role_id

        # Delete booster role
        deleted = await repo.delete_booster_role(guild_id, user_id)
        assert deleted is True
        assert await repo.get_booster_role(guild_id, user_id) is None
    finally:
        await db.close()


def test_automod_invite_and_zalgo_patterns():
    # Invite pattern
    assert INVITE_PATTERN.search("join our server discord.gg/krovex now!")
    assert INVITE_PATTERN.search("https://discord.com/invite/partner123")

    # Zalgo pattern
    zalgo_sample = "H̵̛̠ë̴̞́l̷̛͓ļ̵̊o̶̠͑"
    matches = ZALGO_PATTERN.findall(zalgo_sample)
    assert len(matches) >= 6

    clean_sample = "Hello World! This is normal text."
    assert len(ZALGO_PATTERN.findall(clean_sample)) == 0
