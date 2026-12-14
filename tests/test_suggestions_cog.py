"""Tests for KROVEX Community Suggestions System."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from bot.cogs.utility.suggestions import (
    SuggestionDecisionModal,
    Suggestions,
    SuggestionVoteView,
    build_suggestion_embed,
)
from bot.core.context import UnifiedContext
from bot.database.repositories.sqlite_repos import SuggestionRepository
from bot.database.sqlite_manager import SQLiteDatabaseManager


@pytest.mark.asyncio
async def test_suggestion_repository_crud_voting_and_status(tmp_path):
    db = SQLiteDatabaseManager(db_path=tmp_path / "suggest.sqlite")
    await db.connect()
    try:
        repo = SuggestionRepository(db)
        await repo.set_channel(1001, 2002)
        settings = await repo.get_settings(1001)
        assert settings["channel_id"] == 2002

        sid = await repo.create_suggestion(1001, 3003, 2002, "Add dark theme preset")
        await repo.set_message_id(sid, 4004)
        rec = await repo.get_suggestion(sid)
        assert rec["message_id"] == 4004
        assert rec["status"] == "pending"

        # Upvote -> switch to downvote -> unvote
        rec = await repo.toggle_vote(sid, 999, "up")
        assert rec["upvotes"] == "[999]"
        assert rec["downvotes"] == "[]"

        rec = await repo.toggle_vote(sid, 999, "down")
        assert rec["upvotes"] == "[]"
        assert rec["downvotes"] == "[999]"

        rec = await repo.toggle_vote(sid, 999, "down")
        assert rec["downvotes"] == "[]"

        rec = await repo.set_status(sid, "approved", 777, "Great idea!")
        assert rec["status"] == "approved"
        assert rec["staff_id"] == 777
        assert rec["staff_reason"] == "Great idea!"
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_suggest_submit_and_vote_view(tmp_path):
    db = SQLiteDatabaseManager(db_path=tmp_path / "suggest_cog.sqlite")
    await db.connect()
    try:
        repo = SuggestionRepository(db)
        bot = MagicMock()
        bot.suggestion_repo = repo
        bot.add_view = MagicMock()
        bot.dispatch = MagicMock()

        cog = Suggestions(bot)
        ctx = MagicMock(spec=UnifiedContext)
        ctx.guild = MagicMock(spec=discord.Guild)
        ctx.guild.id = 555
        ctx.author = MagicMock(spec=discord.Member)
        ctx.author.id = 666
        ctx.author.display_avatar = MagicMock(url="https://example.com/a.png")
        ctx.defer = AsyncMock()
        ctx.send_success = AsyncMock()
        ctx.send_error = AsyncMock()

        target_ch = MagicMock(spec=discord.TextChannel)
        target_ch.id = 777
        target_ch.mention = "<#777>"
        sent_msg = MagicMock(spec=discord.Message)
        sent_msg.id = 888
        target_ch.send = AsyncMock(return_value=sent_msg)
        ctx.channel = target_ch

        await cog._execute_submit(ctx, "Add weekly trivia events")

        target_ch.send.assert_awaited_once()
        sent_embed = target_ch.send.call_args.kwargs["embed"]
        assert "Suggestion #1" in sent_embed.title
        ctx.send_success.assert_awaited_once()

        # Test vote button
        view = SuggestionVoteView(bot)
        interaction = MagicMock(spec=discord.Interaction)
        interaction.user = MagicMock(spec=discord.Member)
        interaction.user.id = 123
        interaction.guild = ctx.guild
        ctx.guild.get_member = MagicMock(return_value=ctx.author)
        interaction.message = MagicMock(spec=discord.Message)
        interaction.message.embeds = [sent_embed]
        interaction.response = MagicMock()
        interaction.response.edit_message = AsyncMock()

        await view.upvote_btn.callback(interaction)
        interaction.response.edit_message.assert_awaited_once()
        edited_embed = interaction.response.edit_message.call_args.kwargs["embed"]
        assert "👍 **1**" in edited_embed.fields[1].value

        # Test staff decision modal
        staff_msg = MagicMock(spec=discord.Message)
        staff_msg.edit = AsyncMock()
        modal = SuggestionDecisionModal(bot, 1, staff_msg)
        modal.status_input._value = "approved"
        modal.reason_input._value = "Scheduled for next release"
        staff_inter = MagicMock(spec=discord.Interaction)
        staff_inter.user = MagicMock(spec=discord.Member)
        staff_inter.user.id = 999
        staff_inter.user.mention = "<@999>"
        staff_inter.guild = ctx.guild
        staff_inter.response = MagicMock()
        staff_inter.response.send_message = AsyncMock()

        await modal.on_submit(staff_inter)
        staff_msg.edit.assert_awaited_once()
        bot.dispatch.assert_called_once()
        assert bot.dispatch.call_args.args[0] == "krovex_audit_event"
    finally:
        await db.close()
