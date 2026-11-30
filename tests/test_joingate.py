"""Unit tests for KROVEX Joingate Verification Subsystem (Wick Parity)."""
from __future__ import annotations

import asyncio
from pathlib import Path
import tempfile
from unittest.mock import AsyncMock, MagicMock
import pytest
import discord

from bot.cogs.security._joingate_views import JoingateCaptchaModal, JoingateVerifyView
from bot.database.models import JoingateSettings
from bot.database.repositories import JoingateRepository
from bot.database.sqlite_manager import SQLiteDatabaseManager
from bot.services.security_service import SecurityService


async def create_test_db() -> SQLiteDatabaseManager:
    tmp_dir = tempfile.mkdtemp()
    db_path = Path(tmp_dir) / "test_joingate.sqlite"
    db = SQLiteDatabaseManager(db_path=db_path)
    await db.connect()
    return db


@pytest.mark.asyncio
async def test_joingate_repository():
    db = await create_test_db()
    try:
        repo = JoingateRepository(db)
        guild_id = 987654321

        # 1. Initial get is None
        res = await repo.get(guild_id)
        assert res is None

        # 2. Upsert settings
        settings = JoingateSettings(
            guild_id=guild_id,
            enabled=True,
            channel_id=111222,
            verified_role_id=333444,
            unverified_role_id=555666,
            verification_type="captcha",
            custom_title="Custom Gate",
        )
        await repo.upsert(settings)

        # 3. Retrieve and assert
        fetched = await repo.get(guild_id)
        assert fetched is not None
        assert fetched.enabled is True
        assert fetched.channel_id == 111222
        assert fetched.verified_role_id == 333444
        assert fetched.unverified_role_id == 555666
        assert fetched.verification_type == "captcha"
        assert fetched.custom_title == "Custom Gate"

        # 4. Toggle disabled
        await repo.set_enabled(guild_id, False)
        fetched2 = await repo.get(guild_id)
        assert fetched2.enabled is False

        # 5. Set message ID
        await repo.set_message_id(guild_id, 999888)
        fetched3 = await repo.get(guild_id)
        assert fetched3.message_id == 999888
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_joingate_verify_button_flow():
    db = await create_test_db()
    try:
        repo = JoingateRepository(db)
        guild_id = 12345
        verified_role_id = 101
        unverified_role_id = 202

        await repo.upsert(JoingateSettings(
            guild_id=guild_id,
            enabled=True,
            channel_id=999,
            verified_role_id=verified_role_id,
            unverified_role_id=unverified_role_id,
            verification_type="button",
        ))

        bot = MagicMock()
        bot.joingate_repo = repo

        view = JoingateVerifyView(bot)

        guild = MagicMock(spec=discord.Guild)
        guild.id = guild_id

        v_role = MagicMock(spec=discord.Role)
        v_role.id = verified_role_id
        u_role = MagicMock(spec=discord.Role)
        u_role.id = unverified_role_id

        guild.get_role.side_effect = lambda rid: v_role if rid == verified_role_id else (u_role if rid == unverified_role_id else None)

        member = MagicMock(spec=discord.Member)
        member.guild = guild
        member.roles = [u_role]
        member.add_roles = AsyncMock()
        member.remove_roles = AsyncMock()

        interaction = MagicMock(spec=discord.Interaction)
        interaction.guild = guild
        interaction.guild_id = guild_id
        interaction.user = member
        interaction.response = MagicMock()
        interaction.response.send_message = AsyncMock()

        # Trigger verify button callback
        await view.verify_button.callback(interaction)

        member.add_roles.assert_awaited_once_with(v_role, reason="KROVEX Joingate: One-click verification passed")
        member.remove_roles.assert_awaited_once_with(u_role, reason="KROVEX Joingate: Quarantine role removed")
        interaction.response.send_message.assert_awaited_once()
        assert "Verification Complete" in interaction.response.send_message.call_args[0][0]
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_joingate_captcha_modal():
    db = await create_test_db()
    try:
        repo = JoingateRepository(db)
        guild_id = 12345
        verified_role_id = 101
        unverified_role_id = 202

        await repo.upsert(JoingateSettings(
            guild_id=guild_id,
            enabled=True,
            channel_id=999,
            verified_role_id=verified_role_id,
            unverified_role_id=unverified_role_id,
            verification_type="captcha",
        ))

        bot = MagicMock()
        bot.joingate_repo = repo

        guild = MagicMock(spec=discord.Guild)
        guild.id = guild_id
        v_role = MagicMock(spec=discord.Role)
        v_role.id = verified_role_id
        u_role = MagicMock(spec=discord.Role)
        u_role.id = unverified_role_id
        guild.get_role.side_effect = lambda rid: v_role if rid == verified_role_id else (u_role if rid == unverified_role_id else None)

        member = MagicMock(spec=discord.Member)
        member.guild = guild
        member.roles = [u_role]
        member.add_roles = AsyncMock()
        member.remove_roles = AsyncMock()

        # 1. Test Incorrect Answer
        modal = JoingateCaptchaModal(bot, num1=10, num2=5)
        modal.answer_input._value = "99"  # Incorrect (expected 15)

        interaction = MagicMock(spec=discord.Interaction)
        interaction.guild = guild
        interaction.user = member
        interaction.response = MagicMock()
        interaction.response.send_message = AsyncMock()

        await modal.on_submit(interaction)
        interaction.response.send_message.assert_awaited_once()
        assert "Verification Failed" in interaction.response.send_message.call_args[0][0]
        member.add_roles.assert_not_called()

        # 2. Test Correct Answer
        modal_correct = JoingateCaptchaModal(bot, num1=10, num2=5)
        modal_correct.answer_input._value = "15"  # Correct

        interaction_correct = MagicMock(spec=discord.Interaction)
        interaction_correct.guild = guild
        interaction_correct.user = member
        interaction_correct.response = MagicMock()
        interaction_correct.response.send_message = AsyncMock()

        await modal_correct.on_submit(interaction_correct)
        member.add_roles.assert_awaited_once_with(v_role, reason="KROVEX Joingate: Captcha verification completed")
        member.remove_roles.assert_awaited_once_with(u_role, reason="KROVEX Joingate: Quarantine role removed")
        assert "Verification Successful" in interaction_correct.response.send_message.call_args[0][0]
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_joingate_on_member_join_quarantine():
    db = await create_test_db()
    try:
        repo = JoingateRepository(db)
        guild_id = 777888
        unverified_role_id = 999

        await repo.upsert(JoingateSettings(
            guild_id=guild_id,
            enabled=True,
            channel_id=123,
            verified_role_id=456,
            unverified_role_id=unverified_role_id,
        ))

        bot = MagicMock()
        bot.joingate_repo = repo
        bot.security_repo = MagicMock()
        bot.security_repo.get_or_create_settings = AsyncMock(return_value={"enabled": True})

        service = SecurityService(bot)

        guild = MagicMock(spec=discord.Guild)
        guild.id = guild_id
        u_role = MagicMock(spec=discord.Role)
        u_role.id = unverified_role_id
        guild.get_role.return_value = u_role

        member = MagicMock(spec=discord.Member)
        member.id = 555123
        member.guild = guild
        member.bot = False
        member.roles = []
        member.add_roles = AsyncMock()

        await service.on_member_join(member)

        member.add_roles.assert_awaited_once_with(u_role, reason="KROVEX Joingate: New member quarantine")
    finally:
        await db.close()
