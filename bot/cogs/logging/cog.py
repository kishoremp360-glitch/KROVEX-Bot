"""Advanced Logging Configuration and Audit Trail Cog for KROVEX."""
from __future__ import annotations

from datetime import datetime, timezone
import inspect
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Sequence

import discord
from discord import app_commands
from discord.ext import commands

from bot.core.context import UnifiedContext
from bot.utils.embeds import EmbedBuilder
from bot.utils.emojis import KrovexEmoji
from bot.utils.logger import get_logger
from bot.services.logging_manifest import (
    LEGACY_CHANNEL_MIGRATION_MAP,
    LOG_CATEGORY_TITLES,
    LOG_CHANNEL_MANIFEST,
    NEW_TO_LEGACY_CHANNEL_MAP,
    all_manifest_channels,
)
from bot.services.logging_service import EVENT_CHANNEL_MAP

if TYPE_CHECKING:
    from bot.core.bot import DeathBot

logger = get_logger("death_bot.cogs.logging")
BRAND_COLOR = 0x8B5CF6

CATEGORY_MAP = {
    "mod": "mod_log_channel",
    "messages": "message_log_channel",
    "members": "member_log_channel",
    "server": "server_log_channel",
    "voice": "voice_log_channel",
    "status": "status_log_channel",
    "invites": "invite_log_channel",
}

# Legacy logging_settings columns mapped to their dedicated Cyber Void destination keys.
# Only destinations that were actually provisioned may be written back to these columns;
# otherwise a partial setup would clear channels that were already configured.
LEGACY_DESTINATION_MAP: Dict[str, str] = {
    "mod_log_channel": "mod-action-logs",
    "message_log_channel": "message-delete-logs",
    "member_log_channel": "member-join-logs",
    "server_log_channel": "channel-update-logs",
    "voice_log_channel": "voice-join-logs",
    "status_log_channel": "bot-status-logs",
    "invite_log_channel": "invite-create-logs",
}


class LogNotificationMuteView(discord.ui.View):
    """Interactive view to mute/unmute Discord push notifications for log channels."""

    def __init__(self, bot: "DeathBot", guild_id: int, is_muted: bool = False) -> None:
        super().__init__(timeout=300)
        self.bot = bot
        self.guild_id = guild_id
        self.is_muted = is_muted
        self._sync_button()

    def _sync_button(self) -> None:
        if self.is_muted:
            self.toggle_mute_btn.label = "Unmute Log Notifications"
            self.toggle_mute_btn.emoji = "🔔"
            self.toggle_mute_btn.style = discord.ButtonStyle.success
        else:
            self.toggle_mute_btn.label = "Mute Log Notifications"
            self.toggle_mute_btn.emoji = "🔕"
            self.toggle_mute_btn.style = discord.ButtonStyle.secondary

    @discord.ui.button(label="Mute Log Notifications", style=discord.ButtonStyle.secondary, emoji="🔕")
    async def toggle_mute_btn(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button,
    ) -> None:
        perms = getattr(getattr(interaction, "user", None), "guild_permissions", None)
        if not (perms and getattr(perms, "administrator", False)):
            await interaction.response.send_message(
                "❌ Only server administrators can change log notification settings.",
                ephemeral=True,
            )
            return

        self.is_muted = not self.is_muted
        repo = getattr(self.bot, "logging_repo", None)
        if repo and callable(getattr(repo, "update_settings", None)):
            res = repo.update_settings(self.guild_id, silent_notifications=1 if self.is_muted else 0)
            if inspect.isawaitable(res):
                await res

        self._sync_button()
        state_msg = (
            "🔕 **Log notifications muted.** All log embeds will be posted silently (`silent=True`)."
            if self.is_muted
            else "🔔 **Log notifications unmuted.** Log embeds will post normally."
        )
        try:
            await interaction.response.edit_message(view=self)
            await interaction.followup.send(state_msg, ephemeral=True)
        except Exception:
            await interaction.response.send_message(state_msg, ephemeral=True)


class LogCategoryPickerView(discord.ui.View):
    """Interactive picker asking the server owner/admin which logging categories to create."""

    def __init__(self, cog: "Logging", guild_id: int, is_muted: bool = False) -> None:
        super().__init__(timeout=300)
        self.cog = cog
        self.guild_id = guild_id
        self.is_muted = is_muted
        options = [
            discord.SelectOption(
                label=LOG_CATEGORY_TITLES.get(key, f"{key.upper()} LOGS"),
                value=key,
                description=f"Create {len(channels)} channels ({channels[0]}, ...)"[:100],
            )
            for key, channels in LOG_CHANNEL_MANIFEST.items()
        ]
        self.category_select.options = options
        self.category_select.max_values = len(options)
        self._sync_mute_btn()

    def _sync_mute_btn(self) -> None:
        if self.is_muted:
            self.mute_btn.label = "Unmute Log Notifications"
            self.mute_btn.emoji = "🔔"
            self.mute_btn.style = discord.ButtonStyle.success
        else:
            self.mute_btn.label = "Mute Log Notifications"
            self.mute_btn.emoji = "🔕"
            self.mute_btn.style = discord.ButtonStyle.secondary

    def _is_authorized(self, interaction: discord.Interaction) -> bool:
        guild = getattr(interaction, "guild", None)
        user = getattr(interaction, "user", None)
        if not guild or not user:
            return False
        if getattr(guild, "owner_id", None) == getattr(user, "id", None):
            return True
        perms = getattr(user, "guild_permissions", None)
        return bool(perms and getattr(perms, "administrator", False))

    @discord.ui.select(
        placeholder="📂 Pick which log categories you want to create...",
        min_values=1,
        max_values=12,
        row=0,
    )
    async def category_select(
        self,
        interaction: discord.Interaction,
        select: discord.ui.Select,
    ) -> None:
        if not self._is_authorized(interaction):
            await interaction.response.send_message(
                "❌ Only the server owner or an administrator can configure logging.",
                ephemeral=True,
            )
            return
        await interaction.response.defer(ephemeral=True)
        selected = list(select.values)
        ok, title, summary = await self.cog._run_autolog_setup(interaction.guild, categories=selected)
        embed = EmbedBuilder.success(title=title, description=summary) if ok else EmbedBuilder.error(title=title, description=summary)
        await interaction.followup.send(embed=embed, ephemeral=True)

    @discord.ui.button(label="Create All 12 Categories", style=discord.ButtonStyle.primary, emoji="🚀", row=1)
    async def create_all_btn(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button,
    ) -> None:
        if not self._is_authorized(interaction):
            await interaction.response.send_message(
                "❌ Only the server owner or an administrator can configure logging.",
                ephemeral=True,
            )
            return
        await interaction.response.defer(ephemeral=True)
        ok, title, summary = await self.cog._run_autolog_setup(interaction.guild, categories=None)
        embed = EmbedBuilder.success(title=title, description=summary) if ok else EmbedBuilder.error(title=title, description=summary)
        await interaction.followup.send(embed=embed, ephemeral=True)

    @discord.ui.button(label="Mute Log Notifications", style=discord.ButtonStyle.secondary, emoji="🔕", row=1)
    async def mute_btn(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button,
    ) -> None:
        if not self._is_authorized(interaction):
            await interaction.response.send_message(
                "❌ Only the server owner or an administrator can change notification settings.",
                ephemeral=True,
            )
            return
        self.is_muted = not self.is_muted
        repo = getattr(self.cog.bot, "logging_repo", None)
        if repo and callable(getattr(repo, "update_settings", None)):
            res = repo.update_settings(self.guild_id, silent_notifications=1 if self.is_muted else 0)
            if inspect.isawaitable(res):
                await res
        self._sync_mute_btn()
        msg = (
            "🔕 **Log notifications muted.** All log embeds will post silently (`silent=True`)."
            if self.is_muted
            else "🔔 **Log notifications unmuted.** Log embeds will post normally."
        )
        try:
            await interaction.response.edit_message(view=self)
            await interaction.followup.send(msg, ephemeral=True)
        except Exception:
            await interaction.response.send_message(msg, ephemeral=True)


class LogDeletePickerView(discord.ui.View):
    """Interactive picker for safely deleting KROVEX-managed logging categories and channels."""

    def __init__(self, cog: "Logging", guild_id: int) -> None:
        super().__init__(timeout=180)
        self.cog = cog
        self.guild_id = guild_id
        options = [
            discord.SelectOption(
                label=LOG_CATEGORY_TITLES.get(key, f"{key.upper()} LOGS"),
                value=key,
                description=f"Delete {len(channels)} logging channels in this category"[:100],
            )
            for key, channels in LOG_CHANNEL_MANIFEST.items()
        ]
        self.delete_select.options = options
        self.delete_select.max_values = len(options)

    def _is_authorized(self, interaction: discord.Interaction) -> bool:
        guild = getattr(interaction, "guild", None)
        user = getattr(interaction, "user", None)
        if not guild or not user:
            return False
        if getattr(guild, "owner_id", None) == getattr(user, "id", None):
            return True
        perms = getattr(user, "guild_permissions", None)
        return bool(perms and getattr(perms, "administrator", False))

    @discord.ui.select(
        placeholder="🗑️ Pick which logging categories to delete...",
        min_values=1,
        max_values=12,
        row=0,
    )
    async def delete_select(
        self,
        interaction: discord.Interaction,
        select: discord.ui.Select,
    ) -> None:
        if not self._is_authorized(interaction):
            await interaction.response.send_message(
                "❌ Only the server owner or an administrator can delete logging channels.",
                ephemeral=True,
            )
            return
        await interaction.response.defer(ephemeral=True)
        selected = list(select.values)
        ok, title, summary = await self.cog._run_log_delete(interaction.guild, categories=selected)
        embed = EmbedBuilder.success(title=title, description=summary) if ok else EmbedBuilder.error(title=title, description=summary)
        await interaction.followup.send(embed=embed, ephemeral=True)

    @discord.ui.button(label="Delete All KROVEX Logs", style=discord.ButtonStyle.danger, emoji="🗑️", row=1)
    async def delete_all_btn(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button,
    ) -> None:
        if not self._is_authorized(interaction):
            await interaction.response.send_message(
                "❌ Only the server owner or an administrator can delete logging channels.",
                ephemeral=True,
            )
            return
        await interaction.response.defer(ephemeral=True)
        ok, title, summary = await self.cog._run_log_delete(interaction.guild, categories=None)
        embed = EmbedBuilder.success(title=title, description=summary) if ok else EmbedBuilder.error(title=title, description=summary)
        await interaction.followup.send(embed=embed, ephemeral=True)

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary, emoji="❌", row=1)
    async def cancel_btn(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button,
    ) -> None:
        if not self._is_authorized(interaction):
            await interaction.response.send_message(
                "❌ Only the server owner or an administrator can cancel this action.",
                ephemeral=True,
            )
            return
        for child in self.children:
            child.disabled = True
        await interaction.response.edit_message(
            content="❎ Log deletion cancelled. No channels were removed.",
            embed=None,
            view=None,
        )
        self.stop()


class LogClearConfirmView(discord.ui.View):
    """Confirmation for destructive audit log history purge."""

    def __init__(self, actor_id: int, scope_label: str, timeout: float = 60.0) -> None:
        super().__init__(timeout=timeout)
        self.actor_id = actor_id
        self.scope_label = scope_label
        self.confirmed: bool = False

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.actor_id:
            await interaction.response.send_message("This confirmation is not for you.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Confirm Purge", style=discord.ButtonStyle.danger, emoji="⚠️")
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        self.confirmed = True
        for child in self.children:
            child.disabled = True
        self.stop()
        await interaction.response.edit_message(content="Processing purge...", view=self)

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary, emoji="✖️")
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        self.confirmed = False
        for child in self.children:
            child.disabled = True
        self.stop()
        await interaction.response.edit_message(content=f"Cancelled {self.scope_label}.", embed=None, view=self)

    async def on_timeout(self) -> None:
        for child in self.children:
            child.disabled = True


class Logging(commands.GroupCog, group_name="logs", group_description="Audit log channels, event filters, and history"):
    """Server event logging, channel routing, event filters, and incident query commands."""

    def __init__(self, bot: "DeathBot") -> None:
        super().__init__()
        self.bot = bot

    # ── 1. logchannel ───────────────────────────────────────────────────────

    async def _execute_logchannel(self, ctx: UnifiedContext, category: str, channel: Optional[discord.TextChannel] = None) -> None:
        await ctx.defer(ephemeral=True)
        if not ctx.guild:
            return
        cat = category.lower()
        if cat not in CATEGORY_MAP and cat != "all":
            await ctx.send_error("Invalid Category", f"Valid categories: `mod`, `messages`, `members`, `server`, `voice`, `status`, `invites`, or `all`.")
            return

        ch_id = channel.id if channel else None
        if self.bot.logging_repo:
            if cat == "all":
                updates = {col: ch_id for col in CATEGORY_MAP.values()}
                await self.bot.logging_repo.update_settings(ctx.guild.id, **updates)
            else:
                col = CATEGORY_MAP[cat]
                await self.bot.logging_repo.update_settings(ctx.guild.id, **{col: ch_id})

        target_str = channel.mention if channel else "*Disabled (cleared)*"
        await ctx.send_success("Log Channel Set", f"Log channel for **{category.upper()}** set to: {target_str}.")

    @commands.command(name="logchannel", aliases=["setlogchannel"], help="Set the log channel for an event category (mod, messages, members, server, voice, status, invites, all).")
    @commands.has_permissions(administrator=True)
    async def logchannel_prefix(self, ctx: commands.Context, category: str, channel: Optional[discord.TextChannel] = None) -> None:
        await self._execute_logchannel(UnifiedContext.from_prefix(ctx), category, channel)

    @app_commands.command(name="channel", description="Set log channel for an event category.")
    @app_commands.describe(category="Category: mod, messages, members, server, voice, status, invites, all", channel="Target channel (leave empty to disable)")
    @app_commands.default_permissions(administrator=True)
    async def channel_slash(self, interaction: discord.Interaction, category: str, channel: Optional[discord.TextChannel] = None) -> None:
        await self._execute_logchannel(UnifiedContext.from_interaction(interaction), category, channel)

    # ── 2. logstatus ────────────────────────────────────────────────────────

    async def _maybe_await(self, value: Any) -> Any:
        if inspect.isawaitable(value):
            return await value
        return value

    async def _execute_logstatus(
        self,
        ctx: UnifiedContext,
        test_channel: Optional[discord.TextChannel] = None,
    ) -> None:
        if not ctx.guild:
            return
        if test_channel is not None:
            try:
                test_embed = discord.Embed(
                    title="KROVEX Cyber Void Logging Test",
                    description=(
                        f"Manual delivery verification for {test_channel.mention}.\n"
                        "No real audit event record was created."
                    ),
                    color=0x22D3EE,
                    timestamp=datetime.now(timezone.utc),
                )
                test_embed.set_footer(text="KROVEX CYBER VOID • DELIVERY TEST")
                await test_channel.send(embed=test_embed, allowed_mentions=discord.AllowedMentions.none())
                await ctx.send_success(
                    "Log Test Delivered",
                    f"Sent a clearly labeled Cyber Void test embed to {test_channel.mention}.",
                )
            except (discord.Forbidden, discord.HTTPException) as exc:
                await ctx.send_error(
                    "Log Test Failed",
                    f"Could not post to {test_channel.mention}: `{type(exc).__name__}: {exc}`",
                )
            return

        repo = getattr(self.bot, "logging_repo", None)
        settings = await self._maybe_await(repo.get_settings(ctx.guild.id)) if repo and callable(getattr(repo, "get_settings", None)) else {}
        if not isinstance(settings, dict):
            settings = {}
        toggles = await self._maybe_await(repo.get_event_toggles(ctx.guild.id)) if repo and callable(getattr(repo, "get_event_toggles", None)) else {}
        if not isinstance(toggles, dict):
            toggles = {}
        get_destinations = getattr(repo, "get_channel_destinations", None) if repo else None
        destinations = await self._maybe_await(get_destinations(ctx.guild.id)) if callable(get_destinations) else {}
        if not isinstance(destinations, dict):
            destinations = {}

        is_enabled = bool(settings.get("logging_enabled", 1))
        status_header = "🟢 **LOGGING ACTIVE**" if is_enabled else "🔴 **LOGGING SUSPENDED**"
        total_channels = sum(len(v) for v in LOG_CHANNEL_MANIFEST.values())
        embed = EmbedBuilder.base(
            title=f"📋 Cyber Void Logging Status • {ctx.guild.name}",
            description=(
                f"**Master Status:** {status_header}\n"
                f"**Coverage:** {total_channels} dedicated destinations "
                f"across {len(LOG_CHANNEL_MANIFEST)} categories."
            ),
            color=BRAND_COLOR if is_enabled else 0xEF4444,
        )

        configured_count = 0
        permission_issues: List[str] = []
        me = getattr(ctx.guild, "me", None)
        for category_key, channel_names in LOG_CHANNEL_MANIFEST.items():
            lines = []
            for channel_name in channel_names:
                record = destinations.get(channel_name, {}) if isinstance(destinations, dict) else {}
                channel_id = record.get("channel_id") if isinstance(record, dict) else None
                channel = ctx.guild.get_channel(int(channel_id)) if channel_id else None
                if channel is None:
                    text_channels = getattr(ctx.guild, "text_channels", [])
                    channel = discord.utils.get(text_channels, name=channel_name) if isinstance(text_channels, (list, tuple)) else None
                if channel is not None:
                    configured_count += 1
                    lines.append(f"🟢 {channel.mention}")
                    if me is not None and hasattr(channel, "permissions_for"):
                        perms = channel.permissions_for(me)
                        missing_perms = [
                            perm_name
                            for perm_name, ok in (
                                ("View", getattr(perms, "view_channel", True)),
                                ("Send", getattr(perms, "send_messages", True)),
                                ("Embed", getattr(perms, "embed_links", True)),
                                ("History", getattr(perms, "read_message_history", True)),
                            )
                            if not ok
                        ]
                        if missing_perms:
                            permission_issues.append(f"#{channel_name}: missing {', '.join(missing_perms)}")
                else:
                    lines.append(f"🔴 #{channel_name} — missing")
            category_title = LOG_CATEGORY_TITLES.get(category_key, f"{category_key.title()} Logs")
            embed.add_field(
                name=f"📁 {category_title}",
                value="\n".join(lines)[:1024] or "No destinations",
                inline=True,
            )

        manifest_set = set(all_manifest_channels())
        invalid_routes = [ev for ev, dest in EVENT_CHANNEL_MAP.items() if dest not in manifest_set]
        enabled_events = [name for name in EVENT_CHANNEL_MAP if toggles.get(name, True)]
        disabled_events = [name for name in EVENT_CHANNEL_MAP if not toggles.get(name, True)]
        logging_cog = self.bot.get_cog("LoggingService") if hasattr(self.bot, "get_cog") else None
        outbox_task = getattr(logging_cog, "_outbox_task", None) if logging_cog else None
        worker_state = "🟢 Running" if (outbox_task is not None and not outbox_task.done()) else "🟡 Idle / Standby"

        embed.add_field(
            name="Event Routing & Diagnostics",
            value=(
                f"🟢 **Enabled Routes:** {len(enabled_events)}/{len(EVENT_CHANNEL_MAP)}\n"
                f"🔴 **Disabled Routes:** {len(disabled_events)}\n"
                f"**Unmapped/Invalid Routes:** {len(invalid_routes)}\n"
                f"**Outbox Worker:** {worker_state}"
                + (f"\n**Disabled events:** {', '.join(disabled_events[:15])}" if disabled_events else "")
            ),
            inline=False,
        )
        embed.add_field(
            name="Destination & Permission Health",
            value=(
                f"**Available:** {configured_count}/{total_channels}\n"
                f"**Missing:** {total_channels - configured_count}\n"
                f"**Permission Issues:** {len(permission_issues)}"
                + (f"\n{'; '.join(permission_issues[:5])}" if permission_issues else "")
            ),
            inline=False,
        )
        get_delivery_counts = getattr(repo, "get_log_delivery_counts", None) if repo else None
        delivery_counts = await self._maybe_await(get_delivery_counts(ctx.guild.id)) if callable(get_delivery_counts) else {}
        if not isinstance(delivery_counts, dict):
            delivery_counts = {}
        get_health = getattr(repo, "get_log_delivery_health", None) if repo else None
        delivery_health = await self._maybe_await(get_health(ctx.guild.id)) if callable(get_health) else {}
        if not isinstance(delivery_health, dict):
            delivery_health = {}

        last_ok = delivery_health.get("last_delivered_at") or "None recorded yet"
        last_err = delivery_health.get("last_error") or "None"
        is_muted = bool(settings.get("silent_notifications", 0))
        embed.add_field(
            name="Delivery Queue & Outbox",
            value=(
                f"**Pending:** {int(delivery_counts.get('pending', 0))}\n"
                f"**Dead-lettered:** {int(delivery_counts.get('dead', 0))}\n"
                f"**Delivered:** {int(delivery_counts.get('sent', 0))}\n"
                f"**Log Notifications:** {'🔕 Muted (Silent)' if is_muted else '🔔 Active'}\n"
                f"**Last Successful Delivery:** `{last_ok}`\n"
                f"**Last Delivery Error:** `{str(last_err)[:180]}`"
            ),
            inline=False,
        )
        view = LogNotificationMuteView(self.bot, ctx.guild.id, is_muted=is_muted)
        await ctx.reply(embed=embed, view=view)

    @commands.command(name="logstatus", help="Show all configured log channels, diagnostics, and optionally test a channel.")
    @commands.has_permissions(administrator=True)
    async def logstatus_prefix(self, ctx: commands.Context, test_channel: Optional[discord.TextChannel] = None) -> None:
        await self._execute_logstatus(UnifiedContext.from_prefix(ctx), test_channel=test_channel)

    @app_commands.command(name="logstatus", description="Show log destinations, diagnostics, outbox health, or send a test embed.")
    @app_commands.describe(test_channel="Optional channel to send a labeled test embed without recording a real event")
    @app_commands.default_permissions(administrator=True)
    async def logstatus_slash(
        self,
        interaction: discord.Interaction,
        test_channel: Optional[discord.TextChannel] = None,
    ) -> None:
        await self._execute_logstatus(UnifiedContext.from_interaction(interaction), test_channel=test_channel)

    # ── 3. autolog setup ────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_guild_join(self, guild: discord.Guild) -> None:
        # Do not auto-create log channels on join without asking; use /logsetup explicitly.
        return
        """Automatically provision dedicated Cyber Void log destinations when KROVEX joins a guild."""
        from bot.services.logging_setup import provision_logging_channels_with_summary

        try:
            channels, _summary = await provision_logging_channels_with_summary(
                guild,
                reason="KROVEX joined server: automatic Cyber Void logging setup",
                logging_repo=self.bot.logging_repo,
            )
            if self.bot.logging_repo:
                legacy_updates: Dict[str, Any] = {}
                for column, channel_name in LEGACY_DESTINATION_MAP.items():
                    channel_id = getattr(channels.get(channel_name), "id", None)
                    if channel_id is not None:
                        legacy_updates[column] = channel_id
                legacy_updates["logging_enabled"] = 1
                await self.bot.logging_repo.update_settings(guild.id, **legacy_updates)
            status_channel = channels.get("bot-status-logs")
            if status_channel:
                embed = discord.Embed(
                    title="KROVEX Cyber Void Logging Automatically Configured",
                    description=(
                        f"Logging destinations were provisioned for **{guild.name}**.\n"
                        f"**Categories:** {len(LOG_CHANNEL_MANIFEST)}\n"
                        f"**Dedicated channels:** {len(channels)}\n"
                        "Existing channels and message history were preserved."
                    ),
                    color=0x8B5CF6,
                    timestamp=datetime.now(timezone.utc),
                )
                embed.set_footer(text="KROVEX CYBER VOID • AUTOMATIC SERVER LOGGING")
                await status_channel.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())
            logger.info("Provisioned %d logging channels across %d categories for guild %s", len(channels), len(LOG_CHANNEL_MANIFEST), guild.id)
        except Exception:
            logger.exception("Automatic logging setup failed for newly joined guild %s", guild.id)

    async def _run_autolog_setup(
        self,
        guild: discord.Guild,
        categories: Optional[Sequence[str]] = None,
    ) -> tuple[bool, str, str]:
        """Provision selected (or all) logging categories and return (ok, title, summary)."""
        from bot.services.logging_setup import (
            LoggingSetupError,
            provision_logging_channels,
            provision_logging_channels_with_summary,
        )

        try:
            if getattr(provision_logging_channels, "__module__", "") != "bot.services.logging_setup":
                channels = await provision_logging_channels(guild, logging_repo=self.bot.logging_repo)
                setup_summary = {
                    "categories_found": 0,
                    "categories_created": len(LOG_CHANNEL_MANIFEST),
                    "channels_found": 0,
                    "channels_created": len(channels),
                    "channels_repaired": 0,
                    "permission_issues": [],
                    "failed_operations": [],
                }
            else:
                channels, setup_summary = await provision_logging_channels_with_summary(
                    guild,
                    logging_repo=self.bot.logging_repo,
                    categories=categories,
                )
            if self.bot.logging_repo:
                legacy_updates: Dict[str, Any] = {}
                for column, channel_name in LEGACY_DESTINATION_MAP.items():
                    channel_id = getattr(channels.get(channel_name), "id", None)
                    if channel_id is not None:
                        legacy_updates[column] = channel_id
                legacy_updates["logging_enabled"] = 1
                await self.bot.logging_repo.update_settings(guild.id, **legacy_updates)

            verified = 0
            failed = []
            for channel_name, channel in channels.items():
                try:
                    message = await channel.send(
                        content=None,
                        embed=discord.Embed(
                            title="KROVEX Logging Setup Test",
                            description=(
                                f"Delivery verification for `#{channel_name}`. "
                                "This message confirms that KROVEX can post here."
                            ),
                            color=0x8B5CF6,
                            timestamp=datetime.now(timezone.utc),
                        ),
                        allowed_mentions=discord.AllowedMentions.none(),
                    )
                    verified += 1
                    try:
                        await message.delete()
                    except (discord.Forbidden, discord.HTTPException):
                        pass
                except (discord.Forbidden, discord.HTTPException) as exc:
                    failed.append(f"{channel_name}: {type(exc).__name__}")

            perm_issues = setup_summary.get("permission_issues", [])
            failed_ops = setup_summary.get("failed_operations", [])
            summary = (
                f"**Categories found:** {setup_summary.get('categories_found', 0)}\n"
                f"**Categories created:** {setup_summary.get('categories_created', 0)}\n"
                f"**Channels found:** {setup_summary.get('channels_found', 0)}\n"
                f"**Channels created:** {setup_summary.get('channels_created', 0)}\n"
                f"**Channels repaired:** {setup_summary.get('channels_repaired', 0)}\n"
                f"**Permission issues:** {len(perm_issues)}\n"
                f"**Failed operations:** {len(failed_ops)}\n"
                f"**Delivery checks:** {verified}/{len(channels)} successful."
            )
            if failed or failed_ops:
                details = failed + failed_ops
                summary += "\n\n**Destinations needing attention:**\n" + "\n".join(
                    f"• `{item}`" for item in details[:15]
                )
                return False, "Logging Setup Partially Complete", summary

            return True, "KROVEX Logging Configured", summary
        except LoggingSetupError as exc:
            return False, "Logging Setup Failed", str(exc)
        except discord.Forbidden:
            return (
                False,
                "Logging Setup Failed",
                "Discord denied a required channel or permission operation. "
                "Grant Manage Channels and the required message/embed permissions, then retry.",
            )
        except Exception as exc:
            logger.exception("Automatic logging setup failed for guild %s", guild.id)
            return False, "Logging Setup Failed", f"An unexpected error occurred: `{type(exc).__name__}`."

    async def _execute_autolog(
        self,
        ctx: UnifiedContext,
        *,
        categories: Optional[Sequence[str]] = None,
        ask_picker: bool = False,
    ) -> None:
        """Provision selected or all logging destinations and verify delivery."""
        await ctx.defer(ephemeral=True)
        guild = ctx.guild
        if guild is None:
            return

        if ask_picker:
            repo = getattr(self.bot, "logging_repo", None)
            settings = await self._maybe_await(repo.get_settings(guild.id)) if repo and callable(getattr(repo, "get_settings", None)) else {}
            is_muted = bool(settings.get("silent_notifications", 0)) if isinstance(settings, dict) else False
            embed = EmbedBuilder.base(
                title="🛠️ Choose Which Logs to Create",
                description=(
                    "Select one or more logging categories from the dropdown below to create only what you need, "
                    "or click **Create All 12 Categories** (77 channels).\n\n"
                    "You can also click **🔕 Mute Log Notifications** to post all logs silently."
                ),
                color=BRAND_COLOR,
            )
            view = LogCategoryPickerView(self, guild.id, is_muted=is_muted)
            await ctx.reply(embed=embed, view=view)
            return

        ok, title, summary = await self._run_autolog_setup(guild, categories=categories)
        if ok:
            await ctx.send_success(title, summary)
        else:
            await ctx.send_error(title, summary)

    @commands.command(name="autolog", help="Automatically configure all dedicated logging categories and channels.")
    @commands.has_permissions(administrator=True)
    async def autolog_prefix(self, ctx: commands.Context, action: str = "setup") -> None:
        await self._execute_autolog(UnifiedContext.from_prefix(ctx), ask_picker=(action.lower() == "pick"))

    @app_commands.command(name="autolog", description="Pick which logging categories to create or set up all 12 categories.")
    @app_commands.describe(mode="Choose 'Pick Categories' (default) or 'Create All 12 Categories'")
    @app_commands.choices(
        mode=[
            app_commands.Choice(name="Pick Categories (Interactive)", value="pick"),
            app_commands.Choice(name="Create All 12 Categories", value="all"),
        ]
    )
    @app_commands.default_permissions(administrator=True)
    async def autolog_slash(self, interaction: discord.Interaction, mode: Optional[str] = "pick") -> None:
        await self._execute_autolog(
            UnifiedContext.from_interaction(interaction),
            ask_picker=(mode != "all"),
        )

    # ── 4. log reset, disable, enable ───────────────────────────────────────

    async def _execute_logreset(self, ctx: UnifiedContext) -> None:
        await ctx.defer(ephemeral=True)
        if not ctx.guild:
            return
        if self.bot.logging_repo:
            await self.bot.logging_repo.reset_settings(ctx.guild.id)
        embed = EmbedBuilder.success(
            title="Logging Configuration Reset",
            description=(
                "All logging channel assignments and event toggles have been reset to default.\n\n"
                "🔒 **Data Preservation:** Historical audit records and Discord messages were **not** deleted."
            ),
        )
        await ctx.reply(embed=embed)

    async def _execute_logdisable(self, ctx: UnifiedContext) -> None:
        await ctx.defer(ephemeral=True)
        if not ctx.guild:
            return
        if self.bot.logging_repo:
            await self.bot.logging_repo.set_logging_enabled(ctx.guild.id, False)
        embed = EmbedBuilder.base(
            title="⏸️ Logging Suspended",
            description=(
                "All audit logging dispatchers have been **DISABLED** for this server.\n"
                "All saved channel destinations, filters, and configuration remain safely preserved.\n"
                "Use `,log enable` to resume logging."
            ),
            color=0xFF4444,
        )
        await ctx.reply(embed=embed)

    async def _execute_logenable(self, ctx: UnifiedContext) -> None:
        await ctx.defer(ephemeral=True)
        if not ctx.guild:
            return
        if self.bot.logging_repo:
            await self.bot.logging_repo.set_logging_enabled(ctx.guild.id, True)
        embed = EmbedBuilder.success(
            title="▶️ Logging Resumed",
            description="Audit logging has been **RE-ENABLED** with all previously saved configuration."
        )
        await ctx.reply(embed=embed)

    @app_commands.command(name="reset", description="Reset logging channel destinations and event toggles without deleting records.")
    @app_commands.default_permissions(administrator=True)
    async def logreset_slash(self, interaction: discord.Interaction) -> None:
        await self._execute_logreset(UnifiedContext.from_interaction(interaction))

    @app_commands.command(name="disable", description="Pause all audit event logging while preserving saved settings.")
    @app_commands.default_permissions(administrator=True)
    async def logdisable_slash(self, interaction: discord.Interaction) -> None:
        await self._execute_logdisable(UnifiedContext.from_interaction(interaction))

    @app_commands.command(name="enable", description="Resume audit event logging using saved configuration.")
    @app_commands.default_permissions(administrator=True)
    async def logenable_slash(self, interaction: discord.Interaction) -> None:
        await self._execute_logenable(UnifiedContext.from_interaction(interaction))

    async def _run_log_delete(
        self,
        guild: discord.Guild,
        categories: Optional[Sequence[str]] = None,
    ) -> tuple[bool, str, str]:
        """Safely delete only KROVEX-managed logging channels and empty log categories."""
        me = getattr(guild, "me", None)
        if me is None or not getattr(me.guild_permissions, "manage_channels", False):
            return False, "Log Delete Failed", "KROVEX needs the **Manage Channels** permission to delete logging channels."

        alt_category_titles = {
            "member": "IDENTITY MATRIX",
            "message": "MESSAGE ARCHIVE",
            "moderation": "ENFORCEMENT PROTOCOL",
            "role": "ROLE MATRIX",
            "channel": "CHANNEL GRID",
            "voice": "VOICE NETWORK",
            "security": "THREAT INTELLIGENCE",
            "automation": "AUTOMATION CORE",
            "system": "SYSTEM CORE",
            "music": "AUDIO ENGINE",
            "community": "COMMUNITY SIGNAL",
            "dashboard": "CONTROL MATRIX",
        }
        selected_keys = list(categories) if categories is not None else list(LOG_CHANNEL_MANIFEST.keys())
        target_channel_names = set()
        target_category_names = set()
        deleted_keys: List[str] = []
        for key in selected_keys:
            ch_names = LOG_CHANNEL_MANIFEST.get(key, [])
            for ch_name in ch_names:
                target_channel_names.add(ch_name.casefold())
                deleted_keys.append(ch_name)
                alt_name = NEW_TO_LEGACY_CHANNEL_MAP.get(ch_name)
                if alt_name:
                    target_channel_names.add(alt_name.casefold())
                    deleted_keys.append(alt_name)
            target_category_names.add(LOG_CATEGORY_TITLES.get(key, f"{key.upper()} LOGS").casefold())
            if key in alt_category_titles:
                target_category_names.add(alt_category_titles[key].casefold())

        if categories is None:
            target_category_names.add("⛨・krovex audit vault")
            target_channel_names.update({
                "security-feed",
                "message-tracker",
                "member-activity",
                "voice-monitor",
                "presence-tracker",
                "invite-tracker",
                "server-changes",
            })

        channels_deleted = 0
        categories_deleted = 0
        deleted_channel_ids = set()
        failed: List[str] = []

        for ch in list(getattr(guild, "text_channels", []) or []):
            ch_name_cf = (getattr(ch, "name", "") or "").casefold().strip()
            if ch_name_cf in target_channel_names:
                try:
                    await ch.delete(reason="KROVEX /logs delete requested by administrator")
                    channels_deleted += 1
                    deleted_channel_ids.add(getattr(ch, "id", None))
                except (discord.Forbidden, discord.HTTPException) as exc:
                    failed.append(f"#{ch.name}: {type(exc).__name__}")

        for cat in list(getattr(guild, "categories", []) or []):
            cat_name_cf = (getattr(cat, "name", "") or "").casefold().strip()
            if cat_name_cf in target_category_names:
                cat_children = list(getattr(cat, "channels", None) or getattr(cat, "text_channels", None) or [])
                remaining = []
                for c in cat_children:
                    c_id = getattr(c, "id", None)
                    c_name_cf = (getattr(c, "name", "") or "").casefold().strip()
                    if c_id in deleted_channel_ids:
                        continue
                    if c_name_cf in target_channel_names:
                        try:
                            await c.delete(reason="KROVEX /logs delete requested by administrator")
                            channels_deleted += 1
                            deleted_channel_ids.add(c_id)
                        except (discord.Forbidden, discord.HTTPException) as exc:
                            failed.append(f"#{getattr(c, 'name', 'unknown')}: {type(exc).__name__}")
                            remaining.append(c)
                    else:
                        remaining.append(c)
                if not remaining:
                    try:
                        await cat.delete(reason="KROVEX /logs delete requested by administrator")
                        categories_deleted += 1
                    except (discord.Forbidden, discord.HTTPException) as exc:
                        failed.append(f"Category {cat.name}: {type(exc).__name__}")

        repo = getattr(self.bot, "logging_repo", None)
        del_dest = getattr(repo, "delete_channel_destinations", None) if repo else None
        if callable(del_dest) and deleted_keys:
            res = del_dest(guild.id, deleted_keys)
            if inspect.isawaitable(res):
                await res

        summary = (
            f"**Categories deleted:** {categories_deleted}\n"
            f"**Channels deleted:** {channels_deleted}\n"
            f"**Failed operations:** {len(failed)}\n\n"
            "🔒 Historical database audit records were preserved."
        )
        if failed:
            summary += "\n\n**Could not delete:**\n" + "\n".join(f"• `{item}`" for item in failed[:10])
            return False, "Log Delete Partially Complete", summary
        return True, "KROVEX Log Channels Deleted", summary

    async def _execute_logdelete(self, ctx: UnifiedContext, ask_picker: bool = True) -> None:
        await ctx.defer(ephemeral=True)
        if not ctx.guild:
            return
        if ask_picker:
            embed = EmbedBuilder.base(
                title="🗑️ Delete Logging Channels",
                description=(
                    "Select which KROVEX logging categories to delete, click **Delete All KROVEX Logs**, "
                    "or **Cancel**.\n\n"
                    "⚠️ Only KROVEX-managed logging channels/categories will be removed. Unrelated channels are never touched."
                ),
                color=0xEF4444,
            )
            await ctx.reply(embed=embed, view=LogDeletePickerView(self, ctx.guild.id))
            return
        ok, title, summary = await self._run_log_delete(ctx.guild, categories=None)
        if ok:
            await ctx.send_success(title, summary)
        else:
            await ctx.send_error(title, summary)

    @commands.command(name="logdelete", help="Delete KROVEX logging categories and channels safely.")
    @commands.has_permissions(administrator=True)
    async def logdelete_prefix(self, ctx: commands.Context) -> None:
        await self._execute_logdelete(UnifiedContext.from_prefix(ctx), ask_picker=True)

    @app_commands.command(name="delete", description="Safely delete selected or all KROVEX logging categories and channels.")
    @app_commands.default_permissions(administrator=True)
    async def logdelete_slash(self, interaction: discord.Interaction) -> None:
        await self._execute_logdelete(UnifiedContext.from_interaction(interaction), ask_picker=True)

    # ── 5. logtoggle ────────────────────────────────────────────────────────

    async def _execute_logtoggle(self, ctx: UnifiedContext, event_name: str, toggle: str) -> None:
        if not ctx.guild:
            return
        enable = toggle.lower() in ("enable", "true", "on", "yes", "1")
        if self.bot.logging_repo:
            await self.bot.logging_repo.toggle_event(ctx.guild.id, event_name.lower(), enable)
        status = "ENABLED" if enable else "DISABLED"
        await ctx.send_success("Event Toggle Updated", f"Logging for event `{event_name}` is now **{status}**.")

    @commands.command(name="logtoggle", help="Toggle a specific logging event (enable/disable).")
    @commands.has_permissions(administrator=True)
    async def logtoggle_prefix(self, ctx: commands.Context, event_name: str, toggle: str) -> None:
        await self._execute_logtoggle(UnifiedContext.from_prefix(ctx), event_name, toggle)

    @app_commands.command(name="logtoggle", description="Toggle a specific logging event.")
    @app_commands.describe(event_name="Event name (e.g. msg_delete, member_join, voice_join, status_change)", toggle="enable or disable")
    @app_commands.default_permissions(administrator=True)
    async def logtoggle_slash(self, interaction: discord.Interaction, event_name: str, toggle: str) -> None:
        await self._execute_logtoggle(UnifiedContext.from_interaction(interaction), event_name, toggle)

    # ── 6. logignorechannel & logignorerole ─────────────────────────────────

    async def _execute_logignorechannel(self, ctx: UnifiedContext, action: str, channel: discord.TextChannel) -> None:
        if not ctx.guild:
            return
        action = action.lower()
        if self.bot.logging_repo:
            if action in ("add", "ignore"):
                await self.bot.logging_repo.add_filter(ctx.guild.id, "channel", str(channel.id))
                await ctx.send_success("Channel Ignored", f"Messages from {channel.mention} will no longer be logged.")
            else:
                await self.bot.logging_repo.remove_filter(ctx.guild.id, "channel", str(channel.id))
                await ctx.send_success("Channel Restored", f"Messages from {channel.mention} will now be logged.")

    @commands.command(name="logignorechannel", help="Add or remove a channel from message logging.")
    @commands.has_permissions(administrator=True)
    async def logignorechannel_prefix(self, ctx: commands.Context, action: str, channel: discord.TextChannel) -> None:
        await self._execute_logignorechannel(UnifiedContext.from_prefix(ctx), action, channel)

    @app_commands.command(name="logignorechannel", description="Add or remove a channel from message logging.")
    @app_commands.describe(action="add or remove", channel="Channel to filter")
    @app_commands.default_permissions(administrator=True)
    async def logignorechannel_slash(self, interaction: discord.Interaction, action: str, channel: discord.TextChannel) -> None:
        await self._execute_logignorechannel(UnifiedContext.from_interaction(interaction), action, channel)

    async def _execute_logignorerole(self, ctx: UnifiedContext, action: str, role: discord.Role) -> None:
        if not ctx.guild:
            return
        action = action.lower()
        if self.bot.logging_repo:
            if action in ("add", "ignore"):
                await self.bot.logging_repo.add_filter(ctx.guild.id, "role", str(role.id))
                await ctx.send_success("Role Ignored", f"Actions from members with {role.mention} will be ignored.")
            else:
                await self.bot.logging_repo.remove_filter(ctx.guild.id, "role", str(role.id))
                await ctx.send_success("Role Restored", f"Actions from members with {role.mention} will now be logged.")

    @commands.command(name="logignorerole", help="Add or remove a role from being logged.")
    @commands.has_permissions(administrator=True)
    async def logignorerole_prefix(self, ctx: commands.Context, action: str, role: discord.Role) -> None:
        await self._execute_logignorerole(UnifiedContext.from_prefix(ctx), action, role)

    @app_commands.command(name="logignorerole", description="Add or remove a role from being logged.")
    @app_commands.describe(action="add or remove", role="Role to filter")
    @app_commands.default_permissions(administrator=True)
    async def logignorerole_slash(self, interaction: discord.Interaction, action: str, role: discord.Role) -> None:
        await self._execute_logignorerole(UnifiedContext.from_interaction(interaction), action, role)

    # ── 7. logfilter ────────────────────────────────────────────────────────

    async def _execute_logfilter(self, ctx: UnifiedContext, action: str, keyword: str) -> None:
        if not ctx.guild:
            return
        action = action.lower()
        if self.bot.logging_repo:
            if action in ("add", "create"):
                await self.bot.logging_repo.add_filter(ctx.guild.id, "keyword", keyword.lower())
                await ctx.send_success("Filter Added", f"Added keyword filter for: `{keyword}`.")
            else:
                await self.bot.logging_repo.remove_filter(ctx.guild.id, "keyword", keyword.lower())
                await ctx.send_success("Filter Removed", f"Removed keyword filter for: `{keyword}`.")

    @commands.command(name="logfilter", help="Add or remove a keyword filter from message logs.")
    @commands.has_permissions(administrator=True)
    async def logfilter_prefix(self, ctx: commands.Context, action: str, *, keyword: str) -> None:
        await self._execute_logfilter(UnifiedContext.from_prefix(ctx), action, keyword)

    @app_commands.command(name="logfilter", description="Add or remove keyword filter.")
    @app_commands.describe(action="add or remove", keyword="Keyword string")
    @app_commands.default_permissions(administrator=True)
    async def logfilter_slash(self, interaction: discord.Interaction, action: str, keyword: str) -> None:
        await self._execute_logfilter(UnifiedContext.from_interaction(interaction), action, keyword)

    # ── 8. loghistory & logclear ────────────────────────────────────────────

    async def _execute_loghistory(self, ctx: UnifiedContext, limit: int = 15, event_type: Optional[str] = None) -> None:
        if not ctx.guild:
            return
        limit = min(max(1, limit), 25)
        logs = await self.bot.logging_repo.get_recent_logs(ctx.guild.id, limit, event_type) if self.bot.logging_repo else []
        if not logs:
            await ctx.send_error("No Records", "No audit logs found matching criteria.")
            return

        lines = [f"`{l['timestamp'][:19]}` **[{l['event_type']}]** {l['details']}" for l in logs]
        embed = EmbedBuilder.base(
            title=f"📜 Audit Log History • {ctx.guild.name}",
            description="\n".join(lines),
            color=BRAND_COLOR,
            footer_text=f"Showing last {len(logs)} entries",
        )
        await ctx.reply(embed=embed)

    @commands.command(name="loghistory", help="Query stored audit log entries.")
    @commands.has_permissions(administrator=True)
    async def loghistory_prefix(self, ctx: commands.Context, limit: int = 15, event_type: Optional[str] = None) -> None:
        await self._execute_loghistory(UnifiedContext.from_prefix(ctx), limit, event_type)

    @app_commands.command(name="loghistory", description="Query stored audit log entries.")
    @app_commands.describe(limit="Number of entries (max 25)", event_type="Optional filter (e.g. msg_delete)")
    @app_commands.default_permissions(administrator=True)
    async def loghistory_slash(self, interaction: discord.Interaction, limit: int = 15, event_type: Optional[str] = None) -> None:
        await self._execute_loghistory(UnifiedContext.from_interaction(interaction), limit, event_type)

    async def _execute_logclear(self, ctx: UnifiedContext, event_type: Optional[str] = None) -> None:
        if not ctx.guild:
            return
        scope = f"audit history purge ({event_type})" if event_type else "audit history purge (all events)"
        view = LogClearConfirmView(ctx.author.id, scope)
        embed = EmbedBuilder.warning(
            title="Confirm Audit Log Purge",
            description=(
                f"This will permanently delete stored audit log records for this server"
                f"{f' (event: `{event_type}`)' if event_type else ''}.\n"
                "This action cannot be undone."
            ),
        )
        await ctx.reply(embed=embed, view=view)
        await view.wait()
        if not view.confirmed:
            return
        if self.bot.logging_repo:
            count = await self.bot.logging_repo.clear_logs(ctx.guild.id, event_type)
            await ctx.send_success("Audit History Purged", f"Cleared **{count}** audit log records from database storage.")

    @commands.command(name="logclear", help="Clear historical audit logs from database.")
    @commands.has_permissions(administrator=True)
    async def logclear_prefix(self, ctx: commands.Context, event_type: Optional[str] = None) -> None:
        await self._execute_logclear(UnifiedContext.from_prefix(ctx), event_type)

    @app_commands.command(name="logclear", description="Clear historical audit logs.")
    @app_commands.describe(event_type="Optional event type to clear")
    @app_commands.default_permissions(administrator=True)
    async def logclear_slash(self, interaction: discord.Interaction, event_type: Optional[str] = None) -> None:
        await self._execute_logclear(UnifiedContext.from_interaction(interaction), event_type)

    # ── 9. Quick Toggles ────────────────────────────────────────────────────

    async def _quick_toggle(self, ctx: UnifiedContext, event: str, label: str, toggle: str) -> None:
        enable = toggle.lower() in ("enable", "true", "on", "yes", "1")
        if self.bot.logging_repo and ctx.guild:
            await self.bot.logging_repo.toggle_event(ctx.guild.id, event, enable)
        status = "ENABLED" if enable else "DISABLED"
        await ctx.send_success("Toggle Updated", f"{label} logging is now **{status}**.")

    @commands.command(name="logmsgdelete", help="Quick toggle for message deletion logging.")
    @commands.has_permissions(administrator=True)
    async def logmsgdelete_prefix(self, ctx: commands.Context, toggle: str) -> None:
        await self._quick_toggle(UnifiedContext.from_prefix(ctx), "msg_delete", "Message Deletions", toggle)

    @app_commands.command(name="logmsgdelete", description="Quick toggle for message deletion logging.")
    @app_commands.describe(toggle="enable or disable")
    @app_commands.default_permissions(administrator=True)
    async def logmsgdelete_slash(self, interaction: discord.Interaction, toggle: str) -> None:
        await self._quick_toggle(UnifiedContext.from_interaction(interaction), "msg_delete", "Message Deletions", toggle)

    @commands.command(name="logmsgedit", help="Quick toggle for message edit logging.")
    @commands.has_permissions(administrator=True)
    async def logmsgedit_prefix(self, ctx: commands.Context, toggle: str) -> None:
        await self._quick_toggle(UnifiedContext.from_prefix(ctx), "msg_edit", "Message Edits", toggle)

    @app_commands.command(name="logmsgedit", description="Quick toggle for message edit logging.")
    @app_commands.describe(toggle="enable or disable")
    @app_commands.default_permissions(administrator=True)
    async def logmsgedit_slash(self, interaction: discord.Interaction, toggle: str) -> None:
        await self._quick_toggle(UnifiedContext.from_interaction(interaction), "msg_edit", "Message Edits", toggle)

    @commands.command(name="logbulkdelete", help="Quick toggle for bulk purge logging.")
    @commands.has_permissions(administrator=True)
    async def logbulkdelete_prefix(self, ctx: commands.Context, toggle: str) -> None:
        await self._quick_toggle(UnifiedContext.from_prefix(ctx), "bulk_delete", "Bulk Purge", toggle)

    @app_commands.command(name="logbulkdelete", description="Quick toggle for bulk purge logging.")
    @app_commands.describe(toggle="enable or disable")
    @app_commands.default_permissions(administrator=True)
    async def logbulkdelete_slash(self, interaction: discord.Interaction, toggle: str) -> None:
        await self._quick_toggle(UnifiedContext.from_interaction(interaction), "bulk_delete", "Bulk Purge", toggle)

    @commands.command(name="logmemberjoin", help="Quick toggle for member join logging.")
    @commands.has_permissions(administrator=True)
    async def logmemberjoin_prefix(self, ctx: commands.Context, toggle: str) -> None:
        await self._quick_toggle(UnifiedContext.from_prefix(ctx), "member_join", "Member Join", toggle)

    @app_commands.command(name="logmemberjoin", description="Quick toggle for member join logging.")
    @app_commands.describe(toggle="enable or disable")
    @app_commands.default_permissions(administrator=True)
    async def logmemberjoin_slash(self, interaction: discord.Interaction, toggle: str) -> None:
        await self._quick_toggle(UnifiedContext.from_interaction(interaction), "member_join", "Member Join", toggle)

    @commands.command(name="logmemberleave", help="Quick toggle for member leave logging.")
    @commands.has_permissions(administrator=True)
    async def logmemberleave_prefix(self, ctx: commands.Context, toggle: str) -> None:
        await self._quick_toggle(UnifiedContext.from_prefix(ctx), "member_leave", "Member Leave", toggle)

    @app_commands.command(name="logmemberleave", description="Quick toggle for member leave logging.")
    @app_commands.describe(toggle="enable or disable")
    @app_commands.default_permissions(administrator=True)
    async def logmemberleave_slash(self, interaction: discord.Interaction, toggle: str) -> None:
        await self._quick_toggle(UnifiedContext.from_interaction(interaction), "member_leave", "Member Leave", toggle)

    @commands.command(name="logvoice", help="Quick toggle for voice join/leave/move logging.")
    @commands.has_permissions(administrator=True)
    async def logvoice_prefix(self, ctx: commands.Context, toggle: str) -> None:
        await self._quick_toggle(UnifiedContext.from_prefix(ctx), "voice_join", "Voice Activity", toggle)

    @app_commands.command(name="logvoice", description="Quick toggle for voice activity logging.")
    @app_commands.describe(toggle="enable or disable")
    @app_commands.default_permissions(administrator=True)
    async def logvoice_slash(self, interaction: discord.Interaction, toggle: str) -> None:
        await self._quick_toggle(UnifiedContext.from_interaction(interaction), "voice_join", "Voice Activity", toggle)

    @commands.command(name="logroles", help="Quick toggle for member role change logging.")
    @commands.has_permissions(administrator=True)
    async def logroles_prefix(self, ctx: commands.Context, toggle: str) -> None:
        await self._quick_toggle(UnifiedContext.from_prefix(ctx), "role_change", "Role Change", toggle)

    @app_commands.command(name="logroles", description="Quick toggle for role change logging.")
    @app_commands.describe(toggle="enable or disable")
    @app_commands.default_permissions(administrator=True)
    async def logroles_slash(self, interaction: discord.Interaction, toggle: str) -> None:
        await self._quick_toggle(UnifiedContext.from_interaction(interaction), "role_change", "Role Change", toggle)

    @commands.command(name="logchannels", help="Quick toggle for channel create/delete logging.")
    @commands.has_permissions(administrator=True)
    async def logchannels_prefix(self, ctx: commands.Context, toggle: str) -> None:
        await self._quick_toggle(UnifiedContext.from_prefix(ctx), "channel_create", "Channel Events", toggle)

    @app_commands.command(name="logchannels", description="Quick toggle for channel event logging.")
    @app_commands.describe(toggle="enable or disable")
    @app_commands.default_permissions(administrator=True)
    async def logchannels_slash(self, interaction: discord.Interaction, toggle: str) -> None:
        await self._quick_toggle(UnifiedContext.from_interaction(interaction), "channel_create", "Channel Events", toggle)

    @commands.command(name="logserver", help="Quick toggle for server configuration logging.")
    @commands.has_permissions(administrator=True)
    async def logserver_prefix(self, ctx: commands.Context, toggle: str) -> None:
        await self._quick_toggle(UnifiedContext.from_prefix(ctx), "server_update", "Server Update", toggle)

    @app_commands.command(name="logserver", description="Quick toggle for server update logging.")
    @app_commands.describe(toggle="enable or disable")
    @app_commands.default_permissions(administrator=True)
    async def logserver_slash(self, interaction: discord.Interaction, toggle: str) -> None:
        await self._quick_toggle(UnifiedContext.from_interaction(interaction), "server_update", "Server Update", toggle)

    @commands.command(name="logstatuschange", help="Quick toggle for member status/presence logging.")
    @commands.has_permissions(administrator=True)
    async def logstatuschange_prefix(self, ctx: commands.Context, toggle: str) -> None:
        await self._quick_toggle(UnifiedContext.from_prefix(ctx), "status_change", "Status Changes", toggle)

    @commands.command(name="loginvites", help="Quick toggle for invite tracking logging.")
    @commands.has_permissions(administrator=True)
    async def loginvites_prefix(self, ctx: commands.Context, toggle: str) -> None:
        await self._quick_toggle(UnifiedContext.from_prefix(ctx), "invite_join", "Invite Tracking", toggle)

    # ── 10. logtest ─────────────────────────────────────────────────────────

    async def _execute_logtest(self, ctx: UnifiedContext, category: str = "server") -> None:
        if not ctx.guild:
            return
        cat = category.lower()
        if cat not in CATEGORY_MAP:
            cat = "server"
        settings = await self.bot.logging_repo.get_settings(ctx.guild.id) if self.bot.logging_repo else {}
        col = CATEGORY_MAP[cat]
        ch_id = settings.get(col)
        if not ch_id:
            await ctx.send_error("Channel Not Set", f"No log channel configured for `{cat}`. Use `!logchannel {cat} #channel`.")
            return

        ch = ctx.guild.get_channel(ch_id)
        if not isinstance(ch, discord.TextChannel):
            await ctx.send_error("Channel Invalid", f"Configured channel ID `{ch_id}` is not a valid text channel.")
            return

        test_embed = discord.Embed(
            title="🧪 KROVEX Logging Test",
            description=f"This is a simulated verification card dispatched to verify `{cat}` audit channel functionality.",
            color=BRAND_COLOR,
            timestamp=datetime.now(timezone.utc),
        )
        test_embed.set_footer(text=f"Dispatched by {ctx.author.name}")
        try:
            await ch.send(embed=test_embed)
            await ctx.send_success("Test Log Sent", f"Dispatched test audit card to {ch.mention}.")
        except Exception as e:
            await ctx.send_error("Send Failed", str(e))

    @commands.command(name="logtest", help="Dispatch a test audit card to verify log channel output.")
    @commands.has_permissions(administrator=True)
    async def logtest_prefix(self, ctx: commands.Context, category: str = "server") -> None:
        await self._execute_logtest(UnifiedContext.from_prefix(ctx), category)

    @app_commands.command(name="logtest", description="Dispatch a test audit card.")
    @app_commands.describe(category="Category: mod, messages, members, server, voice, status, invites")
    @app_commands.default_permissions(administrator=True)
    async def logtest_slash(self, interaction: discord.Interaction, category: str = "server") -> None:
        await self._execute_logtest(UnifiedContext.from_interaction(interaction), category)

    # ── 11. Command Group 'log' ─────────────────────────────────────────────

    @commands.group(name="log", invoke_without_command=True, help="Server audit logging management.")
    @commands.has_permissions(administrator=True)
    async def log_cmd_group(self, ctx: commands.Context) -> None:
        await self._execute_logstatus(UnifiedContext.from_prefix(ctx))

    @log_cmd_group.group(name="manual", invoke_without_command=True, help="Manual logging configuration.")
    @commands.has_permissions(administrator=True)
    async def log_manual_group(self, ctx: commands.Context) -> None:
        await self._execute_logstatus(UnifiedContext.from_prefix(ctx))

    @log_manual_group.command(name="config", help="Manually configure an audit log channel.")
    @commands.has_permissions(administrator=True)
    async def log_manual_config(self, ctx: commands.Context, category: Optional[str] = None, channel: Optional[discord.TextChannel] = None) -> None:
        if category:
            await self._execute_logchannel(UnifiedContext.from_prefix(ctx), category, channel)
        else:
            await self._execute_logstatus(UnifiedContext.from_prefix(ctx))

    @log_cmd_group.command(name="reset", help="Reset all logging channel configuration and toggles. Never deletes historical records.")
    @commands.has_permissions(administrator=True)
    async def log_reset_cmd(self, ctx: commands.Context) -> None:
        await self._execute_logreset(UnifiedContext.from_prefix(ctx))

    @log_cmd_group.command(name="disable", help="Stop all logging while preserving all saved configuration.")
    @commands.has_permissions(administrator=True)
    async def log_disable_cmd(self, ctx: commands.Context) -> None:
        await self._execute_logdisable(UnifiedContext.from_prefix(ctx))

    @log_cmd_group.command(name="enable", help="Re-enable logging using saved configuration.")
    @commands.has_permissions(administrator=True)
    async def log_enable_cmd(self, ctx: commands.Context) -> None:
        await self._execute_logenable(UnifiedContext.from_prefix(ctx))

    # ── 12. Command Group 'logging' (Compatibility & Aliases) ───────────────

    @commands.group(name="logging", invoke_without_command=True, help="Manage server audit logging configuration.")
    @commands.has_permissions(administrator=True)
    async def logging_group(self, ctx: commands.Context) -> None:
        await self._execute_logstatus(UnifiedContext.from_prefix(ctx))

    @logging_group.command(name="setup", help="Configure audit log destination channels for event categories.")
    @commands.has_permissions(administrator=True)
    async def logging_setup(self, ctx: commands.Context, category: str, channel: Optional[discord.TextChannel] = None) -> None:
        await self._execute_logchannel(UnifiedContext.from_prefix(ctx), category, channel)

    @logging_group.command(name="config", help="View all configured log channels and active event toggles.")
    @commands.has_permissions(administrator=True)
    async def logging_config(self, ctx: commands.Context) -> None:
        await self._execute_logstatus(UnifiedContext.from_prefix(ctx))

    @logging_group.command(name="reset", help="Reset logging configuration only. Never deletes historical audit records.")
    @commands.has_permissions(administrator=True)
    async def logging_reset(self, ctx: commands.Context) -> None:
        await self._execute_logreset(UnifiedContext.from_prefix(ctx))

    @logging_group.command(name="enable", help="Enable or toggle logging for a specific event type.")
    @commands.has_permissions(administrator=True)
    async def logging_enable(self, ctx: commands.Context, event_name: str, toggle: str = "enable") -> None:
        await self._execute_logtoggle(UnifiedContext.from_prefix(ctx), event_name, toggle)


async def setup(bot: "DeathBot") -> None:
    await bot.add_cog(Logging(bot))
