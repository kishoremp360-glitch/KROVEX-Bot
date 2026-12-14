"""Tests for Phase 3 Advanced Moderation Platform (/modcase, /modmail, ModerationRepository)."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from bot.cogs.moderation.platform import ModCaseCog, ModMailCog
from bot.core.event_bus import EventBus
from bot.database.models import ModerationLog
from bot.database.repositories.sqlite_repos import ModerationRepository
from bot.database.sqlite_manager import SQLiteDatabaseManager
from bot.services.moderation_platform import validate_evidence_url


def _make_member(user_id: int, *, staff: bool = False) -> MagicMock:
    m = MagicMock(spec=discord.Member)
    m.id = user_id
    m.mention = f"<@{user_id}>"
    perms = discord.Permissions.none()
    if staff:
        perms.manage_messages = True
    m.guild_permissions = perms
    m.send = AsyncMock()
    return m


def _make_interaction(guild: MagicMock, user: MagicMock) -> MagicMock:
    inter = MagicMock(spec=discord.Interaction)
    inter.guild = guild
    inter.user = user
    inter.channel = MagicMock()
    inter.response = MagicMock()
    inter.response.is_done.return_value = True
    inter.response.defer = AsyncMock()
    inter.followup = MagicMock()
    inter.followup.send = AsyncMock()
    return inter


def test_validate_evidence_url() -> None:
    ok, cleaned = validate_evidence_url("https://example.com/proof.png")
    assert ok is True
    assert cleaned == "https://example.com/proof.png"

    bad_scheme, _ = validate_evidence_url("javascript:alert(1)")
    assert bad_scheme is False

    empty, _ = validate_evidence_url("")
    assert empty is False


@pytest.mark.asyncio
async def test_moderation_repository_cases_and_modmail(tmp_path) -> None:
    db = SQLiteDatabaseManager(tmp_path / "phase3.db")
    await db.connect()
    try:
        repo = ModerationRepository(db)
        guild_id = 123456789
        case_id = await repo.add_case(
            ModerationLog(
                guild_id=guild_id,
                case_id=0,
                user_id=2001,
                moderator_id=1001,
                action="WARN",
                reason="Spamming",
            )
        )
        assert case_id >= 1

        updated = await repo.update_case_metadata(
            guild_id,
            case_id,
            evidence_url="https://example.com/e.png",
            mod_notes="First offense",
            status="resolved",
            reversed_by=1001,
            reversal_reason="Appealed",
        )
        assert updated is True

        fetched = await repo.get_case(guild_id, case_id)
        assert fetched is not None
        assert fetched["evidence_url"] == "https://example.com/e.png"
        assert fetched["mod_notes"] == "First offense"
        assert fetched["status"] == "resolved"
        assert fetched["active"] == 0

        # Modmail lifecycle
        t_id = await repo.create_modmail_thread(guild_id, 2001, "Ban question")
        assert t_id >= 1
        assert await repo.get_open_modmail_thread(guild_id, 2001) is not None
        await repo.add_modmail_message(t_id, 2001, "Hello staff", is_staff=False)
        await repo.claim_modmail_thread(guild_id, t_id, 1001)
        await repo.add_modmail_message(t_id, 1001, "Reviewing now", is_staff=True)

        thread = await repo.get_modmail_thread(guild_id, t_id)
        assert thread is not None
        assert thread["claimed_by"] == 1001
        assert thread["first_response_at"] is not None

        msgs = await repo.get_modmail_messages(t_id)
        assert len(msgs) == 2

        stats = await repo.get_staff_workload_stats(guild_id)
        assert stats["total_cases"] == 1
        assert stats["modmail_open"] == 1

        closed = await repo.close_modmail_thread(guild_id, t_id, 1001, "Handled")
        assert closed is True
        assert await repo.get_open_modmail_thread(guild_id, 2001) is None
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_modcase_and_modmail_cogs_permissions_and_flow(tmp_path) -> None:
    db = SQLiteDatabaseManager(tmp_path / "phase3_cog.db")
    await db.connect()
    try:
        repo = ModerationRepository(db)
        bus = EventBus()
        events = []
        bus.subscribe("*", lambda e: events.append(e.event_type))

        staff = _make_member(1001, staff=True)
        user = _make_member(2001, staff=False)
        other_user = _make_member(3001, staff=False)

        guild = MagicMock(spec=discord.Guild)
        guild.id = 555111
        guild.name = "KROVEX Mod Guild"
        guild.get_member.side_effect = lambda uid: user if uid == 2001 else (staff if uid == 1001 else None)

        bot = SimpleNamespace(mod_repo=repo, event_bus=bus)
        case_cog = ModCaseCog(bot)  # type: ignore[arg-type]
        mail_cog = ModMailCog(bot)  # type: ignore[arg-type]

        case_id = await repo.add_case(
            ModerationLog(guild_id=guild.id, case_id=0, user_id=2001, moderator_id=1001, action="TIMEOUT", reason="Flood")
        )

        # Non-staff blocked from /modcase note
        i_denied = _make_interaction(guild, user)
        await case_cog.case_note.callback(case_cog, i_denied, case_id, "hack")
        assert "Permission Denied" in str(i_denied.followup.send.call_args.kwargs["embeds"][0].title)

        # Staff attaches evidence & resolves
        i_ev = _make_interaction(guild, staff)
        await case_cog.case_evidence.callback(case_cog, i_ev, case_id, "https://example.com/log.png")
        i_res = _make_interaction(guild, staff)
        await case_cog.case_resolve.callback(case_cog, i_res, case_id, "resolved", "Verified")
        i_work = _make_interaction(guild, staff)
        await case_cog.case_workload.callback(case_cog, i_work, None)
        assert i_work.followup.send.await_count == 1

        # User opens modmail, other user cannot reply, staff replies & closes
        i_open = _make_interaction(guild, user)
        await mail_cog.modmail_open.callback(mail_cog, i_open, "Help", "Need assistance")
        thread = await repo.get_open_modmail_thread(guild.id, user.id)
        assert thread is not None

        i_other = _make_interaction(guild, other_user)
        await mail_cog.modmail_reply.callback(mail_cog, i_other, thread["id"], "sneaky")
        assert "Permission Denied" in str(i_other.followup.send.call_args.kwargs["embeds"][0].title)

        i_reply = _make_interaction(guild, staff)
        await mail_cog.modmail_reply.callback(mail_cog, i_reply, thread["id"], "On it!")
        assert user.send.await_count == 1

        i_close = _make_interaction(guild, staff)
        await mail_cog.modmail_close.callback(mail_cog, i_close, thread["id"], "Done")
        assert "mod.case_updated" in events
        assert "mod.modmail_opened" in events
        assert "mod.modmail_replied" in events
        assert "mod.modmail_closed" in events
    finally:
        await db.close()
