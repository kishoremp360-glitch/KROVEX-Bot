"""Real-Time Mention Notification Service for KROVEX.

Monitors gateway messages across all mutual servers, detects user mentions,
and delivers compact, premium notification alerts and DMs with direct jump links.
Enforces multi-tier deduplication, per-guild customization (channels, roles, bots, self-mentions),
and strict channel permission verification.
"""
from __future__ import annotations

import asyncio
import collections
import inspect
import json
import re
from typing import TYPE_CHECKING, Any, Deque, Dict, List, Optional, Set

import discord
from discord import app_commands
from discord.ext import commands

from bot.utils.embeds import EmbedBuilder
from bot.utils.logger import get_logger

if TYPE_CHECKING:
    from bot.core.bot import DeathBot

logger = get_logger("death_bot.services.mentions")
BRAND_COLOR = 0x2B2D31
TOKEN_REGEX = re.compile(r"[a-zA-Z0-9_-]{23,28}\.[a-zA-Z0-9_-]{6,7}\.[a-zA-Z0-9_-]{27,}")


def _sanitize(text: str) -> str:
    """Mask potential bot tokens or credentials from message preview."""
    if not text:
        return ""
    return TOKEN_REGEX.sub("[REDACTED_TOKEN]", text)


class JumpMessageView(discord.ui.View):
    """Interactive link button view directing users to the mentioned message."""

    def __init__(self, jump_url: str) -> None:
        super().__init__(timeout=None)
        self.add_item(
            discord.ui.Button(
                label="Jump to Message",
                url=jump_url,
                style=discord.ButtonStyle.link,
                emoji="🔗",
            )
        )


class MentionService(commands.Cog, name="Mention Notifications"):
    """Event listener and management cog for real-time user mention notifications."""

    def __init__(self, bot: "DeathBot") -> None:
        self.bot = bot
        # Multi-tier deduplication: in-memory bounded cache + async processing lock
        self._processed_messages: Deque[str] = collections.deque(maxlen=3000)
        self._lock = asyncio.Lock()
        from bot.services.mention_burst import MentionBurstDetector
        self.burst_detector = MentionBurstDetector()

    # ── Notification Embed Construction ──────────────────────────────────────

    def _build_mention_embed(
        self,
        message: discord.Message,
        target: Optional[discord.abc.User] = None,
        targets: Optional[List[discord.abc.User]] = None,
    ) -> discord.Embed:
        """Construct the compact, premium KROVEX Mention Alert embed.

        Features:
        - Discord graphite theme with screenshot-matched dark panel styling.
        - NEW MENTION header indicator.
        - Message author avatar used as embed thumbnail (never message attachments).
        - Author display name and handle.
        - Server name, channel name, mentioned user(s).
        - Clean sanitized blockquote preview of message content.
        - Jump to Message direct link.
        - Excludes all server membership indicators, red crosses, green ticks,
          voice details, and redundant server statistics.
        """
        guild = message.guild
        guild_name = guild.name if guild else "Direct Message"

        # Safe author avatar resolution
        author = message.author
        if hasattr(author, "display_avatar") and author.display_avatar:
            author_avatar = author.display_avatar.url
        elif hasattr(author, "default_avatar") and author.default_avatar:
            author_avatar = author.default_avatar.url
        else:
            author_avatar = "https://cdn.discordapp.com/embed/avatars/0.png"

        embed = discord.Embed(
            title="⚡ NEW MENTION",
            color=BRAND_COLOR,
            timestamp=message.created_at,
        )

        # Clear author identity header
        embed.set_author(
            name=f"{author.display_name} (@{author.name})",
            icon_url=author_avatar,
        )

        # Author avatar as thumbnail (never message attachments)
        embed.set_thumbnail(url=author_avatar)

        # Format mentioned targets
        if target:
            target_str = f"{target.mention} (`{target.name}`)"
        elif targets:
            target_str = ", ".join(t.mention for t in targets[:8])
            if len(targets) > 8:
                target_str += f" *(+{len(targets) - 8} more)*"
        else:
            target_str = "*Everyone / Role*"

        channel_str = message.channel.mention if hasattr(message.channel, "mention") else f"#{getattr(message.channel, 'name', 'unknown')}"

        # Clean compact inline fields
        embed.add_field(name="Mentioned", value=target_str, inline=True)
        embed.add_field(name="Server", value=f"**{guild_name}**", inline=True)
        embed.add_field(name="Channel", value=channel_str, inline=True)

        # Message Content Preview (sanitized and bounded)
        content = message.content or ""
        if content:
            clean_text = _sanitize(content.strip())
            if len(clean_text) > 350:
                clean_text = clean_text[:347] + "..."
            embed.add_field(
                name="Original Message",
                value=f"> {clean_text}",
                inline=False,
            )
        elif message.attachments:
            att_names = ", ".join(f"`{a.filename}`" for a in message.attachments[:3])
            embed.add_field(
                name="Original Message",
                value=f"📎 *[Attachment: {att_names}]*",
                inline=False,
            )
        elif message.embeds:
            embed.add_field(
                name="Original Message",
                value="📄 *[Embedded Content]*",
                inline=False,
            )
        else:
            embed.add_field(
                name="Original Message",
                value="*(No text content)*",
                inline=False,
            )

        # Direct Jump Link
        jump_link = (
            message.jump_url
            if hasattr(message, "jump_url")
            else f"https://discord.com/channels/{guild.id if guild else '@me'}/{message.channel.id}/{message.id}"
        )
        embed.add_field(
            name="Direct Link",
            value=f"[Jump to Message]({jump_link})",
            inline=False,
        )

        # Bot identity footer
        bot_icon = self.bot.user.display_avatar.url if self.bot.user else None
        bot_name = getattr(getattr(self.bot, "config", None), "bot_name", "KROVEX")
        embed.set_footer(text=f"{bot_name} • MENTION ALERT", icon_url=bot_icon)
        return embed

    # ── Real-Time Gateway Event Listener ─────────────────────────────────────

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        """Inspect inbound messages for user/role mentions and deliver deduplicated alerts."""
        # 1. Ignore DMs, empty messages, or messages without guild
        if not message.guild or not message.author:
            return

        # 2. Fast in-memory deduplication check
        message_key = f"{message.guild.id}:{message.channel.id}:{message.id}"
        if message_key in self._processed_messages:
            return

        # 3. Fetch guild-level mention settings
        repo = getattr(self.bot, "mention_repo", None)
        guild_settings: Dict[str, Any] = {}
        if repo and hasattr(repo, "get_guild_settings"):
            try:
                res = repo.get_guild_settings(message.guild.id)
                guild_settings = await res if inspect.isawaitable(res) else res
            except Exception as err:
                logger.warning("Could not fetch guild mention settings for %s: %s", message.guild.id, err)

        if not isinstance(guild_settings, dict):
            guild_settings = {}

        # Check guild-wide master toggle (default: enabled)
        if guild_settings and not guild_settings.get("enabled", True):
            return

        # Check author bot status
        ignore_bots = guild_settings.get("ignore_bot_messages", True) if guild_settings else True
        if ignore_bots and message.author.bot:
            return

        # Check ignored channels
        raw_ignored_ch = guild_settings.get("ignored_channel_ids", []) if guild_settings else []
        ignored_channels = set(raw_ignored_ch) if isinstance(raw_ignored_ch, (list, set, tuple)) else set()
        if message.channel.id in ignored_channels:
            return

        # Check ignored roles on message author
        raw_ignored_rl = guild_settings.get("ignored_role_ids", []) if guild_settings else []
        ignored_roles = set(raw_ignored_rl) if isinstance(raw_ignored_rl, (list, set, tuple)) else set()
        if ignored_roles and hasattr(message.author, "roles"):
            author_role_ids = {r.id for r in message.author.roles}
            if author_role_ids.intersection(ignored_roles):
                return

        # 4. Target Resolution & Deduplication
        notify_direct = guild_settings.get("notify_direct_mentions", True) if guild_settings else True
        notify_roles = guild_settings.get("notify_role_mentions", True) if guild_settings else True
        notify_everyone = guild_settings.get("notify_everyone_mentions", False) if guild_settings else False
        ignore_self = guild_settings.get("ignore_self_mentions", True) if guild_settings else True

        candidate_targets: Dict[int, discord.Member | discord.User] = {}

        # Direct mentions
        if notify_direct and message.mentions:
            for m in message.mentions:
                candidate_targets[m.id] = m

        # Role mentions
        if notify_roles and hasattr(message, "role_mentions") and message.role_mentions:
            for role in message.role_mentions:
                # Include members cached in the guild role
                if hasattr(role, "members") and role.members:
                    for rm in role.members:
                        candidate_targets[rm.id] = rm

        # Filter candidates:
        # - Remove message author if ignore_self is True
        # - Remove bots
        eligible_targets: List[discord.Member | discord.User] = []
        for user_id, user_obj in candidate_targets.items():
            if ignore_self and user_id == message.author.id:
                continue
            if getattr(user_obj, "bot", False):
                continue
            eligible_targets.append(user_obj)

        # If no eligible targets found and no everyone mention to alert, exit
        if not eligible_targets and not (notify_everyone and getattr(message, "mention_everyone", False)):
            return

        # Mark in-memory message key as processed
        self._processed_messages.append(message_key)

        jump_url = (
            message.jump_url
            if hasattr(message, "jump_url")
            else f"https://discord.com/channels/{message.guild.id}/{message.channel.id}/{message.id}"
        )

        # 5. Route to Server Destination Channel (if configured)
        dest_channel_id = guild_settings.get("destination_channel_id") if guild_settings else None
        if dest_channel_id:
            dest_channel = message.guild.get_channel(dest_channel_id)
            if dest_channel and hasattr(dest_channel, "send"):
                # Persistent deduplication for destination channel:
                # Guarantees exactly ONE post per message in destination channel even with multiple targets
                can_post = True
                if repo and hasattr(repo, "record_event"):
                    rec_res = repo.record_event(
                        guild_id=message.guild.id,
                        channel_id=message.channel.id,
                        message_id=message.id,
                        target_id=0,
                    )
                    can_post = bool(await rec_res if inspect.isawaitable(rec_res) else rec_res)

                if can_post:
                    try:
                        dest_embed = self._build_mention_embed(
                            message=message,
                            targets=eligible_targets if eligible_targets else None,
                        )
                        view = JumpMessageView(jump_url=jump_url)
                        await dest_channel.send(embed=dest_embed, view=view)
                        logger.info(
                            "Dispatched mention alert for msg %s to channel #%s in guild %s",
                            message.id,
                            dest_channel.name,
                            message.guild.id,
                        )
                    except discord.Forbidden:
                        logger.debug("Cannot post mention alert to channel %s: Missing permissions", dest_channel_id)
                    except Exception as err:
                        logger.warning("Error posting mention alert to destination channel %s: %s", dest_channel_id, err)

        # 6. Route DMs to Individual Mentioned Users (if enabled)
        dm_alerts_enabled = guild_settings.get("dm_alerts_enabled", True) if guild_settings else True
        if not dm_alerts_enabled:
            return

        for target in eligible_targets:
            # A. Permission check: Ensure target has view/read permissions for source channel
            if isinstance(message.channel, (discord.TextChannel, discord.Thread, discord.VoiceChannel, discord.StageChannel)):
                perms = message.channel.permissions_for(target) if isinstance(target, discord.Member) else None
                if perms is not None:
                    can_read = getattr(perms, "read_messages", None)
                    if can_read is None:
                        can_read = getattr(perms, "view_channel", True)
                    if not can_read:
                        logger.debug("Skipping mention DM for %s: channel %s is not readable", target.id, message.channel.id)
                        continue

            # B. Opt-out check: Verify user has not disabled personal mention DMs
            if repo and hasattr(repo, "is_enabled"):
                try:
                    user_en_res = repo.is_enabled(target.id)
                    is_enabled = bool(await user_en_res if inspect.isawaitable(user_en_res) else user_en_res)
                    if not is_enabled:
                        logger.debug("Skipping mention DM for %s: notifications disabled in settings", target.id)
                        continue
                except Exception as err:
                    logger.warning("Error checking mention notification status for %s: %s", target.id, err)

            # C. Atomic Persistent Deduplication check per (guild, channel, message, target)
            if repo and hasattr(repo, "record_event"):
                rec_res = repo.record_event(
                    guild_id=message.guild.id,
                    channel_id=message.channel.id,
                    message_id=message.id,
                    target_id=target.id,
                )
                is_fresh = bool(await rec_res if inspect.isawaitable(rec_res) else rec_res)
                if not is_fresh:
                    logger.debug("Duplicate mention event suppressed for user %s on message %s", target.id, message.id)
                    continue

            # D. Construct user-specific compact embed
            embed = self._build_mention_embed(message=message, target=target)
            view = JumpMessageView(jump_url=jump_url)

            # E. Deliver DM via Centralized Rate-Limited Queue or direct fallback
            queue_service = getattr(self.bot, "dm_queue_service", None)
            idempotency_key = f"mention:{message.guild.id}:{message.channel.id}:{message.id}:{target.id}"

            if queue_service and hasattr(queue_service, "enqueue"):
                await queue_service.enqueue(
                    recipient_id=target.id,
                    guild_id=message.guild.id,
                    message_type="mention",
                    embed=embed,
                    idempotency_key=idempotency_key,
                )
                logger.info("Enqueued mention DM for %s for message %s in guild %s", target.id, message.id, message.guild.id)
            else:
                try:
                    await target.send(embed=embed, view=view)
                    logger.info("Sent direct mention DM to %s for message %s in guild %s", target.id, message.id, message.guild.id)
                except discord.Forbidden:
                    logger.debug("Cannot send mention DM to %s: DMs are disabled or blocked", target.id)
                except discord.HTTPException as err:
                    logger.warning("HTTP error sending mention DM to %s: %s", target.id, err)
                except Exception as err:
                    logger.error("Unexpected error delivering mention DM to %s: %s", target.id, err)

    # =========================================================================
    # COMMANDS: PREFERENCES & GUILD CONFIGURATION
    # =========================================================================

    mentions_slash = app_commands.Group(
        name="mentions",
        description="Configure KROVEX Real-Time Mention Notification settings",
        default_permissions=discord.Permissions(manage_guild=True),
        guild_only=True,
    )

    @mentions_slash.command(name="settings", description="View current mention notification settings for this server")
    async def mentions_settings(self, interaction: discord.Interaction) -> None:
        """Display current mention alert configuration."""
        repo = getattr(self.bot, "mention_repo", None)
        if not repo or not interaction.guild:
            await interaction.response.send_message("❌ Mention notification repository unavailable.", ephemeral=True)
            return

        guild_settings = await repo.get_guild_settings(interaction.guild.id)
        user_enabled = await repo.is_enabled(interaction.user.id)

        dest_id = guild_settings.get("destination_channel_id")
        dest_str = f"<#{dest_id}>" if dest_id else "`None (DM Only)`"

        ignored_chs = guild_settings.get("ignored_channel_ids", [])
        ch_str = ", ".join(f"<#{c}>" for c in ignored_chs) if ignored_chs else "`None`"

        ignored_rls = guild_settings.get("ignored_role_ids", [])
        rl_str = ", ".join(f"<@&{r}>" for r in ignored_rls) if ignored_rls else "`None`"

        embed = discord.Embed(
            title=f"🔔 Mention Notification Settings • {interaction.guild.name}",
            color=BRAND_COLOR,
        )
        embed.add_field(name="Server Alerts Enabled", value="🟢 Yes" if guild_settings.get("enabled", True) else "🔴 No", inline=True)
        embed.add_field(name="DM Alerts Enabled", value="🟢 Yes" if guild_settings.get("dm_alerts_enabled", True) else "🔴 No", inline=True)
        embed.add_field(name="Destination Channel", value=dest_str, inline=True)
        embed.add_field(name="Direct Mentions", value="🟢 Yes" if guild_settings.get("notify_direct_mentions", True) else "🔴 No", inline=True)
        embed.add_field(name="Role Mentions", value="🟢 Yes" if guild_settings.get("notify_role_mentions", True) else "🔴 No", inline=True)
        embed.add_field(name="Everyone Mentions", value="🟢 Yes" if guild_settings.get("notify_everyone_mentions", False) else "🔴 No", inline=True)
        embed.add_field(name="Ignore Bots", value="🟢 Yes" if guild_settings.get("ignore_bot_messages", True) else "🔴 No", inline=True)
        embed.add_field(name="Ignore Self-Mentions", value="🟢 Yes" if guild_settings.get("ignore_self_mentions", True) else "🔴 No", inline=True)
        embed.add_field(name="Your Personal DM Status", value="🟢 Active" if user_enabled else "🔴 Paused", inline=True)
        embed.add_field(name="Ignored Channels", value=ch_str, inline=False)
        embed.add_field(name="Ignored Roles", value=rl_str, inline=False)
        embed.set_footer(text="Use /mentions commands to adjust preferences.")
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @mentions_slash.command(name="channel", description="Set or clear the notification destination channel")
    @app_commands.describe(channel="Target channel to receive mention alerts (leave empty to clear)")
    async def mentions_channel(self, interaction: discord.Interaction, channel: Optional[discord.TextChannel] = None) -> None:
        """Configure notification destination channel."""
        repo = getattr(self.bot, "mention_repo", None)
        if not repo or not interaction.guild:
            await interaction.response.send_message("❌ Mention notification repository unavailable.", ephemeral=True)
            return

        channel_id = channel.id if channel else None
        await repo.update_guild_settings(interaction.guild.id, destination_channel_id=channel_id)

        if channel:
            embed = EmbedBuilder.success(
                title="Mention Destination Configured",
                description=f"Server mention alerts will now be routed to {channel.mention}.",
            )
        else:
            embed = EmbedBuilder.warning(
                title="Mention Destination Cleared",
                description="Server mention destination channel has been cleared. Alerts will deliver via DMs only.",
            )
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @mentions_slash.command(name="toggle", description="Enable or disable mention notifications for the server or DMs")
    @app_commands.describe(scope="Whether to toggle the server alert system or personal DMs")
    @app_commands.choices(scope=[
        app_commands.Choice(name="Server Alerts", value="server"),
        app_commands.Choice(name="Direct Messages (DMs)", value="dm"),
    ])
    async def mentions_toggle(self, interaction: discord.Interaction, scope: str) -> None:
        """Toggle server or DM alerts."""
        repo = getattr(self.bot, "mention_repo", None)
        if not repo or not interaction.guild:
            await interaction.response.send_message("❌ Repository unavailable.", ephemeral=True)
            return

        settings = await repo.get_guild_settings(interaction.guild.id)
        if scope == "server":
            new_val = not settings.get("enabled", True)
            await repo.update_guild_settings(interaction.guild.id, enabled=new_val)
            desc = f"Server mention alerts are now **{'Enabled' if new_val else 'Disabled'}**."
        else:
            new_val = not settings.get("dm_alerts_enabled", True)
            await repo.update_guild_settings(interaction.guild.id, dm_alerts_enabled=new_val)
            desc = f"Server mention DMs are now **{'Enabled' if new_val else 'Disabled'}**."

        embed = EmbedBuilder.info(title="Settings Updated", description=desc)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @mentions_slash.command(name="ignore_channel", description="Add or remove a channel from the mention ignore list")
    @app_commands.describe(channel="Channel to ignore or unignore", action="Add to ignore or remove from ignore")
    @app_commands.choices(action=[
        app_commands.Choice(name="Add (Ignore)", value="add"),
        app_commands.Choice(name="Remove (Unignore)", value="remove"),
    ])
    async def mentions_ignore_channel(self, interaction: discord.Interaction, channel: discord.TextChannel, action: str) -> None:
        """Ignore or unignore a channel."""
        repo = getattr(self.bot, "mention_repo", None)
        if not repo or not interaction.guild:
            await interaction.response.send_message("❌ Repository unavailable.", ephemeral=True)
            return

        settings = await repo.get_guild_settings(interaction.guild.id)
        ignored = set(settings.get("ignored_channel_ids", []))
        if action == "add":
            ignored.add(channel.id)
            desc = f"{channel.mention} added to ignored channels."
        else:
            ignored.discard(channel.id)
            desc = f"{channel.mention} removed from ignored channels."

        await repo.update_guild_settings(interaction.guild.id, ignored_channel_ids=list(ignored))
        await interaction.response.send_message(embed=EmbedBuilder.success("Channel List Updated", desc), ephemeral=True)

    @mentions_slash.command(name="ignore_role", description="Add or remove a role from the mention ignore list")
    @app_commands.describe(role="Role to ignore or unignore", action="Add to ignore or remove from ignore")
    @app_commands.choices(action=[
        app_commands.Choice(name="Add (Ignore)", value="add"),
        app_commands.Choice(name="Remove (Unignore)", value="remove"),
    ])
    async def mentions_ignore_role(self, interaction: discord.Interaction, role: discord.Role, action: str) -> None:
        """Ignore or unignore a role."""
        repo = getattr(self.bot, "mention_repo", None)
        if not repo or not interaction.guild:
            await interaction.response.send_message("❌ Repository unavailable.", ephemeral=True)
            return

        settings = await repo.get_guild_settings(interaction.guild.id)
        ignored = set(settings.get("ignored_role_ids", []))
        if action == "add":
            ignored.add(role.id)
            desc = f"{role.mention} added to ignored roles."
        else:
            ignored.discard(role.id)
            desc = f"{role.mention} removed from ignored roles."

        await repo.update_guild_settings(interaction.guild.id, ignored_role_ids=list(ignored))
        await interaction.response.send_message(embed=EmbedBuilder.success("Role List Updated", desc), ephemeral=True)

    @mentions_slash.command(name="options", description="Configure mention detection filters")
    @app_commands.describe(
        notify_roles="Alert on role mentions",
        notify_everyone="Alert on @everyone / @here mentions (admin opt-in)",
        ignore_bots="Ignore mentions generated by bot accounts",
        ignore_self="Ignore self-mentions",
    )
    async def mentions_options(
        self,
        interaction: discord.Interaction,
        notify_roles: Optional[bool] = None,
        notify_everyone: Optional[bool] = None,
        ignore_bots: Optional[bool] = None,
        ignore_self: Optional[bool] = None,
    ) -> None:
        """Update mention detection filters."""
        repo = getattr(self.bot, "mention_repo", None)
        if not repo or not interaction.guild:
            await interaction.response.send_message("❌ Repository unavailable.", ephemeral=True)
            return

        updates: Dict[str, Any] = {}
        if notify_roles is not None:
            updates["notify_role_mentions"] = notify_roles
        if notify_everyone is not None:
            updates["notify_everyone_mentions"] = notify_everyone
        if ignore_bots is not None:
            updates["ignore_bot_messages"] = ignore_bots
        if ignore_self is not None:
            updates["ignore_self_mentions"] = ignore_self

        if not updates:
            await interaction.response.send_message("ℹ️ No configuration options provided to update.", ephemeral=True)
            return

        await repo.update_guild_settings(interaction.guild.id, **updates)
        desc = "\n".join(f"• **{k.replace('_', ' ').title()}:** `{v}`" for k, v in updates.items())
        await interaction.response.send_message(
            embed=EmbedBuilder.success("Filters Updated", f"Updated mention detection options:\n\n{desc}"),
            ephemeral=True,
        )

    # ── Backward-Compatible Prefix Commands ──────────────────────────────────

    @commands.command(name="mentionnotifs", aliases=["mentions", "mentionnotify"])
    async def mentionnotifs_prefix(self, ctx: commands.Context, state: Optional[str] = None) -> None:
        """Toggle personal real-time mention DM notifications.

        Usage:
            ,mentionnotifs
            ,mentionnotifs enable
            ,mentionnotifs disable
            ,mentionnotifs status
        """
        repo = getattr(self.bot, "mention_repo", None)
        if not repo:
            await ctx.send("❌ Mention notification database service is currently unavailable.")
            return

        user_id = ctx.author.id
        current = await repo.is_enabled(user_id)

        if state is None:
            new_state = await repo.toggle(user_id)
            if new_state:
                embed = EmbedBuilder.success(
                    "Mention Notifications Enabled",
                    "You will now receive a direct message whenever you are mentioned in any server where KROVEX is active.",
                )
            else:
                embed = EmbedBuilder.warning(
                    "Mention Notifications Disabled",
                    "You will no longer receive direct messages when you are mentioned.",
                )
            await ctx.send(embed=embed)
            return

        state_lower = state.lower().strip()
        if state_lower in ("enable", "on", "yes", "true", "1"):
            await repo.set_enabled(user_id, True)
            embed = EmbedBuilder.success(
                "Mention Notifications Enabled",
                "You will now receive a direct message whenever you are mentioned in any server where KROVEX is active.",
            )
            await ctx.send(embed=embed)
        elif state_lower in ("disable", "off", "no", "false", "0"):
            await repo.set_enabled(user_id, False)
            embed = EmbedBuilder.warning(
                "Mention Notifications Disabled",
                "You will no longer receive direct messages when you are mentioned.",
            )
            await ctx.send(embed=embed)
        elif state_lower in ("status", "check", "info"):
            status_text = "**Enabled** 🔔 (You will receive DMs)" if current else "**Disabled** 🔕 (DMs paused)"
            embed = EmbedBuilder.info(
                "Mention Notification Status",
                f"Your personal real-time mention notifications are currently: {status_text}\n\n"
                f"Use `{ctx.prefix}mentionnotifs` to toggle or `{ctx.prefix}mentionnotifs [enable|disable]` to change.",
            )
            await ctx.send(embed=embed)
        else:
            await ctx.send(f"❌ Unknown option `{state}`. Usage: `{ctx.prefix}mentionnotifs [enable|disable|status]`")


async def setup(bot: "DeathBot") -> None:
    """Extension entry point for MentionService."""
    await bot.add_cog(MentionService(bot))
