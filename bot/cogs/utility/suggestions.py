"""Community Suggestions System Cog for KROVEX."""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any, Dict, Optional

import discord
from discord import app_commands
from discord.ext import commands

from bot.core.context import UnifiedContext
from bot.utils.embeds import EmbedBuilder
from bot.utils.logger import get_logger

if TYPE_CHECKING:
    from bot.core.bot import DeathBot

logger = get_logger("death_bot.cogs.suggestions")

STATUS_STYLES: Dict[str, tuple[str, int]] = {
    "pending": ("🕒 Pending Review", 0x8B5CF6),
    "considering": ("🤔 Under Consideration", 0xF59E0B),
    "approved": ("✅ Approved", 0x22C55E),
    "denied": ("❌ Denied", 0xEF4444),
    "implemented": ("🚀 Implemented", 0x22D3EE),
}


def build_suggestion_embed(
    record: Dict[str, Any],
    author: Optional[discord.abc.User] = None,
) -> discord.Embed:
    """Build a formatted suggestion embed from a database record."""
    sid = int(record["suggestion_id"])
    status_key = str(record.get("status", "pending")).lower()
    status_label, color = STATUS_STYLES.get(status_key, STATUS_STYLES["pending"])

    upvotes = json.loads(record.get("upvotes") or "[]") if isinstance(record.get("upvotes"), str) else list(record.get("upvotes") or [])
    downvotes = json.loads(record.get("downvotes") or "[]") if isinstance(record.get("downvotes"), str) else list(record.get("downvotes") or [])

    embed = discord.Embed(
        title=f"💡 Suggestion #{sid}",
        description=str(record.get("content", "")),
        color=color,
        timestamp=datetime.now(timezone.utc),
    )
    if author is not None:
        embed.set_author(name=str(author), icon_url=getattr(getattr(author, "display_avatar", None), "url", None))
    else:
        embed.add_field(name="Author", value=f"<@{record.get('author_id')}>", inline=True)

    embed.add_field(name="Status", value=status_label, inline=True)
    embed.add_field(name="Votes", value=f"👍 **{len(upvotes)}**  •  👎 **{len(downvotes)}**", inline=True)

    reason = record.get("staff_reason")
    staff_id = record.get("staff_id")
    if reason or staff_id:
        staff_line = f"<@{staff_id}>" if staff_id else "Staff"
        embed.add_field(
            name=f"Staff Response ({staff_line})",
            value=str(reason or "No reason provided.")[:1024],
            inline=False,
        )

    embed.set_footer(text=f"KROVEX SUGGESTIONS • Suggestion #{sid}")
    return embed


def _extract_suggestion_id(message: Optional[discord.Message]) -> Optional[int]:
    if not message or not message.embeds:
        return None
    footer_text = getattr(getattr(message.embeds[0], "footer", None), "text", "") or ""
    m = re.search(r"Suggestion #(\d+)", footer_text)
    if m:
        return int(m.group(1))
    title_text = getattr(message.embeds[0], "title", "") or ""
    m = re.search(r"Suggestion #(\d+)", title_text)
    return int(m.group(1)) if m else None


class SuggestionDecisionModal(discord.ui.Modal, title="Update Suggestion Status"):
    status_input = discord.ui.TextInput(
        label="Status (approved, denied, implemented, considering)",
        placeholder="approved",
        required=True,
        max_length=20,
    )
    reason_input = discord.ui.TextInput(
        label="Staff reason / note",
        placeholder="Optional explanation for the community...",
        required=False,
        max_length=500,
        style=discord.TextStyle.paragraph,
    )

    def __init__(self, bot: "DeathBot", suggestion_id: int, message: discord.Message) -> None:
        super().__init__()
        self.bot = bot
        self.suggestion_id = suggestion_id
        self.target_message = message

    async def on_submit(self, interaction: discord.Interaction) -> None:
        status = self.status_input.value.strip().lower()
        if status not in STATUS_STYLES:
            await interaction.response.send_message(
                f"❌ Invalid status `{status}`. Use: `approved`, `denied`, `implemented`, or `considering`.",
                ephemeral=True,
            )
            return
        reason = self.reason_input.value.strip() or None
        repo = getattr(self.bot, "suggestion_repo", None)
        if not repo:
            await interaction.response.send_message("❌ Suggestion repository unavailable.", ephemeral=True)
            return

        updated = await repo.set_status(self.suggestion_id, status, interaction.user.id, reason)
        if not updated:
            await interaction.response.send_message("❌ Suggestion not found.", ephemeral=True)
            return

        author = interaction.guild.get_member(int(updated["author_id"])) if interaction.guild else None
        embed = build_suggestion_embed(updated, author=author)
        await self.target_message.edit(embed=embed)
        if interaction.guild and hasattr(self.bot, "dispatch"):
            self.bot.dispatch(
                "krovex_audit_event",
                interaction.guild,
                "mod_action",
                f"Suggestion #{self.suggestion_id} {status.title()}",
                f"Staff: {interaction.user.mention}\nReason: {reason or 'None'}",
                interaction.user.id,
                int(updated["author_id"]),
                STATUS_STYLES[status][1],
            )
        await interaction.response.send_message(
            f"✅ Suggestion **#{self.suggestion_id}** marked as **{status}**.",
            ephemeral=True,
        )


class SuggestionVoteView(discord.ui.View):
    """Persistent voting and staff management buttons for suggestion cards."""

    def __init__(self, bot: "DeathBot") -> None:
        super().__init__(timeout=None)
        self.bot = bot

    async def _handle_vote(self, interaction: discord.Interaction, vote_type: str) -> None:
        sid = _extract_suggestion_id(interaction.message)
        repo = getattr(self.bot, "suggestion_repo", None)
        if not sid or not repo:
            await interaction.response.send_message("❌ Could not resolve suggestion record.", ephemeral=True)
            return
        updated = await repo.toggle_vote(sid, interaction.user.id, vote_type)
        if not updated:
            await interaction.response.send_message("❌ Suggestion no longer exists.", ephemeral=True)
            return
        author = interaction.guild.get_member(int(updated["author_id"])) if interaction.guild else None
        embed = build_suggestion_embed(updated, author=author)
        await interaction.response.edit_message(embed=embed, view=self)

    @discord.ui.button(label="Upvote", style=discord.ButtonStyle.success, emoji="👍", custom_id="krovex_suggest_up")
    async def upvote_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await self._handle_vote(interaction, "up")

    @discord.ui.button(label="Downvote", style=discord.ButtonStyle.danger, emoji="👎", custom_id="krovex_suggest_down")
    async def downvote_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await self._handle_vote(interaction, "down")

    @discord.ui.button(label="Staff Review", style=discord.ButtonStyle.secondary, emoji="⚖️", custom_id="krovex_suggest_manage")
    async def manage_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        perms = getattr(getattr(interaction, "user", None), "guild_permissions", None)
        if not (perms and (getattr(perms, "manage_guild", False) or getattr(perms, "administrator", False))):
            await interaction.response.send_message("❌ Only server staff with **Manage Server** can review suggestions.", ephemeral=True)
            return
        sid = _extract_suggestion_id(interaction.message)
        if not sid or not interaction.message:
            await interaction.response.send_message("❌ Could not resolve suggestion ID.", ephemeral=True)
            return
        await interaction.response.send_modal(SuggestionDecisionModal(self.bot, sid, interaction.message))


class Suggestions(commands.GroupCog, group_name="suggest", group_description="Submit and manage community suggestions"):
    """Community suggestions submission, voting, and staff review commands."""

    def __init__(self, bot: "DeathBot") -> None:
        super().__init__()
        self.bot = bot

    async def cog_load(self) -> None:
        try:
            self.bot.add_view(SuggestionVoteView(self.bot))
        except Exception:
            pass

    async def _execute_submit(self, ctx: UnifiedContext, idea: str) -> None:
        await ctx.defer(ephemeral=True)
        if not ctx.guild:
            return
        repo = getattr(self.bot, "suggestion_repo", None)
        if not repo:
            await ctx.send_error("Unavailable", "Suggestion repository is not initialized.")
            return

        settings = await repo.get_settings(ctx.guild.id)
        ch_id = settings.get("channel_id") if isinstance(settings, dict) else None
        target_ch = ctx.guild.get_channel(int(ch_id)) if ch_id else ctx.channel
        if not isinstance(target_ch, discord.TextChannel):
            target_ch = ctx.channel if isinstance(ctx.channel, discord.TextChannel) else None
        if target_ch is None:
            await ctx.send_error("No Channel", "Please configure a suggestions channel with `/suggest channel`.")
            return

        sid = await repo.create_suggestion(ctx.guild.id, ctx.author.id, target_ch.id, idea.strip())
        record = await repo.get_suggestion(sid)
        embed = build_suggestion_embed(record, author=ctx.author)
        msg = await target_ch.send(embed=embed, view=SuggestionVoteView(self.bot))
        await repo.set_message_id(sid, msg.id)

        await ctx.send_success(
            "Suggestion Submitted",
            f"Your suggestion **#{sid}** has been posted in {target_ch.mention}!",
        )

    @commands.command(name="suggest", help="Submit a community suggestion.")
    async def suggest_prefix(self, ctx: commands.Context, *, idea: str) -> None:
        await self._execute_submit(UnifiedContext.from_prefix(ctx), idea)

    @app_commands.command(name="submit", description="Submit a new community suggestion.")
    @app_commands.describe(idea="Your suggestion or feature idea")
    async def suggest_submit_slash(self, interaction: discord.Interaction, idea: str) -> None:
        await self._execute_submit(UnifiedContext.from_interaction(interaction), idea)

    @app_commands.command(name="channel", description="Set the channel where community suggestions are posted.")
    @app_commands.describe(channel="Target text channel for suggestions")
    @app_commands.default_permissions(manage_guild=True)
    async def suggest_channel_slash(self, interaction: discord.Interaction, channel: discord.TextChannel) -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        await ctx.defer(ephemeral=True)
        if not ctx.guild or not getattr(self.bot, "suggestion_repo", None):
            return
        await self.bot.suggestion_repo.set_channel(ctx.guild.id, channel.id)
        await ctx.send_success("Suggestions Channel Set", f"Suggestions will now be posted in {channel.mention}.")

    async def _update_decision(
        self,
        interaction: discord.Interaction,
        suggestion_id: int,
        status: str,
        reason: Optional[str] = None,
    ) -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        await ctx.defer(ephemeral=True)
        repo = getattr(self.bot, "suggestion_repo", None)
        if not ctx.guild or not repo:
            return
        updated = await repo.set_status(suggestion_id, status, interaction.user.id, reason)
        if not updated or int(updated["guild_id"]) != ctx.guild.id:
            await ctx.send_error("Not Found", f"Suggestion `#{suggestion_id}` was not found in this server.")
            return

        ch = ctx.guild.get_channel(int(updated["channel_id"]))
        msg_id = updated.get("message_id")
        if isinstance(ch, discord.TextChannel) and msg_id:
            try:
                msg = await ch.fetch_message(int(msg_id))
                author = ctx.guild.get_member(int(updated["author_id"]))
                await msg.edit(embed=build_suggestion_embed(updated, author=author))
            except Exception:
                pass
        await ctx.send_success("Suggestion Updated", f"Suggestion **#{suggestion_id}** marked as **{status}**.")

    @app_commands.command(name="approve", description="Approve a community suggestion.")
    @app_commands.default_permissions(manage_guild=True)
    async def suggest_approve_slash(
        self, interaction: discord.Interaction, suggestion_id: int, reason: Optional[str] = None
    ) -> None:
        await self._update_decision(interaction, suggestion_id, "approved", reason)

    @app_commands.command(name="deny", description="Deny a community suggestion.")
    @app_commands.default_permissions(manage_guild=True)
    async def suggest_deny_slash(
        self, interaction: discord.Interaction, suggestion_id: int, reason: Optional[str] = None
    ) -> None:
        await self._update_decision(interaction, suggestion_id, "denied", reason)

    @app_commands.command(name="implement", description="Mark a community suggestion as implemented.")
    @app_commands.default_permissions(manage_guild=True)
    async def suggest_implement_slash(
        self, interaction: discord.Interaction, suggestion_id: int, reason: Optional[str] = None
    ) -> None:
        await self._update_decision(interaction, suggestion_id, "implemented", reason)


async def setup(bot: "DeathBot") -> None:
    await bot.add_cog(Suggestions(bot))
