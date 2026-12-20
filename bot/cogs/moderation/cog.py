"""Moderation and channel governance cog for KROVEX."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING, List, Optional, Union

import discord
from discord import app_commands
from discord.ext import commands

from bot.core.context import UnifiedContext
from bot.database.models import ModerationLog
from bot.utils.embeds import EmbedBuilder
from bot.utils.emojis import KrovexEmoji
from bot.utils.logger import get_logger

if TYPE_CHECKING:
    from bot.core.bot import DeathBot

logger = get_logger("death_bot.cogs.moderation")
BRAND_COLOR = 0x2B2D31


class Moderation(commands.Cog, name="Moderation"):
    """Server moderation, sanctions, case logging, and channel governance."""

    mod = app_commands.Group(name="mod", description="KROVEX Moderation & Sanctions")
    sanctions = app_commands.Group(name="sanctions", description="Member sanctions & removals", parent=mod)
    warnings = app_commands.Group(name="warnings", description="Warning system", parent=mod)
    messages = app_commands.Group(name="messages", description="Message management", parent=mod)
    channels = app_commands.Group(name="channels", description="Channel governance", parent=mod)
    cases = app_commands.Group(name="cases", description="Moderation case management", parent=mod)
    bulk = app_commands.Group(name="bulk", description="Bulk moderation actions (Admin only)", parent=mod)

    def __init__(self, bot: DeathBot) -> None:
        self.bot = bot
        self._tempban_task: Optional[asyncio.Task] = None

    def _dispatch_audit(self, guild: discord.Guild, event_name: str, title: str, description: str, actor: discord.Member, target: Optional[Union[discord.Member, discord.User]] = None, color: int = 0x2B2D31) -> None:
        """Send a structured moderation event to the shared logging service."""
        self.bot.dispatch(
            "krovex_audit_event", guild, event_name, title, description,
            actor.id, target.id if target else None, color,
        )

    async def cog_load(self) -> None:
        if self._tempban_task is None or self._tempban_task.done():
            self._tempban_task = asyncio.create_task(self._tempban_expiry_loop())

    async def cog_unload(self) -> None:
        if self._tempban_task and not self._tempban_task.done():
            self._tempban_task.cancel()

    async def _tempban_expiry_loop(self) -> None:
        while True:
            try:
                await asyncio.sleep(30)
                await self.process_expired_tempbans()
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.debug("Tempban expiry loop error: %s", exc)

    async def process_expired_tempbans(self) -> int:
        """Unban expired TEMPBAN records that survived across bot restarts."""
        db = getattr(self.bot, "db", None)
        if db is None:
            return 0
        try:
            rows = await db.fetchall(
                "SELECT case_id, guild_id, user_id, expires_at FROM moderation_logs WHERE action = 'TEMPBAN' AND active = 1 AND expires_at IS NOT NULL"
            )
        except Exception:
            return 0

        now = datetime.now(timezone.utc)
        unbanned = 0
        for row in rows or []:
            raw_exp = row.get("expires_at")
            if not raw_exp:
                continue
            try:
                exp_dt = datetime.fromisoformat(str(raw_exp))
                if exp_dt.tzinfo is None:
                    exp_dt = exp_dt.replace(tzinfo=timezone.utc)
            except Exception:
                continue
            if now >= exp_dt:
                guild = self.bot.get_guild(int(row["guild_id"]))
                if guild is not None:
                    try:
                        await guild.unban(discord.Object(id=int(row["user_id"])), reason="KROVEX: Temporary ban expired")
                        unbanned += 1
                    except Exception:
                        pass
                try:
                    await db.execute(
                        "UPDATE moderation_logs SET active = 0, reversal_reason = 'Temporary ban expired' WHERE case_id = ? AND guild_id = ?",
                        (int(row["case_id"]), int(row["guild_id"])),
                    )
                except Exception:
                    pass
        return unbanned

    def _check_hierarchy(self, mod: discord.Member, bot_member: discord.Member, target: discord.Member) -> Optional[str]:
        """Validate role hierarchy and sovereign protections."""
        if target.id == mod.guild.owner_id:
            return "Cannot execute moderation actions on the Server Sovereign."
        if target.id == mod.id:
            return "You cannot moderate yourself."
        if target.id == bot_member.id:
            return "I cannot moderate myself."

        raw_owners = getattr(getattr(self.bot, "config", None), "owner_ids", []) or []
        bot_owners = getattr(self.bot, "owner_ids", None) or []
        if target.id in raw_owners or str(target.id) in [str(x) for x in raw_owners] or target.id in bot_owners:
            return "Cannot execute moderation actions on a KROVEX Bot Owner."

        target_pos = getattr(getattr(target, "top_role", None), "position", 0)
        mod_pos = getattr(getattr(mod, "top_role", None), "position", 0)
        bot_pos = getattr(getattr(bot_member, "top_role", None), "position", 0)

        # Mod hierarchy (unless guild owner)
        if mod.id != mod.guild.owner_id and target_pos >= mod_pos:
            return f"Cannot moderate {target.mention}: their highest role is equal to or higher than yours."

        # Bot hierarchy
        if target_pos >= bot_pos:
            return f"Cannot moderate {target.mention}: my role is not high enough to act on them."

        return None

    # ═══════════════════════════════════════════════════════════════════════════
    #  1. BAN & UNBAN
    # ═══════════════════════════════════════════════════════════════════════════

    async def _execute_ban(self, ctx: UnifiedContext, target: discord.Member, reason: str, delete_days: int = 0) -> None:
        if not ctx.guild:
            await ctx.send_error("Server Only", "This command can only be used in a server.")
            return

        bot_member = ctx.guild.me
        if not bot_member.guild_permissions.ban_members:
            await ctx.send_error("Missing Permission", "I need the **Ban Members** permission.")
            return

        author = ctx.author if isinstance(ctx.author, discord.Member) else None
        if not author or (not author.guild_permissions.ban_members and author.id != ctx.guild.owner_id):
            await ctx.send_error("Access Denied", "You need the **Ban Members** permission.")
            return

        err = self._check_hierarchy(author, bot_member, target)
        if err:
            await ctx.send_error("Hierarchy Error", err)
            return

        try:
            delete_sec = max(0, min(7, delete_days)) * 86400
            await ctx.guild.ban(target, reason=f"{reason} (Executor: {author})", delete_message_seconds=delete_sec)
            self._dispatch_audit(ctx.guild, "ban", "Member Banned", f"Member: {target.mention}\nReason: {reason}", author, target, 0xEF4444)

            if self.bot.moderation_repo:
                await self.bot.moderation_repo.add_case(ModerationLog(
                    guild_id=ctx.guild.id,
                    case_id=0,
                    user_id=target.id,
                    moderator_id=author.id,
                    action="BAN",
                    reason=reason,
                ))

            # Send appeal notice to target if server appeals are enabled
            if hasattr(self.bot, "appeal_repo") and self.bot.appeal_repo:
                try:
                    appeal_settings = await self.bot.appeal_repo.get_settings(ctx.guild.id)
                    if appeal_settings and appeal_settings.enabled and appeal_settings.allow_banned:
                        from bot.cogs.moderation.appeals import AppealStartView
                        dm_embed = EmbedBuilder.warning(
                            title=f"You have been banned from {ctx.guild.name}",
                            description=(
                                f"**Reason:** {reason}\n\n"
                                f"If you believe this sanction was issued in error or wish to appeal, "
                                f"click the button below to submit a formal appeal to the moderation staff."
                            ),
                        )
                        dm_view = AppealStartView(guild_id=ctx.guild.id)
                        await target.send(embed=dm_embed, view=dm_view)
                except Exception as dm_err:
                    logger.debug("Could not DM ban appeal button to %s: %s", target.id, dm_err)

            embed = EmbedBuilder.success(
                title=f"{KrovexEmoji.MODERATION} Member Banned",
                description=f"**{target}** (`{target.id}`) has been permanently banned from **{ctx.guild.name}**.\n\n"
                            f"• **Reason:** {reason}\n"
                            f"• **Moderator:** {author.mention}",
            )
            await ctx.reply(embed=embed)
        except Exception as e:
            await ctx.send_error("Ban Failed", str(e))

    @commands.command(name="ban", help="Ban a member from the server.")
    @commands.has_permissions(ban_members=True)
    async def ban_prefix(self, ctx: commands.Context, member: discord.Member, *, reason: str = "No reason provided") -> None:
        await self._execute_ban(UnifiedContext.from_prefix(ctx), member, reason)

    @sanctions.command(name="ban", description="Ban a member from the server.")
    @app_commands.describe(member="The member to ban", reason="Reason for the ban", delete_days="Days of messages to delete (0-7)")
    @app_commands.default_permissions(ban_members=True)
    async def ban_slash(self, interaction: discord.Interaction, member: discord.Member, reason: str = "No reason provided", delete_days: int = 0) -> None:
        await self._execute_ban(UnifiedContext.from_interaction(interaction), member, reason, delete_days)

    async def _execute_unban(self, ctx: UnifiedContext, user_id_str: str, reason: str) -> None:
        if not ctx.guild:
            await ctx.send_error("Server Only", "This command can only be used in a server.")
            return

        bot_member = ctx.guild.me
        if not bot_member.guild_permissions.ban_members:
            await ctx.send_error("Missing Permission", "I need the **Ban Members** permission.")
            return

        author = ctx.author if isinstance(ctx.author, discord.Member) else None
        if not author or (not author.guild_permissions.ban_members and author.id != ctx.guild.owner_id):
            await ctx.send_error("Access Denied", "You need the **Ban Members** permission.")
            return

        try:
            user_id = int(user_id_str.strip("<@!>"))
            user = await self.bot.fetch_user(user_id)
            await ctx.guild.unban(user, reason=f"{reason} (Executor: {author})")
            self._dispatch_audit(ctx.guild, "unban", "Member Unbanned", f"User: {user}\nReason: {reason}", author, user, 0x22C55E)

            if self.bot.moderation_repo:
                await self.bot.moderation_repo.add_case(ModerationLog(
                    guild_id=ctx.guild.id,
                    case_id=0,
                    user_id=user.id,
                    moderator_id=author.id,
                    action="UNBAN",
                    reason=reason,
                ))

            embed = EmbedBuilder.success(
                title=f"{KrovexEmoji.SUCCESS} Member Unbanned",
                description=f"**{user}** (`{user.id}`) was unbanned from **{ctx.guild.name}**.\n\n"
                            f"• **Reason:** {reason}\n"
                            f"• **Moderator:** {author.mention}",
            )
            await ctx.reply(embed=embed)
        except ValueError:
            await ctx.send_error("Invalid ID", "Please specify a valid numeric User ID.")
        except discord.NotFound:
            await ctx.send_error("Not Found", "This user is not currently banned in this server.")
        except Exception as e:
            await ctx.send_error("Unban Failed", str(e))

    @commands.command(name="unban", help="Unban a user by their User ID.")
    @commands.has_permissions(ban_members=True)
    async def unban_prefix(self, ctx: commands.Context, user_id: str, *, reason: str = "No reason provided") -> None:
        await self._execute_unban(UnifiedContext.from_prefix(ctx), user_id, reason)

    @sanctions.command(name="unban", description="Unban a user by User ID.")
    @app_commands.describe(user_id="The Discord User ID to unban", reason="Reason for unbanning")
    @app_commands.default_permissions(ban_members=True)
    async def unban_slash(self, interaction: discord.Interaction, user_id: str, reason: str = "No reason provided") -> None:
        await self._execute_unban(UnifiedContext.from_interaction(interaction), user_id, reason)

    # ═══════════════════════════════════════════════════════════════════════════
    #  2. KICK
    # ═══════════════════════════════════════════════════════════════════════════

    async def _execute_kick(self, ctx: UnifiedContext, target: discord.Member, reason: str) -> None:
        if not ctx.guild:
            await ctx.send_error("Server Only", "This command can only be used in a server.")
            return

        bot_member = ctx.guild.me
        if not bot_member.guild_permissions.kick_members:
            await ctx.send_error("Missing Permission", "I need the **Kick Members** permission.")
            return

        author = ctx.author if isinstance(ctx.author, discord.Member) else None
        if not author or (not author.guild_permissions.kick_members and author.id != ctx.guild.owner_id):
            await ctx.send_error("Access Denied", "You need the **Kick Members** permission.")
            return

        err = self._check_hierarchy(author, bot_member, target)
        if err:
            await ctx.send_error("Hierarchy Error", err)
            return

        try:
            await target.kick(reason=f"{reason} (Executor: {author})")
            self._dispatch_audit(ctx.guild, "kick", "Member Kicked", f"Member: {target.mention}\nReason: {reason}", author, target, 0xF97316)

            if self.bot.moderation_repo:
                await self.bot.moderation_repo.add_case(ModerationLog(
                    guild_id=ctx.guild.id,
                    case_id=0,
                    user_id=target.id,
                    moderator_id=author.id,
                    action="KICK",
                    reason=reason,
                ))

            embed = EmbedBuilder.success(
                title=f"{KrovexEmoji.MODERATION} Member Kicked",
                description=f"**{target}** (`{target.id}`) has been kicked from **{ctx.guild.name}**.\n\n"
                            f"• **Reason:** {reason}\n"
                            f"• **Moderator:** {author.mention}",
            )
            await ctx.reply(embed=embed)
        except Exception as e:
            await ctx.send_error("Kick Failed", str(e))

    @commands.command(name="kick", help="Kick a member from the server.")
    @commands.has_permissions(kick_members=True)
    async def kick_prefix(self, ctx: commands.Context, member: discord.Member, *, reason: str = "No reason provided") -> None:
        await self._execute_kick(UnifiedContext.from_prefix(ctx), member, reason)

    @sanctions.command(name="kick", description="Kick a member from the server.")
    @app_commands.describe(member="The member to kick", reason="Reason for the kick")
    @app_commands.default_permissions(kick_members=True)
    async def kick_slash(self, interaction: discord.Interaction, member: discord.Member, reason: str = "No reason provided") -> None:
        await self._execute_kick(UnifiedContext.from_interaction(interaction), member, reason)

    # ═══════════════════════════════════════════════════════════════════════════
    #  3. TIMEOUT & UNTIMEOUT
    # ═══════════════════════════════════════════════════════════════════════════

    async def _execute_timeout(self, ctx: UnifiedContext, target: discord.Member, minutes: int, reason: str) -> None:
        if not ctx.guild:
            await ctx.send_error("Server Only", "This command can only be used in a server.")
            return

        bot_member = ctx.guild.me
        if not bot_member.guild_permissions.moderate_members:
            await ctx.send_error("Missing Permission", "I need the **Timeout Members** permission.")
            return

        author = ctx.author if isinstance(ctx.author, discord.Member) else None
        if not author or (not author.guild_permissions.moderate_members and author.id != ctx.guild.owner_id):
            await ctx.send_error("Access Denied", "You need the **Timeout Members** permission.")
            return

        err = self._check_hierarchy(author, bot_member, target)
        if err:
            await ctx.send_error("Hierarchy Error", err)
            return

        if not (1 <= minutes <= 40320):
            await ctx.send_error("Invalid Duration", "Timeout duration must be between 1 minute and 28 days (40,320 mins).")
            return

        try:
            until = datetime.now(timezone.utc) + timedelta(minutes=minutes)
            await target.timeout(until, reason=f"{reason} (Executor: {author})")
            self._dispatch_audit(ctx.guild, "timeout", "Member Timed Out", f"Member: {target.mention}\nDuration: {minutes} minutes\nReason: {reason}", author, target, 0xEF4444)

            if self.bot.moderation_repo:
                await self.bot.moderation_repo.add_case(ModerationLog(
                    guild_id=ctx.guild.id,
                    case_id=0,
                    user_id=target.id,
                    moderator_id=author.id,
                    action="TIMEOUT",
                    reason=reason,
                    duration_seconds=minutes * 60,
                ))

            embed = EmbedBuilder.success(
                title=f"{KrovexEmoji.MODERATION} Member Timed Out",
                description=f"**{target}** was placed in timeout for **{minutes}m**.\n\n"
                            f"• **Expires:** <t:{int(until.timestamp())}:R>\n"
                            f"• **Reason:** {reason}\n"
                            f"• **Moderator:** {author.mention}",
            )
            await ctx.reply(embed=embed)
        except Exception as e:
            await ctx.send_error("Timeout Failed", str(e))

    @commands.command(name="timeout", aliases=["mute"], help="Place a member in timeout for a set number of minutes.")
    @commands.has_permissions(moderate_members=True)
    async def timeout_prefix(self, ctx: commands.Context, member: discord.Member, minutes: int = 10, *, reason: str = "No reason provided") -> None:
        await self._execute_timeout(UnifiedContext.from_prefix(ctx), member, minutes, reason)

    @sanctions.command(name="timeout", description="Place a member in timeout for minutes.")
    @app_commands.describe(member="Target member", minutes="Duration in minutes (1 to 40,320)", reason="Reason for timeout")
    @app_commands.default_permissions(moderate_members=True)
    async def timeout_slash(self, interaction: discord.Interaction, member: discord.Member, minutes: int = 10, reason: str = "No reason provided") -> None:
        await self._execute_timeout(UnifiedContext.from_interaction(interaction), member, minutes, reason)

    async def _execute_untimeout(self, ctx: UnifiedContext, target: discord.Member, reason: str) -> None:
        if not ctx.guild:
            await ctx.send_error("Server Only", "This command can only be used in a server.")
            return

        bot_member = ctx.guild.me
        if not bot_member.guild_permissions.moderate_members:
            await ctx.send_error("Missing Permission", "I need the **Timeout Members** permission.")
            return

        author = ctx.author if isinstance(ctx.author, discord.Member) else None
        if not author or (not author.guild_permissions.moderate_members and author.id != ctx.guild.owner_id):
            await ctx.send_error("Access Denied", "You need the **Timeout Members** permission.")
            return

        try:
            await target.timeout(None, reason=f"Untimeout: {reason} (Executor: {author})")
            self._dispatch_audit(ctx.guild, "timeout", "Member Timeout Removed", f"Member: {target.mention}\nReason: {reason}", author, target, 0x22C55E)

            if self.bot.moderation_repo:
                await self.bot.moderation_repo.add_case(ModerationLog(
                    guild_id=ctx.guild.id,
                    case_id=0,
                    user_id=target.id,
                    moderator_id=author.id,
                    action="UNTIMEOUT",
                    reason=reason,
                ))

            embed = EmbedBuilder.success(
                title=f"{KrovexEmoji.SUCCESS} Timeout Removed",
                description=f"Timeout for **{target}** was revoked.\n\n"
                            f"• **Reason:** {reason}\n"
                            f"• **Moderator:** {author.mention}",
            )
            await ctx.reply(embed=embed)
        except Exception as e:
            await ctx.send_error("Untimeout Failed", str(e))

    @commands.command(name="untimeout", aliases=["unmute"], help="Remove timeout from a member.")
    @commands.has_permissions(moderate_members=True)
    async def untimeout_prefix(self, ctx: commands.Context, member: discord.Member, *, reason: str = "No reason provided") -> None:
        await self._execute_untimeout(UnifiedContext.from_prefix(ctx), member, reason)

    @sanctions.command(name="untimeout", description="Remove timeout from a member.")
    @app_commands.describe(member="Target member", reason="Reason for removing timeout")
    @app_commands.default_permissions(moderate_members=True)
    async def untimeout_slash(self, interaction: discord.Interaction, member: discord.Member, reason: str = "No reason provided") -> None:
        await self._execute_untimeout(UnifiedContext.from_interaction(interaction), member, reason)

    # ═══════════════════════════════════════════════════════════════════════════
    #  4. WARN & WARNING HISTORY
    # ═══════════════════════════════════════════════════════════════════════════

    async def _execute_warn(self, ctx: UnifiedContext, target: discord.Member, reason: str) -> None:
        if not ctx.guild:
            await ctx.send_error("Server Only", "This command can only be used in a server.")
            return

        author = ctx.author if isinstance(ctx.author, discord.Member) else None
        if not author or (not author.guild_permissions.manage_messages and author.id != ctx.guild.owner_id):
            await ctx.send_error("Access Denied", "You need the **Manage Messages** permission.")
            return

        bot_member = ctx.guild.me
        err = self._check_hierarchy(author, bot_member, target)
        if err:
            await ctx.send_error("Hierarchy Error", err)
            return

        if not self.bot.moderation_repo:
            await ctx.send_error("Unavailable", "Moderation database service is offline.")
            return

        try:
            warn_id = await self.bot.moderation_repo.add_warning(ctx.guild.id, target.id, author.id, reason)
            self._dispatch_audit(ctx.guild, "warning", "Formal Warning Issued", f"Member: {target.mention}\nWarning ID: {warn_id}\nReason: {reason}", author, target, 0xF59E0B)
            all_warns = await self.bot.moderation_repo.get_warnings(ctx.guild.id, target.id)

            embed = EmbedBuilder.success(
                title=f"{KrovexEmoji.WARN} Formal Warning Issued",
                description=f"**{target}** was formally warned in **{ctx.guild.name}**.\n\n"
                            f"• **Warning ID:** `#{warn_id}`\n"
                            f"• **Reason:** {reason}\n"
                            f"• **Total Active Warnings:** `{len(all_warns)}`\n"
                            f"• **Moderator:** {author.mention}",
            )
            await ctx.reply(embed=embed)
        except Exception as e:
            await ctx.send_error("Warning Failed", str(e))

    @commands.command(name="warn", help="Issue a formal warning to a server member.")
    @commands.has_permissions(manage_messages=True)
    async def warn_prefix(self, ctx: commands.Context, member: discord.Member, *, reason: str = "No reason provided") -> None:
        await self._execute_warn(UnifiedContext.from_prefix(ctx), member, reason)

    @warnings.command(name="warn", description="Issue a formal warning to a member.")
    @app_commands.describe(member="Member to warn", reason="Reason for the warning")
    @app_commands.default_permissions(manage_messages=True)
    async def warn_slash(self, interaction: discord.Interaction, member: discord.Member, reason: str = "No reason provided") -> None:
        await self._execute_warn(UnifiedContext.from_interaction(interaction), member, reason)

    async def _execute_warnings(self, ctx: UnifiedContext, target: discord.Member) -> None:
        if not ctx.guild:
            await ctx.send_error("Server Only", "This command can only be used in a server.")
            return

        if not self.bot.moderation_repo:
            await ctx.send_error("Unavailable", "Moderation database service is offline.")
            return

        warns = await self.bot.moderation_repo.get_warnings(ctx.guild.id, target.id)
        if not warns:
            embed = EmbedBuilder.base(
                title=f"📜 Moderation History • {target}",
                description=f"{target.mention} has a clean record with **0** active warnings.",
                color=0x2ECC71,
                thumbnail=target.display_avatar.url,
            )
            await ctx.reply(embed=embed)
            return

        lines = []
        for w in warns[:15]:
            mod = ctx.guild.get_member(w["moderator_id"])
            mod_name = mod.display_name if mod else f"ID {w['moderator_id']}"
            lines.append(f"• **Warn #{w['warn_id']}** by {mod_name}: *{w['reason']}* ({w['created_at'][:10]})")

        embed = EmbedBuilder.base(
            title=f"📜 Warning Records • {target} [{len(warns)}]",
            description="\n".join(lines),
            color=BRAND_COLOR,
            thumbnail=target.display_avatar.url,
        )
        embed.set_footer(text=f"User ID: {target.id} • KROVEX Moderation Archive")
        await ctx.reply(embed=embed)

    @commands.command(name="warnings", aliases=["warns", "modlogs"], help="View a member's warning history.")
    @commands.has_permissions(manage_messages=True)
    async def warnings_prefix(self, ctx: commands.Context, member: Optional[discord.Member] = None) -> None:
        target = member or (ctx.author if isinstance(ctx.author, discord.Member) else None)
        if target:
            await self._execute_warnings(UnifiedContext.from_prefix(ctx), target)

    @warnings.command(name="warnings", description="View a member's warning history.")
    @app_commands.describe(member="Target member to inspect")
    @app_commands.default_permissions(manage_messages=True)
    async def warnings_slash(self, interaction: discord.Interaction, member: Optional[discord.Member] = None) -> None:
        target = member or (interaction.user if isinstance(interaction.user, discord.Member) else None)
        if target:
            await self._execute_warnings(UnifiedContext.from_interaction(interaction), target)

    async def _execute_clearwarns(self, ctx: UnifiedContext, target: discord.Member) -> None:
        if not ctx.guild:
            await ctx.send_error("Server Only", "This command can only be used in a server.")
            return

        author = ctx.author if isinstance(ctx.author, discord.Member) else None
        if not author or (not author.guild_permissions.manage_guild and author.id != ctx.guild.owner_id):
            await ctx.send_error("Access Denied", "You need the **Manage Server** permission to clear warnings.")
            return

        if not self.bot.moderation_repo:
            await ctx.send_error("Unavailable", "Moderation database service is offline.")
            return

        count = await self.bot.moderation_repo.clear_warnings(ctx.guild.id, target.id)
        embed = EmbedBuilder.success(
            title=f"{KrovexEmoji.SUCCESS} Warnings Cleared",
            description=f"Cleared **{count}** warning records for {target.mention}.",
        )
        await ctx.reply(embed=embed)

    @commands.command(name="clearwarns", aliases=["clearwarnings"], help="Clear all warnings for a member.")
    @commands.has_permissions(manage_guild=True)
    async def clearwarns_prefix(self, ctx: commands.Context, member: discord.Member) -> None:
        await self._execute_clearwarns(UnifiedContext.from_prefix(ctx), member)

    @warnings.command(name="clearwarns", description="Clear all warnings for a member.")
    @app_commands.describe(member="Member whose warnings to clear")
    @app_commands.default_permissions(manage_guild=True)
    async def clearwarns_slash(self, interaction: discord.Interaction, member: discord.Member) -> None:
        await self._execute_clearwarns(UnifiedContext.from_interaction(interaction), member)

    # ═══════════════════════════════════════════════════════════════════════════
    #  5. PURGE & BULK DELETE
    # ═══════════════════════════════════════════════════════════════════════════

    async def _execute_purge(self, ctx: UnifiedContext, amount: int) -> None:
        if not ctx.guild or not isinstance(ctx.channel, discord.TextChannel):
            await ctx.send_error("Invalid Context", "Purge can only be run in server text channels.")
            return

        author = ctx.author if isinstance(ctx.author, discord.Member) else None
        if not author or (not author.guild_permissions.manage_messages and author.id != ctx.guild.owner_id):
            await ctx.send_error("Access Denied", "You need the **Manage Messages** permission.")
            return

        bot_member = ctx.guild.me
        if not bot_member.guild_permissions.manage_messages:
            await ctx.send_error("Missing Permission", "I need the **Manage Messages** permission.")
            return

        if not (1 <= amount <= 100):
            await ctx.send_error("Invalid Range", "Purge amount must be between 1 and 100.")
            return

        try:
            deleted = await ctx.channel.purge(limit=amount)
            self._dispatch_audit(ctx.guild, "purge", "Messages Purged", f"Channel: {ctx.channel.mention}\nDeleted: {len(deleted)} messages", author, None, 0xEF4444)
            msg = await ctx.reply(f"{KrovexEmoji.SUCCESS} Successfully purged **{len(deleted)}** message(s).")
            # Auto-delete notification after 5s if prefix
            if isinstance(ctx._source, commands.Context):
                try:
                    await msg.delete(delay=5.0)
                except Exception:
                    pass
        except Exception as e:
            await ctx.send_error("Purge Failed", str(e))

    @commands.command(name="purge", aliases=["clean", "prune"], help="Bulk delete recent messages in the channel (1-100).")
    @commands.has_permissions(manage_messages=True)
    async def purge_prefix(self, ctx: commands.Context, amount: int = 10) -> None:
        await self._execute_purge(UnifiedContext.from_prefix(ctx), amount)

    @messages.command(name="purge", description="Bulk delete messages in the channel (1-100).")
    @app_commands.describe(amount="Number of messages to delete (1-100)")
    @app_commands.default_permissions(manage_messages=True)
    async def purge_slash(self, interaction: discord.Interaction, amount: int = 10) -> None:
        await self._execute_purge(UnifiedContext.from_interaction(interaction), amount)

    # ═══════════════════════════════════════════════════════════════════════════
    #  6. TEXT CHANNEL LOCK & UNLOCK
    # ═══════════════════════════════════════════════════════════════════════════

    async def _execute_lock(self, ctx: UnifiedContext, channel: Optional[discord.TextChannel] = None) -> None:
        target_ch = channel or (ctx.channel if isinstance(ctx.channel, discord.TextChannel) else None)
        if not ctx.guild or not target_ch:
            await ctx.send_error("Error", "Must be run in a text channel.")
            return

        author = ctx.author if isinstance(ctx.author, discord.Member) else None
        if not author or (not author.guild_permissions.manage_channels and author.id != ctx.guild.owner_id):
            await ctx.send_error("Access Denied", "You need the **Manage Channels** permission.")
            return

        bot_member = ctx.guild.me
        if not bot_member.guild_permissions.manage_channels:
            await ctx.send_error("Missing Permission", "I need the **Manage Channels** permission.")
            return

        try:
            await target_ch.set_permissions(ctx.guild.default_role, send_messages=False, reason=f"Channel Lock by {author}")
            embed = EmbedBuilder.success(
                title="🔒 Channel Locked",
                description=f"{target_ch.mention} has been locked for `@everyone`.\nMembers cannot send messages until unlocked.",
            )
            await ctx.reply(embed=embed)
        except Exception as e:
            await ctx.send_error("Lock Failed", str(e))

    @commands.command(name="lock", help="Lock the current or target text channel.")
    @commands.has_permissions(manage_channels=True)
    async def lock_prefix(self, ctx: commands.Context, channel: Optional[discord.TextChannel] = None) -> None:
        await self._execute_lock(UnifiedContext.from_prefix(ctx), channel)

    @channels.command(name="lock", description="Lock text channel from member messages.")
    @app_commands.describe(channel="Target channel to lock")
    @app_commands.default_permissions(manage_channels=True)
    async def lock_slash(self, interaction: discord.Interaction, channel: Optional[discord.TextChannel] = None) -> None:
        await self._execute_lock(UnifiedContext.from_interaction(interaction), channel)

    async def _execute_unlock(self, ctx: UnifiedContext, channel: Optional[discord.TextChannel] = None) -> None:
        target_ch = channel or (ctx.channel if isinstance(ctx.channel, discord.TextChannel) else None)
        if not ctx.guild or not target_ch:
            await ctx.send_error("Error", "Must be run in a text channel.")
            return

        author = ctx.author if isinstance(ctx.author, discord.Member) else None
        if not author or (not author.guild_permissions.manage_channels and author.id != ctx.guild.owner_id):
            await ctx.send_error("Access Denied", "You need the **Manage Channels** permission.")
            return

        bot_member = ctx.guild.me
        if not bot_member.guild_permissions.manage_channels:
            await ctx.send_error("Missing Permission", "I need the **Manage Channels** permission.")
            return

        try:
            await target_ch.set_permissions(ctx.guild.default_role, send_messages=None, reason=f"Channel Unlock by {author}")
            embed = EmbedBuilder.success(
                title="🔓 Channel Unlocked",
                description=f"{target_ch.mention} has been unlocked for `@everyone`.",
            )
            await ctx.reply(embed=embed)
        except Exception as e:
            await ctx.send_error("Unlock Failed", str(e))

    @commands.command(name="unlock", help="Unlock a previously locked text channel.")
    @commands.has_permissions(manage_channels=True)
    async def unlock_prefix(self, ctx: commands.Context, channel: Optional[discord.TextChannel] = None) -> None:
        await self._execute_unlock(UnifiedContext.from_prefix(ctx), channel)

    @channels.command(name="unlock", description="Unlock a previously locked text channel.")
    @app_commands.describe(channel="Target channel to unlock")
    @app_commands.default_permissions(manage_channels=True)
    async def unlock_slash(self, interaction: discord.Interaction, channel: Optional[discord.TextChannel] = None) -> None:
        await self._execute_unlock(UnifiedContext.from_interaction(interaction), channel)

    # ═══════════════════════════════════════════════════════════════════════════
    #  7. SLOWMODE (PRESERVED)
    # ═══════════════════════════════════════════════════════════════════════════

    async def _execute_slowmode(self, ctx: UnifiedContext, seconds: int) -> None:
        """Shared logic for setting channel slowmode."""
        if not ctx.guild:
            await ctx.send_error("Server Only", "This command can only be used in a server.")
            return

        if not isinstance(ctx.channel, discord.TextChannel):
            await ctx.send_error("Error", "Slowmode can only be configured in text channels.")
            return

        if not (0 <= seconds <= 21600):
            await ctx.send_error("Invalid Range", "Slowmode duration must be between 0 and 21,600 seconds (6 hours).")
            return

        try:
            await ctx.channel.edit(slowmode_delay=seconds, reason=f"Slowmode updated by {ctx.author}")
            if seconds == 0:
                await ctx.send_success("Slowmode Disabled", f"Slowmode has been removed from {ctx.channel.mention}.")
            else:
                await ctx.send_success("Slowmode Configured", f"Slowmode in {ctx.channel.mention} is now set to **{seconds}s**.")
        except discord.Forbidden:
            await ctx.send_error("Permission Missing", "I do not have `Manage Channels` permission.")
        except Exception as err:
            await ctx.send_error("Operation Failed", str(err))

    @commands.command(name="slowmode", aliases=["sm"], help="Set the current channel's message slowmode in seconds.")
    @commands.has_permissions(manage_channels=True)
    async def slowmode_prefix(self, ctx: commands.Context, seconds: int) -> None:
        await self._execute_slowmode(UnifiedContext.from_prefix(ctx), seconds)

    @messages.command(name="slowmode", description="Set text channel slowmode in seconds.")
    @app_commands.describe(seconds="Slowmode duration in seconds (0 to 21,600)")
    @app_commands.default_permissions(manage_channels=True)
    async def slowmode_slash(self, interaction: discord.Interaction, seconds: int) -> None:
        await self._execute_slowmode(UnifiedContext.from_interaction(interaction), seconds)

    # ─── SOFTBAN ────────────────────────────────────────────────────────────

    async def _execute_softban(
        self, ctx: UnifiedContext, target: discord.Member, reason: str, delete_days: int = 1
    ) -> None:
        if not ctx.guild:
            return
        author = ctx.author
        err = self._check_hierarchy(author, ctx.guild.me, target)
        if err:
            await ctx.send_error("Action Denied", err)
            return
        days = max(1, min(7, delete_days))
        try:
            await target.ban(reason=f"Softban by {author}: {reason}", delete_message_days=days)
            await ctx.guild.unban(target, reason=f"Softban release by {author}: {reason}")
            self._dispatch_audit(ctx.guild, "ban", "Member Softbanned", f"Member: {target.mention}\nDeleted message days: {days}\nReason: {reason}", author, target, 0xF97316)
            if self.bot.moderation_repo:
                await self.bot.moderation_repo.add_case(ModerationLog(
                    guild_id=ctx.guild.id,
                    case_id=0,
                    user_id=target.id,
                    moderator_id=author.id,
                    action="SOFTBAN",
                    reason=reason,
                ))
            await ctx.send_success(
                f"{KrovexEmoji.MODERATION} Member Softbanned",
                f"**{target}** (`{target.id}`) was softbanned (purged {days}d of messages) and unbanned.\n• **Reason:** {reason}",
            )
        except Exception as exc:
            await ctx.send_error("Softban Failed", str(exc))

    @commands.command(name="softban", help="Ban and immediately unban a member to purge their recent messages.")
    @commands.has_permissions(ban_members=True)
    async def softban_prefix(self, ctx: commands.Context, member: discord.Member, *, reason: str = "No reason provided") -> None:
        await self._execute_softban(UnifiedContext.from_prefix(ctx), member, reason)

    @sanctions.command(name="softban", description="Ban and unban a member to purge their recent messages.")
    @app_commands.describe(member="Member to softban", reason="Reason for softban", delete_days="Days of messages to delete (1-7)")
    @app_commands.default_permissions(ban_members=True)
    async def softban_slash(
        self, interaction: discord.Interaction, member: discord.Member, reason: str = "No reason provided", delete_days: int = 1
    ) -> None:
        await self._execute_softban(UnifiedContext.from_interaction(interaction), member, reason, delete_days)

    # ─── CASE / MODHISTORY / MODSTATS ──────────────────────────────────────

    async def _execute_case(self, ctx: UnifiedContext, case_id: int) -> None:
        if not ctx.guild or not getattr(self.bot, "db", None):
            return
        row = await self.bot.db.fetchone(
            "SELECT * FROM moderation_logs WHERE guild_id = ? AND case_id = ?",
            (ctx.guild.id, case_id),
        )
        if not row:
            await ctx.send_error("Case Not Found", f"No moderation case `#{case_id}` found in this server.")
            return
        embed = EmbedBuilder.info(
            title=f"{KrovexEmoji.MODERATION} Case #{row['case_id']} • {row['action']}",
            description=(
                f"• **Target:** <@{row['user_id']}> (`{row['user_id']}`)\n"
                f"• **Moderator:** <@{row['moderator_id']}> (`{row['moderator_id']}`)\n"
                f"• **Reason:** {row['reason']}\n"
                f"• **Timestamp:** {row['created_at']}"
            ),
        )
        await ctx.reply(embed=embed)

    @commands.command(name="case", help="Inspect a moderation case by ID.")
    @commands.has_permissions(manage_messages=True)
    async def case_prefix(self, ctx: commands.Context, case_id: int) -> None:
        await self._execute_case(UnifiedContext.from_prefix(ctx), case_id)

    @cases.command(name="case", description="Inspect a moderation case by ID.")
    @app_commands.describe(case_id="Moderation case ID")
    @app_commands.default_permissions(manage_messages=True)
    async def case_slash(self, interaction: discord.Interaction, case_id: int) -> None:
        await self._execute_case(UnifiedContext.from_interaction(interaction), case_id)

    async def _execute_modhistory(self, ctx: UnifiedContext, target: discord.Member) -> None:
        if not ctx.guild or not getattr(self.bot, "db", None):
            return
        rows = await self.bot.db.fetchall(
            "SELECT case_id, action, reason, moderator_id, created_at FROM moderation_logs WHERE guild_id = ? AND user_id = ? ORDER BY case_id DESC LIMIT 10",
            (ctx.guild.id, target.id),
        )
        if not rows:
            await ctx.send_info("Clean History", f"{target.mention} has no recorded moderation cases.")
            return
        lines = [
            f"`#{r['case_id']}` **{r['action']}** — {r['reason']} (by <@{r['moderator_id']}>)"
            for r in rows
        ]
        embed = EmbedBuilder.info(
            title=f"{KrovexEmoji.MODERATION} Moderation History • {target}",
            description="\n".join(lines),
        )
        await ctx.reply(embed=embed)

    @commands.command(name="modhistory", help="View recent moderation cases for a member.")
    @commands.has_permissions(manage_messages=True)
    async def modhistory_prefix(self, ctx: commands.Context, member: discord.Member) -> None:
        await self._execute_modhistory(UnifiedContext.from_prefix(ctx), member)

    @cases.command(name="modhistory", description="View recent moderation cases for a member.")
    @app_commands.describe(member="Target member")
    @app_commands.default_permissions(manage_messages=True)
    async def modhistory_slash(self, interaction: discord.Interaction, member: discord.Member) -> None:
        await self._execute_modhistory(UnifiedContext.from_interaction(interaction), member)

    async def _execute_modstats(self, ctx: UnifiedContext, moderator: Optional[discord.Member] = None) -> None:
        if not ctx.guild or not getattr(self.bot, "db", None):
            return
        mod = moderator or ctx.author
        rows = await self.bot.db.fetchall(
            "SELECT action, COUNT(*) as cnt FROM moderation_logs WHERE guild_id = ? AND moderator_id = ? GROUP BY action",
            (ctx.guild.id, mod.id),
        )
        if not rows:
            await ctx.send_info("Moderator Stats", f"{mod.mention} has 0 logged moderation actions in this server.")
            return
        summary = "\n".join(f"• **{r['action']}:** `{r['cnt']}`" for r in rows)
        embed = EmbedBuilder.info(
            title=f"{KrovexEmoji.MODERATION} Moderator Statistics • {mod}",
            description=summary,
        )
        await ctx.reply(embed=embed)

    # ─── TEMPBAN ────────────────────────────────────────────────────────────

    async def _execute_tempban(
        self, ctx: UnifiedContext, target: discord.Member, minutes: int, reason: str = "No reason provided"
    ) -> None:
        if not ctx.guild:
            return
        if minutes < 1 or minutes > 43200:
            await ctx.send_error("Invalid Duration", "Tempban duration must be between `1` and `43,200` minutes (30 days).")
            return
        author = ctx.author
        err = self._check_hierarchy(author, ctx.guild.me, target)
        if err:
            await ctx.send_error("Action Denied", err)
            return
        expires_at = (datetime.now(timezone.utc) + timedelta(minutes=minutes)).isoformat()
        try:
            await target.ban(reason=f"Tempban ({minutes}m) by {author}: {reason}", delete_message_days=0)
            self._dispatch_audit(ctx.guild, "ban", "Member Temporarily Banned", f"Member ID: {target.id}\nDuration: {minutes} minutes\nReason: {reason}", author, target, 0xF97316)
            db = getattr(self.bot, "db", None)
            if db is not None:
                await db.execute(
                    "INSERT INTO moderation_logs (guild_id, user_id, moderator_id, action, reason, duration_seconds, expires_at, active) VALUES (?, ?, ?, 'TEMPBAN', ?, ?, ?, 1)",
                    (ctx.guild.id, target.id, author.id, reason, minutes * 60, expires_at),
                )
            await ctx.send_success(
                f"{KrovexEmoji.MODERATION} Member Temporarily Banned",
                f"**{target}** (`{target.id}`) banned for **{minutes}m**.\n• **Reason:** {reason}\n• **Expires:** `{expires_at}`",
            )
        except Exception as exc:
            await ctx.send_error("Tempban Failed", str(exc))

    @commands.command(name="tempban", help="Temporarily ban a member for N minutes.")
    @commands.has_permissions(ban_members=True)
    async def tempban_prefix(
        self, ctx: commands.Context, member: discord.Member, minutes: int, *, reason: str = "No reason provided"
    ) -> None:
        await self._execute_tempban(UnifiedContext.from_prefix(ctx), member, minutes, reason)

    @sanctions.command(name="tempban", description="Temporarily ban a member for a duration in minutes.")
    @app_commands.describe(member="Member to tempban", minutes="Duration in minutes (1-43200)", reason="Reason")
    @app_commands.default_permissions(ban_members=True)
    async def tempban_slash(
        self, interaction: discord.Interaction, member: discord.Member, minutes: int, reason: str = "No reason provided"
    ) -> None:
        await self._execute_tempban(UnifiedContext.from_interaction(interaction), member, minutes, reason)


# ════════════════════════════════════════════════════════════════════════════
#  8. MEMBER NOTES
# ═══════════════════════════════════════════════════════════════════════════

    async def _execute_note(self, ctx: UnifiedContext, target: discord.Member, note: str) -> None:
        """Add a private moderation note to a member's record."""
        if not ctx.guild:
            await ctx.send_error("Server Only", "This command can only be used in a server.")
            return

        author = ctx.author if isinstance(ctx.author, discord.Member) else None
        if not author or (not author.guild_permissions.manage_messages and author.id != ctx.guild.owner_id):
            await ctx.send_error("Access Denied", "You need the **Manage Messages** permission.")
            return

        if not self.bot.moderation_repo:
            await ctx.send_error("Unavailable", "Moderation database service is offline.")
            return

        try:
            # Store note in moderation_logs with action="NOTE"
            case_id = await self.bot.moderation_repo.add_case(ModerationLog(
                guild_id=ctx.guild.id,
                case_id=0,
                user_id=target.id,
                moderator_id=author.id,
                action="NOTE",
                reason=note,
            ))
            self._dispatch_audit(ctx.guild, "note", "Moderation Note Added", f"Member: {target.mention}\nNote: {note}", author, target, 0x3B82F6)
            await ctx.send_success(
                f"{KrovexEmoji.INFO} Note Added",
                f"Private note added for **{target}**.\n• **Note ID:** `#{case_id}`\n• **Content:** {note}",
            )
        except Exception as e:
            await ctx.send_error("Note Failed", str(e))

    @commands.command(name="note", help="Add a private moderation note to a member.")
    @commands.has_permissions(manage_messages=True)
    async def note_prefix(self, ctx: commands.Context, member: discord.Member, *, note: str) -> None:
        await self._execute_note(UnifiedContext.from_prefix(ctx), member, note)

    @cases.command(name="note", description="Add a private moderation note to a member.")
    @app_commands.describe(member="Target member", note="Note content")
    @app_commands.default_permissions(manage_messages=True)
    async def note_slash(self, interaction: discord.Interaction, member: discord.Member, note: str) -> None:
        await self._execute_note(UnifiedContext.from_interaction(interaction), member, note)

    async def _execute_notes(self, ctx: UnifiedContext, target: discord.Member) -> None:
        """View all moderation notes for a member."""
        if not ctx.guild:
            await ctx.send_error("Server Only", "This command can only be used in a server.")
            return

        if not self.bot.moderation_repo:
            await ctx.send_error("Unavailable", "Moderation database service is offline.")
            return

        # Fetch notes from moderation_logs where action="NOTE"
        rows = await self.bot.db.fetchall(
            "SELECT case_id, moderator_id, reason, created_at FROM moderation_logs WHERE guild_id = ? AND user_id = ? AND action = 'NOTE' ORDER BY case_id DESC",
            (ctx.guild.id, target.id),
        )
        if not rows:
            await ctx.send_info("No Notes", f"{target.mention} has no moderation notes.")
            return

        lines = []
        for r in rows[:20]:
            mod = ctx.guild.get_member(r["moderator_id"])
            mod_name = mod.display_name if mod else f"ID {r['moderator_id']}"
            lines.append(f"• **Note #{r['case_id']}** by {mod_name}: *{r['reason']}* ({r['created_at'][:10]})")

        embed = EmbedBuilder.info(
            title=f"📝 Moderation Notes • {target} [{len(rows)}]",
            description="\n".join(lines),
        )
        await ctx.reply(embed=embed)

    @commands.command(name="notes", help="View all moderation notes for a member.")
    @commands.has_permissions(manage_messages=True)
    async def notes_prefix(self, ctx: commands.Context, member: discord.Member) -> None:
        await self._execute_notes(UnifiedContext.from_prefix(ctx), member)

    @cases.command(name="notes", description="View all moderation notes for a member.")
    @app_commands.describe(member="Target member")
    @app_commands.default_permissions(manage_messages=True)
    async def notes_slash(self, interaction: discord.Interaction, member: discord.Member) -> None:
        await self._execute_notes(UnifiedContext.from_interaction(interaction), member)

    # ═══════════════════════════════════════════════════════════════════════════
    #  9. CASE EDITING & CLOSURE
    # ══════════════════════════════════════════════════════════════════════════

    async def _execute_case_edit(self, ctx: UnifiedContext, case_id: int, reason: Optional[str] = None, status: Optional[str] = None) -> None:
        """Edit an existing moderation case (reason, status)."""
        if not ctx.guild:
            await ctx.send_error("Server Only", "This command can only be used in a server.")
            return

        author = ctx.author if isinstance(ctx.author, discord.Member) else None
        if not author or (not author.guild_permissions.manage_messages and author.id != ctx.guild.owner_id):
            await ctx.send_error("Access Denied", "You need the **Manage Messages** permission.")
            return

        if not self.bot.moderation_repo:
            await ctx.send_error("Unavailable", "Moderation database service is offline.")
            return

        # Fetch existing case
        row = await self.bot.db.fetchone(
            "SELECT * FROM moderation_logs WHERE guild_id = ? AND case_id = ?",
            (ctx.guild.id, case_id),
        )
        if not row:
            await ctx.send_error("Case Not Found", f"No moderation case `#{case_id}` found in this server.")
            return

        updates = []
        params = []
        if reason is not None:
            updates.append("reason = ?")
            params.append(reason)
        if status is not None:
            valid_statuses = ["active", "resolved", "reversed", "appealed"]
            if status not in valid_statuses:
                await ctx.send_error("Invalid Status", f"Status must be one of: {', '.join(valid_statuses)}")
                return
            updates.append("status = ?")
            params.append(status)
            if status in ("resolved", "reversed"):
                updates.append("active = 0")

        if not updates:
            await ctx.send_error("No Changes", "Provide at least one field to update (reason or status).")
            return

        params.extend([ctx.guild.id, case_id])
        await self.bot.db.execute(
            f"UPDATE moderation_logs SET {', '.join(updates)} WHERE guild_id = ? AND case_id = ?",
            tuple(params),
        )

        self._dispatch_audit(ctx.guild, "case_edit", "Moderation Case Updated", f"Case: #{case_id}\nUpdated by: {author.mention}", author, None, 0xF59E0B)
        await ctx.send_success(
            f"{KrovexEmoji.SUCCESS} Case Updated",
            f"Moderation case `#{case_id}` has been updated.",
        )

    @commands.command(name="caseedit", help="Edit a moderation case (reason, status).")
    @commands.has_permissions(manage_messages=True)
    async def caseedit_prefix(self, ctx: commands.Context, case_id: int, *, reason: Optional[str] = None, status: Optional[str] = None) -> None:
        await self._execute_case_edit(UnifiedContext.from_prefix(ctx), case_id, reason, status)

    @cases.command(name="caseedit", description="Edit a moderation case (reason, status).")
    @app_commands.describe(case_id="Case ID", reason="New reason", status="New status (active, resolved, reversed, appealed)")
    @app_commands.default_permissions(manage_messages=True)
    async def caseedit_slash(self, interaction: discord.Interaction, case_id: int, reason: Optional[str] = None, status: Optional[str] = None) -> None:
        await self._execute_case_edit(UnifiedContext.from_interaction(interaction), case_id, reason, status)

    async def _execute_case_close(self, ctx: UnifiedContext, case_id: int, resolution: str) -> None:
        """Close a moderation case with a resolution note."""
        if not ctx.guild:
            await ctx.send_error("Server Only", "This command can only be used in a server.")
            return

        author = ctx.author if isinstance(ctx.author, discord.Member) else None
        if not author or (not author.guild_permissions.manage_messages and author.id != ctx.guild.owner_id):
            await ctx.send_error("Access Denied", "You need the **Manage Messages** permission.")
            return

        if not self.bot.moderation_repo:
            await ctx.send_error("Unavailable", "Moderation database service is offline.")
            return

        row = await self.bot.db.fetchone(
            "SELECT * FROM moderation_logs WHERE guild_id = ? AND case_id = ?",
            (ctx.guild.id, case_id),
        )
        if not row:
            await ctx.send_error("Case Not Found", f"No moderation case `#{case_id}` found in this server.")
            return

        if row.get("status") == "resolved":
            await ctx.send_error("Already Closed", f"Case `#{case_id}` is already resolved.")
            return

        await self.bot.db.execute(
            "UPDATE moderation_logs SET status = 'resolved', active = 0, reversal_reason = ?, reversed_by = ? WHERE guild_id = ? AND case_id = ?",
            (resolution, author.id, ctx.guild.id, case_id),
        )

        self._dispatch_audit(ctx.guild, "case_close", "Moderation Case Closed", f"Case: #{case_id}\nResolution: {resolution}", author, None, 0x22C55E)
        await ctx.send_success(
            f"{KrovexEmoji.SUCCESS} Case Closed",
            f"Moderation case `#{case_id}` has been closed.\n• **Resolution:** {resolution}",
        )

    @commands.command(name="caseclose", help="Close a moderation case with a resolution.")
    @commands.has_permissions(manage_messages=True)
    async def caseclose_prefix(self, ctx: commands.Context, case_id: int, *, resolution: str) -> None:
        await self._execute_case_close(UnifiedContext.from_prefix(ctx), case_id, resolution)

    @cases.command(name="caseclose", description="Close a moderation case with a resolution.")
    @app_commands.describe(case_id="Case ID", resolution="Resolution note")
    @app_commands.default_permissions(manage_messages=True)
    async def caseclose_slash(self, interaction: discord.Interaction, case_id: int, resolution: str) -> None:
        await self._execute_case_close(UnifiedContext.from_interaction(interaction), case_id, resolution)

    # ═══════════════════════════════════════════════════════════════════════════
    #  10. BULK MODERATION
    # ═══════════════════════════════════════════════════════════════════════════

    async def _execute_bulk_action(self, ctx: UnifiedContext, action: str, targets: str, reason: str, minutes: int = 10) -> None:
        """Execute bulk moderation action on multiple members."""
        if not ctx.guild:
            await ctx.send_error("Server Only", "This command can only be used in a server.")
            return

        author = ctx.author if isinstance(ctx.author, discord.Member) else None
        if not author or (author.id != ctx.guild.owner_id and not author.guild_permissions.administrator):
            await ctx.send_error("Access Denied", "Bulk moderation requires **Administrator** permission.")
            return

        bot_member = ctx.guild.me
        required_perm = {
            "ban": "ban_members",
            "kick": "kick_members",
            "timeout": "moderate_members",
        }.get(action)
        if required_perm and not getattr(bot_member.guild_permissions, required_perm, False):
            perm_label = required_perm.replace("_", " ").title()
            await ctx.send_error("Missing Permission", f"I need the **{perm_label}** permission.")
            return

        # Parse targets (user IDs or mentions)
        target_ids = []
        for part in targets.split():
            clean = part.strip("<@!>")
            if clean.isdigit():
                target_ids.append(int(clean))

        if not target_ids:
            await ctx.send_error("No Targets", "Provide valid user IDs or mentions.")
            return

        if len(target_ids) > 50:
            await ctx.send_error("Too Many Targets", "Maximum 50 targets per bulk action.")
            return

        await ctx.defer()

        success_count = 0
        fail_count = 0
        failed = []

        for target_id in target_ids:
            target = ctx.guild.get_member(target_id)
            if not target:
                try:
                    target = await ctx.guild.fetch_member(target_id)
                except discord.NotFound:
                    fail_count += 1
                    failed.append(f"<@{target_id}> (not in server)")
                    continue

            # Check hierarchy
            err = self._check_hierarchy(author, bot_member, target)
            if err:
                fail_count += 1
                failed.append(f"{target.mention} ({err})")
                continue

            try:
                if action == "ban":
                    await ctx.guild.ban(target, reason=f"Bulk ban by {author}: {reason}")
                elif action == "kick":
                    await target.kick(reason=f"Bulk kick by {author}: {reason}")
                elif action == "timeout":
                    bounded_minutes = max(1, min(int(minutes), 40320))
                    until = datetime.now(timezone.utc) + timedelta(minutes=bounded_minutes)
                    await target.timeout(until, reason=f"Bulk timeout by {author}: {reason}")
                elif action == "warn":
                    if self.bot.moderation_repo:
                        await self.bot.moderation_repo.add_warning(ctx.guild.id, target.id, author.id, reason)
                else:
                    fail_count += 1
                    failed.append(f"{target.mention} (unknown action)")
                    continue

                success_count += 1
                self._dispatch_audit(ctx.guild, f"bulk_{action}", f"Bulk {action.title()}", f"Target: {target.mention}\nReason: {reason}", author, target, 0xEF4444)

                if self.bot.moderation_repo:
                    await self.bot.moderation_repo.add_case(ModerationLog(
                        guild_id=ctx.guild.id,
                        case_id=0,
                        user_id=target.id,
                        moderator_id=author.id,
                        action=action.upper(),
                        reason=f"[BULK] {reason}",
                    ))
            except Exception as e:
                fail_count += 1
                failed.append(f"{target.mention} ({type(e).__name__})")

        # Build result embed
        embed = EmbedBuilder.base(
            title=f"{KrovexEmoji.MODERATION} Bulk {action.title()} Complete",
            description=f"**Action:** {action.title()}\n**Reason:** {reason}\n**Successful:** {success_count}\n**Failed:** {fail_count}",
            color=0x22C55E if fail_count == 0 else 0xF59E0B,
        )
        if failed:
            embed.add_field(name="Failed Targets", value="\n".join(failed[:10]), inline=False)
        await ctx.reply(embed=embed)

    @commands.command(name="bulkban", help="Ban multiple members at once (Admin only).")
    @commands.has_permissions(administrator=True)
    async def bulkban_prefix(self, ctx: commands.Context, targets: str, *, reason: str = "Bulk moderation") -> None:
        await self._execute_bulk_action(UnifiedContext.from_prefix(ctx), "ban", targets, reason)

    @bulk.command(name="bulkban", description="Ban multiple members at once (Admin only).")
    @app_commands.describe(targets="Space-separated user IDs or mentions", reason="Reason for bulk ban")
    @app_commands.default_permissions(administrator=True)
    async def bulkban_slash(self, interaction: discord.Interaction, targets: str, reason: str = "Bulk moderation") -> None:
        await self._execute_bulk_action(UnifiedContext.from_interaction(interaction), "ban", targets, reason)

    @commands.command(name="bulkkick", help="Kick multiple members at once (Admin only).")
    @commands.has_permissions(administrator=True)
    async def bulkkick_prefix(self, ctx: commands.Context, targets: str, *, reason: str = "Bulk moderation") -> None:
        await self._execute_bulk_action(UnifiedContext.from_prefix(ctx), "kick", targets, reason)

    @bulk.command(name="bulkkick", description="Kick multiple members at once (Admin only).")
    @app_commands.describe(targets="Space-separated user IDs or mentions", reason="Reason for bulk kick")
    @app_commands.default_permissions(administrator=True)
    async def bulkkick_slash(self, interaction: discord.Interaction, targets: str, reason: str = "Bulk moderation") -> None:
        await self._execute_bulk_action(UnifiedContext.from_interaction(interaction), "kick", targets, reason)

    @commands.command(name="bulktimeout", help="Timeout multiple members at once (Admin only).")
    @commands.has_permissions(administrator=True)
    async def bulktimeout_prefix(self, ctx: commands.Context, targets: str, minutes: int = 10, *, reason: str = "Bulk moderation") -> None:
        await self._execute_bulk_action(UnifiedContext.from_prefix(ctx), "timeout", targets, reason, minutes=minutes)

    @bulk.command(name="bulktimeout", description="Timeout multiple members at once (Admin only).")
    @app_commands.describe(targets="Space-separated user IDs or mentions", minutes="Duration in minutes", reason="Reason for bulk timeout")
    @app_commands.default_permissions(administrator=True)
    async def bulktimeout_slash(self, interaction: discord.Interaction, targets: str, minutes: int = 10, reason: str = "Bulk moderation") -> None:
        await self._execute_bulk_action(UnifiedContext.from_interaction(interaction), "timeout", targets, reason, minutes=minutes)

    @commands.command(name="bulkwarn", help="Warn multiple members at once (Admin only).")
    @commands.has_permissions(administrator=True)
    async def bulkwarn_prefix(self, ctx: commands.Context, targets: str, *, reason: str = "Bulk moderation") -> None:
        await self._execute_bulk_action(UnifiedContext.from_prefix(ctx), "warn", targets, reason)

    @bulk.command(name="bulkwarn", description="Warn multiple members at once (Admin only).")
    @app_commands.describe(targets="Space-separated user IDs or mentions", reason="Reason for bulk warn")
    @app_commands.default_permissions(administrator=True)
    async def bulkwarn_slash(self, interaction: discord.Interaction, targets: str, reason: str = "Bulk moderation") -> None:
        await self._execute_bulk_action(UnifiedContext.from_interaction(interaction), "warn", targets, reason)

    # ════════════════════════════════════════════════════════════════════════════
    #  11. NICKNAME MANAGEMENT
    # ═══════════════════════════════════════════════════════════════════════════

    async def _execute_nick(self, ctx: UnifiedContext, target: discord.Member, nickname: Optional[str] = None) -> None:
        """Set or reset a member's nickname."""
        if not ctx.guild:
            await ctx.send_error("Server Only", "This command can only be used in a server.")
            return

        author = ctx.author if isinstance(ctx.author, discord.Member) else None
        if not author or (not author.guild_permissions.manage_nicknames and author.id != ctx.guild.owner_id):
            await ctx.send_error("Access Denied", "You need the **Manage Nicknames** permission.")
            return

        bot_member = ctx.guild.me
        if not bot_member.guild_permissions.manage_nicknames:
            await ctx.send_error("Missing Permission", "I need the **Manage Nicknames** permission.")
            return

        err = self._check_hierarchy(author, bot_member, target)
        if err:
            await ctx.send_error("Hierarchy Error", err)
            return

        try:
            old_nick = target.nick
            await target.edit(nick=nickname, reason=f"Nickname changed by {author}")
            action = "reset" if nickname is None else "changed"
            embed = EmbedBuilder.success(
                title=f"{KrovexEmoji.SUCCESS} Nickname {action.title()}",
                description=f"**{target}**'s nickname has been {action}.\n"
                            f"• **Old:** {old_nick or '*(none)*'}\n"
                            f"• **New:** {nickname or '*(reset)*'}\n"
                            f"• **Moderator:** {author.mention}",
            )
            await ctx.reply(embed=embed)
        except Exception as e:
            await ctx.send_error("Nickname Change Failed", str(e))

    @commands.command(name="nick", aliases=["nickname"], help="Set or reset a member's nickname.")
    @commands.has_permissions(manage_nicknames=True)
    async def nick_prefix(self, ctx: commands.Context, member: discord.Member, *, nickname: Optional[str] = None) -> None:
        await self._execute_nick(UnifiedContext.from_prefix(ctx), member, nickname)

    @mod.command(name="nick", description="Set or reset a member's nickname.")
    @app_commands.describe(member="Target member", nickname="New nickname (leave empty to reset)")
    @app_commands.default_permissions(manage_nicknames=True)
    async def nick_slash(self, interaction: discord.Interaction, member: discord.Member, nickname: Optional[str] = None) -> None:
        await self._execute_nick(UnifiedContext.from_interaction(interaction), member, nickname)

    # ═══════════════════════════════════════════════════════════════════════════
    #  12. ENHANCED MODERATOR STATISTICS
    # ═══════════════════════════════════════════════════════════════════════════

    async def _execute_modstats_detailed(self, ctx: UnifiedContext, moderator: Optional[discord.Member] = None, days: int = 30) -> None:
        """View detailed moderator statistics with time range."""
        if not ctx.guild or not getattr(self.bot, "db", None):
            return

        mod = moderator or ctx.author
        since = datetime.now(timezone.utc) - timedelta(days=days)

        rows = await self.bot.db.fetchall(
            "SELECT action, COUNT(*) as cnt FROM moderation_logs WHERE guild_id = ? AND moderator_id = ? AND created_at >= ? GROUP BY action",
            (ctx.guild.id, mod.id, since.isoformat()),
        )
        if not rows:
            await ctx.send_info("Moderator Stats", f"{mod.mention} has 0 logged moderation actions in the last {days} days.")
            return

        summary = "\n".join(f"• **{r['action']}:** `{r['cnt']}`" for r in rows)
        total = sum(r['cnt'] for r in rows)

        embed = EmbedBuilder.info(
            title=f"{KrovexEmoji.MODERATION} Moderator Statistics • {mod} (Last {days}d)",
            description=f"**Total Actions:** `{total}`\n\n{summary}",
        )
        await ctx.reply(embed=embed)

    @commands.command(name="modstats", help="View moderation action statistics for a moderator.")
    @commands.has_permissions(manage_messages=True)
    async def modstats_prefix(self, ctx: commands.Context, moderator: Optional[discord.Member] = None, days: int = 30) -> None:
        await self._execute_modstats_detailed(UnifiedContext.from_prefix(ctx), moderator, days)

    @cases.command(name="modstats", description="View moderation action statistics for a moderator.")
    @app_commands.describe(moderator="Moderator to inspect (defaults to you)", days="Time range in days (default 30)")
    @app_commands.default_permissions(manage_messages=True)
    async def modstats_slash(self, interaction: discord.Interaction, moderator: Optional[discord.Member] = None, days: int = 30) -> None:
        await self._execute_modstats_detailed(UnifiedContext.from_interaction(interaction), moderator, days)


async def setup(bot: DeathBot) -> None:
    """Setup hook to register cog."""
    await bot.add_cog(Moderation(bot))
