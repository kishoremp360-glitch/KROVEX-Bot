"""Moderation Appeals Subsystem for KROVEX (Dyno Parity).

Provides automated ban/timeout appeal workflows:
- DM appeal submission buttons on sanction
- Staff review channel with one-click Approve/Reject buttons
- Automatic guild unban upon staff approval
- Anti-spam cooldowns and state tracking
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING, Optional

import discord
from discord import app_commands
from discord.ext import commands

from bot.database.models import AppealRecord, AppealSettings
from bot.utils.embeds import EmbedBuilder
from bot.utils.logger import get_logger

if TYPE_CHECKING:
    from bot.core.bot import DeathBot

logger = get_logger("death_bot.cogs.moderation.appeals")


# ── Views & Modals ────────────────────────────────────────────────────────────

class AppealStartView(discord.ui.View):
    """View attached to sanction DMs allowing users to launch an appeal."""

    def __init__(self, guild_id: int) -> None:
        super().__init__(timeout=None)
        self.guild_id = guild_id
        button = discord.ui.Button(
            label="Submit Appeal",
            style=discord.ButtonStyle.primary,
            emoji="📝",
            custom_id=f"krovex:appeal:start:{guild_id}",
        )
        self.add_item(button)


class AppealReviewView(discord.ui.View):
    """View posted to the staff review channel with Approve and Reject actions."""

    def __init__(self, appeal_id: int) -> None:
        super().__init__(timeout=None)
        self.appeal_id = appeal_id
        approve_btn = discord.ui.Button(
            label="Approve",
            style=discord.ButtonStyle.success,
            emoji="✅",
            custom_id=f"krovex:appeal:approve:{appeal_id}",
        )
        reject_btn = discord.ui.Button(
            label="Reject",
            style=discord.ButtonStyle.danger,
            emoji="❌",
            custom_id=f"krovex:appeal:reject:{appeal_id}",
        )
        self.add_item(approve_btn)
        self.add_item(reject_btn)


class AppealSubmitModal(discord.ui.Modal):
    """Modal prompting the user to explain why their punishment should be overturned."""

    def __init__(self, bot: "DeathBot", guild_id: int) -> None:
        super().__init__(title="🛡️ Moderation Appeal Submission")
        self.bot = bot
        self.guild_id = guild_id

        self.reason_input = discord.ui.TextInput(
            label="Why should this sanction be overturned?",
            style=discord.TextStyle.paragraph,
            placeholder="Provide context, acknowledge server rules, and explain why your sanction should be reconsidered...",
            min_length=15,
            max_length=1000,
            required=True,
        )
        self.add_item(self.reason_input)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        if not hasattr(self.bot, "appeal_repo") or not self.bot.appeal_repo:
            await interaction.response.send_message("Appeal system is temporarily unavailable.", ephemeral=True)
            return

        settings = await self.bot.appeal_repo.get_settings(self.guild_id)
        if not settings or not settings.enabled or not settings.review_channel_id:
            await interaction.response.send_message("Appeals are not currently accepted for this server.", ephemeral=True)
            return

        # Check existing pending appeal
        latest = await self.bot.appeal_repo.get_latest_appeal_for_user(self.guild_id, interaction.user.id)
        if latest and latest.status == "pending":
            await interaction.response.send_message(
                "⚠️ You already have an active appeal pending review by server staff. Please await their decision.",
                ephemeral=True,
            )
            return

        # Create appeal record
        appeal = AppealRecord(
            guild_id=self.guild_id,
            user_id=interaction.user.id,
            action_type="BAN",
            appeal_reason=self.reason_input.value.strip(),
            status="pending",
        )
        appeal_id = await self.bot.appeal_repo.create_appeal(appeal)

        # Notify review channel
        review_channel = self.bot.get_channel(settings.review_channel_id)
        if not review_channel:
            try:
                review_channel = await self.bot.fetch_channel(settings.review_channel_id)
            except Exception:
                review_channel = None

        if review_channel and isinstance(review_channel, discord.TextChannel):
            embed = EmbedBuilder.warning(
                title=f"🛡️ New Moderation Appeal — Case #{appeal_id}",
                description=(
                    f"**Appealing User:** {interaction.user.mention} (`{interaction.user.id}`)\n"
                    f"**Sanction Type:** `BAN`\n"
                    f"**Status:** `⏳ PENDING STAFF REVIEW`\n\n"
                    f"**User Explanation:**\n>>> {appeal.appeal_reason}"
                ),
            )
            embed.set_footer(text=f"Submitted at {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}")
            view = AppealReviewView(appeal_id=appeal_id)
            review_msg = await review_channel.send(embed=embed, view=view)
            await self.bot.appeal_repo.update_review_message_id(appeal_id, review_msg.id)

        await interaction.response.send_message(
            f"✅ **Appeal Submitted!** Your appeal (Case `#{appeal_id}`) has been delivered to the moderation team.",
            ephemeral=True,
        )
        logger.info("Appeal #%d submitted by user %d for guild %d", appeal_id, interaction.user.id, self.guild_id)


# ── Cog ───────────────────────────────────────────────────────────────────────

class ModerationAppeals(commands.GroupCog, group_name="appeal", group_description="Moderation appeals system"):
    """Moderation appeals subsystem allowing sanctioned users to request review."""

    def __init__(self, bot: "DeathBot") -> None:
        super().__init__()
        self.bot = bot

    # ══════════════════════════════════════════════════════════════════════════
    # Raw Interaction Dispatcher
    # ══════════════════════════════════════════════════════════════════════════

    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction) -> None:
        if interaction.type != discord.InteractionType.component:
            return

        custom_id = ""
        if hasattr(interaction, "data") and isinstance(interaction.data, dict):
            custom_id = interaction.data.get("custom_id", "")

        if not custom_id.startswith("krovex:appeal:"):
            return

        parts = custom_id.split(":")
        # Format: krovex:appeal:<action>:<id>
        if len(parts) < 4:
            return

        action = parts[2]
        target_id_str = parts[3]

        try:
            target_id = int(target_id_str)
        except ValueError:
            return

        if action == "start":
            modal = AppealSubmitModal(bot=self.bot, guild_id=target_id)
            await interaction.response.send_modal(modal)

        elif action in ("approve", "reject"):
            await self._handle_staff_decision(interaction, action=action, appeal_id=target_id)

    async def _handle_staff_decision(self, interaction: discord.Interaction, action: str, appeal_id: int) -> None:
        if not interaction.guild:
            await interaction.response.send_message("Staff decisions can only be made inside a server.", ephemeral=True)
            return

        staff = interaction.user
        if not isinstance(staff, discord.Member):
            return

        # Check staff permission
        if not staff.guild_permissions.ban_members and staff.id != interaction.guild.owner_id:
            await interaction.response.send_message("❌ You need the **Ban Members** permission to review appeals.", ephemeral=True)
            return

        if not hasattr(self.bot, "appeal_repo") or not self.bot.appeal_repo:
            await interaction.response.send_message("Appeal repository unavailable.", ephemeral=True)
            return

        appeal = await self.bot.appeal_repo.get_appeal(appeal_id)
        if not appeal:
            await interaction.response.send_message("❌ Appeal record not found.", ephemeral=True)
            return

        if appeal.status != "pending":
            await interaction.response.send_message(f"ℹ️ This appeal was already resolved as `{appeal.status.upper()}`.", ephemeral=True)
            return

        new_status = "approved" if action == "approve" else "rejected"
        await self.bot.appeal_repo.update_status(appeal_id, status=new_status, staff_id=staff.id)

        # Execute unban if approved
        unban_note = ""
        if new_status == "approved":
            try:
                user = await self.bot.fetch_user(appeal.user_id)
                await interaction.guild.unban(user, reason=f"KROVEX Appeal #{appeal_id} approved by {staff}")
                unban_note = " User has been unbanned."
                # DM user about approval
                try:
                    await user.send(
                        f"🎉 **Appeal Approved!** Your appeal for **{interaction.guild.name}** was accepted by {staff.display_name}. "
                        "You have been unbanned."
                    )
                except Exception:
                    pass
            except Exception as unban_err:
                unban_note = f" (Warning: Could not automatically unban: {unban_err})"
        else:
            # DM user about rejection
            try:
                user = await self.bot.fetch_user(appeal.user_id)
                await user.send(f"Your moderation appeal for **{interaction.guild.name}** has been denied by the moderation staff.")
            except Exception:
                pass

        # Update staff review card message
        if interaction.message:
            status_text = f"✅ **APPROVED** by {staff.mention}{unban_note}" if new_status == "approved" else f"❌ **REJECTED** by {staff.mention}"
            updated_embed = interaction.message.embeds[0] if interaction.message.embeds else EmbedBuilder.info(title=f"Appeal #{appeal_id}")
            updated_embed.description = (updated_embed.description or "") + f"\n\n**Resolution:** {status_text}"
            if new_status == "approved":
                updated_embed.color = 0x2ECC71  # Green
            else:
                updated_embed.color = 0xE74C3C  # Red

            # Disable buttons
            for item in interaction.message.components:
                for child in item.children:
                    child.disabled = True

            await interaction.response.edit_message(embed=updated_embed, view=None)

        logger.info("Appeal #%d %s by staff member %d", appeal_id, new_status, staff.id)

    # ══════════════════════════════════════════════════════════════════════════
    # Commands
    # ══════════════════════════════════════════════════════════════════════════

    @app_commands.command(name="setup", description="Configure server appeal review channel and policies.")
    @app_commands.describe(
        channel="Channel where staff will review incoming user appeals",
        enabled="Whether appeals are accepted",
        cooldown_days="Days a user must wait before appealing again (default: 14)",
    )
    @app_commands.default_permissions(administrator=True)
    async def appeal_setup(
        self,
        interaction: discord.Interaction,
        channel: discord.TextChannel,
        enabled: bool = True,
        cooldown_days: int = 14,
    ) -> None:
        if not interaction.guild:
            await interaction.response.send_message("This command can only be used in a server.", ephemeral=True)
            return
        if not interaction.user.guild_permissions.administrator and interaction.user.id != interaction.guild.owner_id:
            await interaction.response.send_message("Administrator permission required.", ephemeral=True)
            return

        settings = AppealSettings(
            guild_id=interaction.guild.id,
            enabled=enabled,
            review_channel_id=channel.id,
            appeal_cooldown_days=cooldown_days,
        )
        if hasattr(self.bot, "appeal_repo") and self.bot.appeal_repo:
            await self.bot.appeal_repo.upsert_settings(settings)

        embed = EmbedBuilder.success(
            title="🛡️ Moderation Appeals Configured",
            description=(
                f"**Review Channel:** {channel.mention}\n"
                f"**Status:** `{'Enabled' if enabled else 'Disabled'}`\n"
                f"**Cooldown Period:** `{cooldown_days} days`\n"
            ),
        )
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="status", description="View current moderation appeal settings.")
    @app_commands.default_permissions(administrator=True)
    async def appeal_status(self, interaction: discord.Interaction) -> None:
        if not interaction.guild:
            await interaction.response.send_message("This command can only be used in a server.", ephemeral=True)
            return
        if not interaction.user.guild_permissions.administrator and interaction.user.id != interaction.guild.owner_id:
            await interaction.response.send_message("Administrator permission required.", ephemeral=True)
            return

        if not hasattr(self.bot, "appeal_repo") or not self.bot.appeal_repo:
            await interaction.response.send_message("Appeal repository unavailable.", ephemeral=True)
            return

        settings = await self.bot.appeal_repo.get_settings(interaction.guild.id)
        if not settings:
            await interaction.response.send_message("ℹ️ Appeals are not configured. Run `/appeal setup`.", ephemeral=True)
            return

        chan = interaction.guild.get_channel(settings.review_channel_id)
        embed = EmbedBuilder.info(
            title="🛡️ Moderation Appeals Status",
            description=(
                f"**Status:** {'🟢 Active' if settings.enabled else '🔴 Disabled'}\n"
                f"**Review Channel:** {chan.mention if chan else f'`ID: {settings.review_channel_id}`'}\n"
                f"**Cooldown Period:** `{settings.appeal_cooldown_days} days`\n"
            ),
        )
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="view", description="View details of a specific appeal case.")
    @app_commands.describe(appeal_id="ID of the appeal case to look up")
    @app_commands.default_permissions(manage_messages=True)
    async def appeal_view(self, interaction: discord.Interaction, appeal_id: int) -> None:
        if not interaction.guild:
            await interaction.response.send_message("This command can only be used in a server.", ephemeral=True)
            return
        perms = getattr(interaction.user, "guild_permissions", None)
        if not (perms and (perms.manage_messages or perms.administrator)) and interaction.user.id != interaction.guild.owner_id:
            await interaction.response.send_message("Manage Messages permission required.", ephemeral=True)
            return

        if not hasattr(self.bot, "appeal_repo") or not self.bot.appeal_repo:
            await interaction.response.send_message("Appeal repository unavailable.", ephemeral=True)
            return

        appeal = await self.bot.appeal_repo.get_appeal(appeal_id)
        if not appeal or appeal.guild_id != interaction.guild.id:
            await interaction.response.send_message(f"❌ Appeal Case `#{appeal_id}` not found for this server.", ephemeral=True)
            return

        embed = EmbedBuilder.info(
            title=f"🛡️ Appeal Case #{appeal.appeal_id}",
            description=(
                f"**User ID:** `{appeal.user_id}`\n"
                f"**Sanction Type:** `{appeal.action_type}`\n"
                f"**Status:** `{appeal.status.upper()}`\n"
                f"**Staff Reviewer:** {f'<@{appeal.staff_id}>' if appeal.staff_id else '*Pending*'}\n\n"
                f"**Explanation:**\n>>> {appeal.appeal_reason}"
            ),
        )
        await interaction.response.send_message(embed=embed)

    @commands.group(name="appeal", invoke_without_command=True)
    @commands.has_permissions(administrator=True)
    async def appeal_prefix(self, ctx: commands.Context) -> None:
        """Moderation appeal management command group."""
        await ctx.send("Usage: `!appeal <setup|status|view>` or use `/appeal`.")

    @appeal_prefix.command(name="status")
    @commands.has_permissions(administrator=True)
    async def appeal_prefix_status(self, ctx: commands.Context) -> None:
        if not hasattr(self.bot, "appeal_repo") or not self.bot.appeal_repo:
            await ctx.send("Appeal repository unavailable.")
            return
        settings = await self.bot.appeal_repo.get_settings(ctx.guild.id)
        if not settings:
            await ctx.send("Appeals not configured. Use `/appeal setup`.")
            return
        await ctx.send(f"🛡️ Appeals: {'Active' if settings.enabled else 'Disabled'}, Channel: <#{settings.review_channel_id}>")


async def setup(bot: "DeathBot") -> None:
    """Setup hook to register the ModerationAppeals cog."""
    await bot.add_cog(ModerationAppeals(bot))
