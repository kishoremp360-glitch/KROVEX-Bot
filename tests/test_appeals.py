"""Unit tests for KROVEX Moderation Appeals Subsystem (Dyno Parity)."""
from __future__ import annotations

import asyncio
from pathlib import Path
import tempfile
from unittest.mock import AsyncMock, MagicMock
import pytest
import discord

from bot.cogs.moderation.appeals import (
    AppealRecord,
    AppealReviewView,
    AppealSettings,
    AppealStartView,
    AppealSubmitModal,
    ModerationAppeals,
)
from bot.database.repositories import AppealRepository
from bot.database.sqlite_manager import SQLiteDatabaseManager


async def create_test_db() -> SQLiteDatabaseManager:
    tmp_dir = tempfile.mkdtemp()
    db_path = Path(tmp_dir) / "test_appeals.sqlite"
    db = SQLiteDatabaseManager(db_path=db_path)
    await db.connect()
    return db


@pytest.mark.asyncio
async def test_appeal_repository():
    db = await create_test_db()
    try:
        repo = AppealRepository(db)
        guild_id = 998877

        # 1. Initial settings is None
        assert await repo.get_settings(guild_id) is None

        # 2. Upsert settings
        settings = AppealSettings(
            guild_id=guild_id,
            enabled=True,
            review_channel_id=123456,
            allow_banned=True,
            appeal_cooldown_days=7,
        )
        await repo.upsert_settings(settings)

        fetched = await repo.get_settings(guild_id)
        assert fetched is not None
        assert fetched.enabled is True
        assert fetched.review_channel_id == 123456
        assert fetched.appeal_cooldown_days == 7

        # 3. Create appeal
        appeal = AppealRecord(
            guild_id=guild_id,
            user_id=112233,
            appeal_reason="I have reformed and learned the server rules.",
            action_type="BAN",
            status="pending",
        )
        appeal_id = await repo.create_appeal(appeal)
        assert appeal_id > 0

        # 4. Fetch appeal
        fetched_appeal = await repo.get_appeal(appeal_id)
        assert fetched_appeal is not None
        assert fetched_appeal.user_id == 112233
        assert fetched_appeal.status == "pending"

        # 5. Fetch latest for user
        latest = await repo.get_latest_appeal_for_user(guild_id, 112233)
        assert latest is not None
        assert latest.appeal_id == appeal_id

        # 6. Update status
        await repo.update_status(appeal_id, status="approved", staff_id=555666, staff_comment="Good explanation")
        resolved = await repo.get_appeal(appeal_id)
        assert resolved.status == "approved"
        assert resolved.staff_id == 555666
        assert resolved.staff_comment == "Good explanation"

        # 7. List appeals
        appeals_list = await repo.list_appeals(guild_id, status="approved")
        assert len(appeals_list) == 1
        assert appeals_list[0].appeal_id == appeal_id
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_appeal_submission_modal_flow():
    db = await create_test_db()
    try:
        repo = AppealRepository(db)
        guild_id = 445566
        review_chan_id = 778899
        user_id = 111222

        await repo.upsert_settings(AppealSettings(
            guild_id=guild_id,
            enabled=True,
            review_channel_id=review_chan_id,
        ))

        bot = MagicMock()
        bot.appeal_repo = repo

        review_chan = MagicMock(spec=discord.TextChannel)
        review_chan.id = review_chan_id
        sent_review_msg = MagicMock(spec=discord.Message)
        sent_review_msg.id = 999888
        review_chan.send = AsyncMock(return_value=sent_review_msg)
        bot.get_channel.return_value = review_chan

        modal = AppealSubmitModal(bot=bot, guild_id=guild_id)
        modal.reason_input._value = "I am deeply sorry for violating rule 3. It will not happen again."

        user = MagicMock(spec=discord.User)
        user.id = user_id
        user.mention = f"<@{user_id}>"

        interaction = MagicMock(spec=discord.Interaction)
        interaction.user = user
        interaction.response = MagicMock()
        interaction.response.send_message = AsyncMock()

        await modal.on_submit(interaction)

        # Assert card delivered to staff channel
        review_chan.send.assert_awaited_once()
        interaction.response.send_message.assert_awaited_once()
        assert "Appeal Submitted" in interaction.response.send_message.call_args[0][0]

        # Assert record in DB
        latest = await repo.get_latest_appeal_for_user(guild_id, user_id)
        assert latest is not None
        assert latest.status == "pending"
        assert latest.review_message_id == 999888
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_appeal_staff_approval_decision():
    db = await create_test_db()
    try:
        repo = AppealRepository(db)
        guild_id = 445566
        user_id = 111222
        staff_id = 888777

        await repo.upsert_settings(AppealSettings(
            guild_id=guild_id,
            enabled=True,
            review_channel_id=778899,
        ))

        appeal_id = await repo.create_appeal(AppealRecord(
            guild_id=guild_id,
            user_id=user_id,
            appeal_reason="Valid appeal",
            status="pending",
        ))

        bot = MagicMock()
        bot.appeal_repo = repo
        target_user = MagicMock(spec=discord.User)
        target_user.id = user_id
        target_user.send = AsyncMock()
        bot.fetch_user = AsyncMock(return_value=target_user)

        cog = ModerationAppeals(bot)

        # Mock staff interaction
        guild = MagicMock(spec=discord.Guild)
        guild.id = guild_id
        guild.name = "Test Guild"
        guild.owner_id = 999999
        guild.unban = AsyncMock()

        staff_member = MagicMock(spec=discord.Member)
        staff_member.id = staff_id
        staff_member.display_name = "StaffMod"
        staff_member.mention = f"<@{staff_id}>"
        staff_member.guild_permissions = MagicMock()
        staff_member.guild_permissions.ban_members = True

        review_msg = MagicMock(spec=discord.Message)
        review_msg.embeds = [discord.Embed(title="Appeal Review", description="Test")]
        review_msg.components = []

        interaction = MagicMock(spec=discord.Interaction)
        interaction.guild = guild
        interaction.user = staff_member
        interaction.message = review_msg
        interaction.response = MagicMock()
        interaction.response.edit_message = AsyncMock()
        interaction.response.send_message = AsyncMock()

        # Approve appeal
        await cog._handle_staff_decision(interaction, action="approve", appeal_id=appeal_id)

        # Assert unban executed
        guild.unban.assert_awaited_once_with(target_user, reason=f"KROVEX Appeal #{appeal_id} approved by {staff_member}")
        # Assert user notified
        target_user.send.assert_awaited_once()
        # Assert DB updated
        appeal_record = await repo.get_appeal(appeal_id)
        assert appeal_record.status == "approved"
        assert appeal_record.staff_id == staff_id
        # Assert message edited
        interaction.response.edit_message.assert_awaited_once()
    finally:
        await db.close()
