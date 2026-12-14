"""Advanced Moderation Platform Cog (/modcase & /modmail) for KROVEX Phase 3."""
from __future__ import annotations

from typing import TYPE_CHECKING, Optional

import discord
from discord import app_commands
from discord.ext import commands

from bot.core.context import UnifiedContext
from bot.services.moderation_platform import (
    BRAND_PURPLE,
    SUCCESS_COLOR,
    build_case_detail_embed,
    emit_moderation_event,
    validate_evidence_url,
)
from bot.utils.embeds import EmbedBuilder

if TYPE_CHECKING:
    from bot.core.bot import DeathBot


def _is_mod_staff(member: discord.abc.User) -> bool:
    if not isinstance(member, discord.Member):
        return False
    perms = member.guild_permissions
    return bool(
        perms.administrator
        or perms.manage_guild
        or perms.manage_messages
        or perms.moderate_members
        or perms.ban_members
        or perms.kick_members
    )


class ModCaseCog(commands.GroupCog, group_name="modcase", group_description="Advanced moderation case management & workload metrics"):
    """Manage moderation case notes, evidence URLs, resolution status, and staff workload."""

    def __init__(self, bot: "DeathBot") -> None:
        super().__init__()
        self.bot = bot

    @app_commands.command(name="view", description="Inspect full moderation case details, notes, and evidence.")
    @app_commands.describe(case_id="Moderation case ID")
    @app_commands.default_permissions(manage_messages=True)
    async def case_view(self, interaction: discord.Interaction, case_id: int) -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        await ctx.defer(ephemeral=True)
        if not ctx.guild or not _is_mod_staff(ctx.author):
            await ctx.send_error("Permission Denied", "Moderator permissions are required.")
            return
        repo = getattr(self.bot, "mod_repo", None)
        if not repo:
            await ctx.send_error("Unavailable", "Moderation repository is unavailable.")
            return
        case = await repo.get_case(ctx.guild.id, case_id)
        if not case:
            await ctx.send_error("Not Found", f"Case `#{case_id}` was not found in this server.")
            return
        await ctx.reply(embed=build_case_detail_embed(case))

    @app_commands.command(name="note", description="Add or update internal moderator notes on a case.")
    @app_commands.describe(case_id="Moderation case ID", note="Internal moderator note")
    @app_commands.default_permissions(manage_messages=True)
    async def case_note(self, interaction: discord.Interaction, case_id: int, note: str) -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        await ctx.defer(ephemeral=True)
        if not ctx.guild or not _is_mod_staff(ctx.author):
            await ctx.send_error("Permission Denied", "Moderator permissions are required.")
            return
        repo = getattr(self.bot, "mod_repo", None)
        if not repo:
            await ctx.send_error("Unavailable", "Moderation repository is unavailable.")
            return
        updated = await repo.update_case_metadata(ctx.guild.id, case_id, mod_notes=note.strip()[:1000])
        if not updated:
            await ctx.send_error("Not Found", f"Case `#{case_id}` was not found.")
            return
        await emit_moderation_event(
            self.bot,
            "mod.case_updated",
            guild_id=ctx.guild.id,
            actor_id=ctx.author.id,
            payload={"case_id": case_id, "field": "mod_notes"},
        )
        await ctx.send_success("Case Note Saved", f"Updated moderator notes on Case `#{case_id}`.")

    @app_commands.command(name="evidence", description="Attach an evidence URL to a moderation case.")
    @app_commands.describe(case_id="Moderation case ID", url="http(s) evidence URL")
    @app_commands.default_permissions(manage_messages=True)
    async def case_evidence(self, interaction: discord.Interaction, case_id: int, url: str) -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        await ctx.defer(ephemeral=True)
        if not ctx.guild or not _is_mod_staff(ctx.author):
            await ctx.send_error("Permission Denied", "Moderator permissions are required.")
            return
        ok, cleaned = validate_evidence_url(url)
        if not ok:
            await ctx.send_error("Invalid Evidence URL", cleaned)
            return
        repo = getattr(self.bot, "mod_repo", None)
        if not repo:
            await ctx.send_error("Unavailable", "Moderation repository is unavailable.")
            return
        updated = await repo.update_case_metadata(ctx.guild.id, case_id, evidence_url=cleaned)
        if not updated:
            await ctx.send_error("Not Found", f"Case `#{case_id}` was not found.")
            return
        await emit_moderation_event(
            self.bot,
            "mod.case_updated",
            guild_id=ctx.guild.id,
            actor_id=ctx.author.id,
            payload={"case_id": case_id, "field": "evidence_url"},
        )
        await ctx.send_success("Evidence Attached", f"Attached evidence link to Case `#{case_id}`.")

    @app_commands.command(name="resolve", description="Mark a moderation case as resolved or reversed.")
    @app_commands.describe(
        case_id="Moderation case ID",
        status="New case status",
        reason="Resolution or reversal reason",
    )
    @app_commands.choices(
        status=[
            app_commands.Choice(name="resolved", value="resolved"),
            app_commands.Choice(name="reversed", value="reversed"),
        ]
    )
    @app_commands.default_permissions(manage_messages=True)
    async def case_resolve(
        self,
        interaction: discord.Interaction,
        case_id: int,
        status: str = "resolved",
        reason: str = "Resolved by moderator",
    ) -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        await ctx.defer(ephemeral=True)
        if not ctx.guild or not _is_mod_staff(ctx.author):
            await ctx.send_error("Permission Denied", "Moderator permissions are required.")
            return
        repo = getattr(self.bot, "mod_repo", None)
        if not repo:
            await ctx.send_error("Unavailable", "Moderation repository is unavailable.")
            return
        updated = await repo.update_case_metadata(
            ctx.guild.id,
            case_id,
            status=status,
            reversed_by=ctx.author.id,
            reversal_reason=reason.strip()[:400],
        )
        if not updated:
            await ctx.send_error("Not Found", f"Case `#{case_id}` was not found.")
            return
        await emit_moderation_event(
            self.bot,
            "mod.case_updated",
            guild_id=ctx.guild.id,
            actor_id=ctx.author.id,
            payload={"case_id": case_id, "status": status},
        )
        await ctx.send_success("Case Updated", f"Case `#{case_id}` marked as `{status.upper()}`.")

    @app_commands.command(name="list", description="List recent moderation cases for this server.")
    @app_commands.describe(status="Filter by status (optional)")
    @app_commands.choices(
        status=[
            app_commands.Choice(name="all", value=""),
            app_commands.Choice(name="active", value="active"),
            app_commands.Choice(name="resolved", value="resolved"),
            app_commands.Choice(name="reversed", value="reversed"),
        ]
    )
    @app_commands.default_permissions(manage_messages=True)
    async def case_list(self, interaction: discord.Interaction, status: str = "") -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        await ctx.defer(ephemeral=True)
        if not ctx.guild or not _is_mod_staff(ctx.author):
            await ctx.send_error("Permission Denied", "Moderator permissions are required.")
            return
        repo = getattr(self.bot, "mod_repo", None)
        if not repo:
            await ctx.send_error("Unavailable", "Moderation repository is unavailable.")
            return
        rows = await repo.list_recent_cases(ctx.guild.id, limit=15, status=status or None)
        if not rows:
            await ctx.send_info("No Cases", "No moderation cases matched that filter.")
            return
        lines = [
            f"`#{r['case_id']}` **{r['action']}** — <@{r['user_id']}> (`{str(r.get('status') or 'active').upper()}`)"
            for r in rows
        ]
        await ctx.reply(
            embed=EmbedBuilder.base(
                title=f"📋 Moderation Cases • {ctx.guild.name}",
                description="\n".join(lines),
                color=BRAND_PURPLE,
            )
        )

    @app_commands.command(name="workload", description="View staff moderation workload and modmail metrics.")
    @app_commands.describe(moderator="Optional moderator to filter")
    @app_commands.default_permissions(manage_messages=True)
    async def case_workload(
        self,
        interaction: discord.Interaction,
        moderator: Optional[discord.Member] = None,
    ) -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        await ctx.defer(ephemeral=True)
        if not ctx.guild or not _is_mod_staff(ctx.author):
            await ctx.send_error("Permission Denied", "Moderator permissions are required.")
            return
        repo = getattr(self.bot, "mod_repo", None)
        if not repo:
            await ctx.send_error("Unavailable", "Moderation repository is unavailable.")
            return
        stats = await repo.get_staff_workload_stats(ctx.guild.id, moderator_id=moderator.id if moderator else None)
        action_summary = "\n".join(f"• **{k}:** `{v}`" for k, v in stats["by_action"].items()) or "No cases recorded"
        top_summary = (
            "\n".join(f"• <@{m['moderator_id']}>: `{m['count']}`" for m in stats["top_moderators"])
            or "None"
        )
        embed = EmbedBuilder.base(
            title=f"📊 Staff Moderation Workload • {ctx.guild.name}",
            description=(
                f"**Total Cases:** `{stats['total_cases']}`\n"
                f"**Modmail Threads:** `{stats['modmail_open']}` open / `{stats['modmail_closed']}` closed"
            ),
            color=BRAND_PURPLE,
        )
        embed.add_field(name="Actions Breakdown", value=action_summary, inline=True)
        embed.add_field(name="Top Moderators", value=top_summary, inline=True)
        await ctx.reply(embed=embed)


class ModMailCog(commands.GroupCog, group_name="modmail", group_description="Private member-to-staff modmail inbox"):
    """Member-to-staff modmail threads persisted in SQLite."""

    def __init__(self, bot: "DeathBot") -> None:
        super().__init__()
        self.bot = bot

    @app_commands.command(name="open", description="Open a private modmail inquiry with server staff.")
    @app_commands.describe(subject="Short subject", message="Message for the moderation team")
    async def modmail_open(self, interaction: discord.Interaction, subject: str, message: str) -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        await ctx.defer(ephemeral=True)
        if not ctx.guild:
            return
        repo = getattr(self.bot, "mod_repo", None)
        if not repo:
            await ctx.send_error("Unavailable", "Moderation repository is unavailable.")
            return
        existing = await repo.get_open_modmail_thread(ctx.guild.id, ctx.author.id)
        if existing:
            thread_id = existing["id"]
            await repo.add_modmail_message(thread_id, ctx.author.id, message, is_staff=False)
            await ctx.send_success(
                "Modmail Updated",
                f"Appended your message to your existing open Modmail thread `#{thread_id}`.",
            )
            return

        thread_id = await repo.create_modmail_thread(ctx.guild.id, ctx.author.id, subject=subject)
        await repo.add_modmail_message(thread_id, ctx.author.id, message, is_staff=False)
        await emit_moderation_event(
            self.bot,
            "mod.modmail_opened",
            guild_id=ctx.guild.id,
            actor_id=ctx.author.id,
            payload={"thread_id": thread_id, "subject": subject[:120]},
        )
        await ctx.send_success(
            "Modmail Opened",
            f"Created Modmail thread `#{thread_id}` (**{subject[:80]}**). Staff will reply shortly.",
        )

    @app_commands.command(name="reply", description="Reply to an open modmail thread.")
    @app_commands.describe(thread_id="Modmail thread ID", message="Reply content")
    async def modmail_reply(self, interaction: discord.Interaction, thread_id: int, message: str) -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        await ctx.defer(ephemeral=True)
        if not ctx.guild:
            return
        repo = getattr(self.bot, "mod_repo", None)
        if not repo:
            await ctx.send_error("Unavailable", "Moderation repository is unavailable.")
            return
        thread = await repo.get_modmail_thread(ctx.guild.id, thread_id)
        if not thread:
            await ctx.send_error("Not Found", f"Modmail thread `#{thread_id}` was not found.")
            return
        if thread["status"] != "open":
            await ctx.send_error("Thread Closed", f"Modmail thread `#{thread_id}` is already closed.")
            return

        staff = _is_mod_staff(ctx.author)
        if not staff and thread["user_id"] != ctx.author.id:
            await ctx.send_error("Permission Denied", "You can only reply to your own modmail thread.")
            return

        await repo.add_modmail_message(thread_id, ctx.author.id, message, is_staff=staff)
        if staff and thread["user_id"] != ctx.author.id:
            member = ctx.guild.get_member(thread["user_id"])
            if member:
                try:
                    await member.send(
                        embed=EmbedBuilder.base(
                            title=f"📬 Modmail Reply from {ctx.guild.name} (#{thread_id})",
                            description=message[:1800],
                            color=BRAND_PURPLE,
                        )
                    )
                except Exception:
                    pass
        await emit_moderation_event(
            self.bot,
            "mod.modmail_replied",
            guild_id=ctx.guild.id,
            actor_id=ctx.author.id,
            payload={"thread_id": thread_id, "is_staff": staff},
        )
        await ctx.send_success("Reply Sent", f"Posted reply to Modmail thread `#{thread_id}`.")

    @app_commands.command(name="claim", description="Claim an open modmail thread as a moderator.")
    @app_commands.describe(thread_id="Modmail thread ID")
    @app_commands.default_permissions(manage_messages=True)
    async def modmail_claim(self, interaction: discord.Interaction, thread_id: int) -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        await ctx.defer(ephemeral=True)
        if not ctx.guild or not _is_mod_staff(ctx.author):
            await ctx.send_error("Permission Denied", "Moderator permissions are required.")
            return
        repo = getattr(self.bot, "mod_repo", None)
        if not repo:
            await ctx.send_error("Unavailable", "Moderation repository is unavailable.")
            return
        ok = await repo.claim_modmail_thread(ctx.guild.id, thread_id, ctx.author.id)
        if not ok:
            await ctx.send_error("Unable to Claim", f"Thread `#{thread_id}` was not found or is closed.")
            return
        await ctx.send_success("Thread Claimed", f"Modmail thread `#{thread_id}` is now assigned to {ctx.author.mention}.")

    @app_commands.command(name="close", description="Close an open modmail thread.")
    @app_commands.describe(thread_id="Modmail thread ID", reason="Closing note")
    async def modmail_close(self, interaction: discord.Interaction, thread_id: int, reason: str = "Resolved") -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        await ctx.defer(ephemeral=True)
        if not ctx.guild:
            return
        repo = getattr(self.bot, "mod_repo", None)
        if not repo:
            await ctx.send_error("Unavailable", "Moderation repository is unavailable.")
            return
        thread = await repo.get_modmail_thread(ctx.guild.id, thread_id)
        if not thread:
            await ctx.send_error("Not Found", f"Modmail thread `#{thread_id}` was not found.")
            return
        if not _is_mod_staff(ctx.author) and thread["user_id"] != ctx.author.id:
            await ctx.send_error("Permission Denied", "Only staff or the thread creator can close this thread.")
            return
        ok = await repo.close_modmail_thread(ctx.guild.id, thread_id, ctx.author.id, reason=reason)
        if not ok:
            await ctx.send_error("Already Closed", f"Modmail thread `#{thread_id}` is already closed.")
            return
        await emit_moderation_event(
            self.bot,
            "mod.modmail_closed",
            guild_id=ctx.guild.id,
            actor_id=ctx.author.id,
            payload={"thread_id": thread_id, "reason": reason[:120]},
        )
        await ctx.send_success("Thread Closed", f"Closed Modmail thread `#{thread_id}` ({reason[:120]}).")

    @app_commands.command(name="list", description="List modmail threads in this server.")
    @app_commands.describe(status="Filter threads by status")
    @app_commands.choices(
        status=[
            app_commands.Choice(name="open", value="open"),
            app_commands.Choice(name="closed", value="closed"),
            app_commands.Choice(name="all", value="all"),
        ]
    )
    @app_commands.default_permissions(manage_messages=True)
    async def modmail_list(self, interaction: discord.Interaction, status: str = "open") -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        await ctx.defer(ephemeral=True)
        if not ctx.guild or not _is_mod_staff(ctx.author):
            await ctx.send_error("Permission Denied", "Moderator permissions are required.")
            return
        repo = getattr(self.bot, "mod_repo", None)
        if not repo:
            await ctx.send_error("Unavailable", "Moderation repository is unavailable.")
            return
        threads = await repo.list_modmail_threads(ctx.guild.id, status=status, limit=20)
        if not threads:
            await ctx.send_info("Modmail Inbox Empty", f"No `{status}` modmail threads found.")
            return
        lines = [
            f"`#{t['id']}` **[{t['status'].upper()}]** {t['subject']} — <@{t['user_id']}>"
            + (f" (claimed by <@{t['claimed_by']}>)" if t.get("claimed_by") else "")
            for t in threads
        ]
        await ctx.reply(
            embed=EmbedBuilder.base(
                title=f"📬 Modmail Inbox ({status.upper()})",
                description="\n".join(lines),
                color=SUCCESS_COLOR if status == "open" else BRAND_PURPLE,
            )
        )

    @app_commands.command(name="view", description="View messages in a modmail thread.")
    @app_commands.describe(thread_id="Modmail thread ID")
    async def modmail_view(self, interaction: discord.Interaction, thread_id: int) -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        await ctx.defer(ephemeral=True)
        if not ctx.guild:
            return
        repo = getattr(self.bot, "mod_repo", None)
        if not repo:
            await ctx.send_error("Unavailable", "Moderation repository is unavailable.")
            return
        thread = await repo.get_modmail_thread(ctx.guild.id, thread_id)
        if not thread:
            await ctx.send_error("Not Found", f"Modmail thread `#{thread_id}` was not found.")
            return
        if not _is_mod_staff(ctx.author) and thread["user_id"] != ctx.author.id:
            await ctx.send_error("Permission Denied", "You can only view your own modmail thread.")
            return
        msgs = await repo.get_modmail_messages(thread_id, limit=15)
        body = "\n".join(
            f"**{'[STAFF] ' if m['is_staff'] else ''}<@{m['sender_id']}>:** {m['content'][:250]}"
            for m in msgs
        ) or "*No messages yet.*"
        await ctx.reply(
            embed=EmbedBuilder.base(
                title=f"📬 Modmail #{thread['id']} — {thread['subject']}",
                description=f"**Status:** `{thread['status'].upper()}` | **User:** <@{thread['user_id']}>\n\n{body[:3500]}",
                color=BRAND_PURPLE,
            )
        )


async def setup(bot: "DeathBot") -> None:
    await bot.add_cog(ModCaseCog(bot))
    await bot.add_cog(ModMailCog(bot))
