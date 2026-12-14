"""Tests for Phase 5 SOUL AI Evolution (Knowledge, Personas, Quotas, Advisors)."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from bot.cogs.soul.cog import Soul
from bot.database.sqlite_manager import SQLiteDatabaseManager
from bot.services.ai.evolution import (
    SoulHelpDeskAdvisor,
    SoulKnowledgeService,
    SoulPersonaService,
    SoulQuotaService,
)


def _make_interaction(guild: MagicMock, *, admin: bool = True, mod: bool = True) -> MagicMock:
    user = MagicMock(spec=discord.Member)
    user.id = 1001
    user.mention = "<@1001>"
    perms = discord.Permissions.none()
    perms.administrator = admin
    perms.manage_guild = admin
    perms.manage_messages = mod
    user.guild_permissions = perms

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


@pytest.mark.asyncio
async def test_soul_knowledge_persona_and_quota_isolation(tmp_path) -> None:
    db = SQLiteDatabaseManager(tmp_path / "phase5.db")
    await db.connect()
    try:
        kb = SoulKnowledgeService(db)
        await kb.add_entry(111, "Server Rules", "Be respectful and no spam.", category="rules", created_by=10)
        await kb.add_entry(222, "Other Guild", "Secret guild B info.", category="rules", created_by=20)

        g1_matches = await kb.search_entries(111, "respectful spam")
        assert len(g1_matches) == 1
        assert g1_matches[0]["title"] == "Server Rules"
        assert await kb.search_entries(222, "respectful spam") == []

        # Cross-guild delete rejected
        assert await kb.delete_entry(222, g1_matches[0]["id"]) is False

        persona = SoulPersonaService(db)
        cfg = await persona.configure_guild(111, personality_style="cyber_analyst", persona_prompt="Be concise.", user_daily_limit=2)
        assert cfg["personality_style"] == "cyber_analyst"
        assert cfg["persona_prompt"] == "Be concise."
        with pytest.raises(ValueError):
            await persona.configure_guild(111, personality_style="invalid_style")

        quota = SoulQuotaService(db)
        ok1, _, c1 = await quota.check_and_increment(111, 50, guild_limit=10, user_limit=2)
        ok2, _, c2 = await quota.check_and_increment(111, 50, guild_limit=10, user_limit=2)
        ok3, msg3, _ = await quota.check_and_increment(111, 50, guild_limit=10, user_limit=2)
        assert ok1 is True and c1["user_used"] == 1
        assert ok2 is True and c2["user_used"] == 2
        assert ok3 is False and "quota reached" in msg3.lower()
    finally:
        await db.close()


def test_soul_helpdesk_and_moderation_advisory() -> None:
    summary = SoulHelpDeskAdvisor.summarize_messages(
        [
            {"sender_id": 1, "is_staff": False, "content": "I need help with role sync."},
            {"sender_id": 2, "is_staff": True, "content": "Checking now."},
        ],
        subject="Role Sync",
    )
    assert "Role Sync" in summary
    assert "1 staff, 1 member" in summary

    adv_low = SoulHelpDeskAdvisor.moderation_advisory([], target_label="<@9>")
    assert adv_low["advisory_only"] is True
    assert adv_low["risk_level"] == "LOW"

    adv_high = SoulHelpDeskAdvisor.moderation_advisory(
        [{"action": "WARN"}, {"action": "TIMEOUT"}, {"action": "WARN"}],
        target_label="<@9>",
    )
    assert adv_high["advisory_only"] is True
    assert adv_high["risk_level"] == "HIGH"


@pytest.mark.asyncio
async def test_soul_cog_evolution_commands(tmp_path) -> None:
    db = SQLiteDatabaseManager(tmp_path / "phase5_cog.db")
    await db.connect()
    try:
        bot = SimpleNamespace(
            db_manager=db,
            mod_repo=SimpleNamespace(get_user_cases=AsyncMock(return_value=[])),
            soul_service=None,
            soul_provider=None,
        )
        cog = Soul(bot)  # type: ignore[arg-type]
        guild = MagicMock(spec=discord.Guild)
        guild.id = 333
        guild.name = "SOUL Guild"
        target = MagicMock(spec=discord.Member)
        target.id = 444
        target.mention = "<@444>"

        await cog.soul_configure_slash.callback(cog, _make_interaction(guild), True, 200, 20, 2.0)
        await cog.soul_persona_slash.callback(cog, _make_interaction(guild), "professional", "Stay formal.")
        await cog.soul_knowledge_slash.callback(cog, _make_interaction(guild), "add", "FAQ", "Use /help", "faq")
        i_search = _make_interaction(guild, admin=False, mod=False)
        await cog.soul_knowledge_slash.callback(cog, i_search, "search", None, None, "general", "help")
        assert "FAQ" in str(i_search.followup.send.call_args.kwargs["embeds"][0].description)

        i_adv = _make_interaction(guild, admin=False, mod=True)
        await cog.soul_advisory_slash.callback(cog, i_adv, target)
        assert "Read-Only" in str(i_adv.followup.send.call_args.kwargs["embeds"][0].title)

        i_diag = _make_interaction(guild, admin=True)
        await cog.soul_diagnostics_slash.callback(cog, i_diag)
        assert "SOUL Diagnostics" in str(i_diag.followup.send.call_args.kwargs["embeds"][0].title)
    finally:
        await db.close()
