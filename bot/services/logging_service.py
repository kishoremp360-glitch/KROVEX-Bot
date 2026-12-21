"""Advanced Event Logging Service for KROVEX.

Monitors gateway events and emits structured audit cards to designated log channels.
Never logs bot tokens, passwords, or credentials.
Supports Voice, Status/Presence, Invites, Messages, Members, Roles, Channels, and Server logs.
"""
from __future__ import annotations

import asyncio
import inspect
import json
import re
import time
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Set, Tuple, Union

import discord
from discord import app_commands
from discord.ext import commands

from bot.utils.embeds import EmbedBuilder
from bot.utils.logger import get_logger

if TYPE_CHECKING:
    from bot.core.bot import DeathBot

logger = get_logger("death_bot.services.logging")
BRAND_COLOR = 0x8B5CF6

from bot.services.logging_manifest import LOG_CHANNEL_MANIFEST, NEW_TO_LEGACY_CHANNEL_MAP

# Dedicated destinations for every supported event type.
EVENT_CHANNEL_MAP = {
    "msg_delete": "message-delete-logs",
    "msg_edit": "message-edit-logs",
    "bulk_delete": "bulk-delete-logs",
    "member_join": "member-join-logs",
    "member_leave": "member-leave-logs",
    "member_update": "member-update-logs",
    "nick_change": "nickname-change-logs",
    "role_change": "role-add-logs",
    "role_add": "role-add-logs",
    "role_remove": "role-remove-logs",
    "role_create": "role-create-logs",
    "role_delete": "role-delete-logs",
    "role_update": "role-update-logs",
    "role_permissions_update": "permission-change-logs",
    "status_change": "bot-status-logs",
    "voice_join": "voice-join-logs",
    "voice_leave": "voice-leave-logs",
    "voice_move": "voice-move-logs",
    "voice_mute": "voice-mute-logs",
    "voice_deafen": "voice-deafen-logs",
    "voice_disconnect": "voice-disconnect-logs",
    "voice_stream": "voice-stream-logs",
    "channel_create": "channel-create-logs",
    "channel_delete": "channel-delete-logs",
    "server_update": "server-update-logs",
    "channel_update": "channel-update-logs",
    "channel_permission_update": "channel-permission-logs",
    "invite_create": "invite-create-logs",
    "invite_delete": "invite-delete-logs",
    "boost_change": "boost-logs",
    "emoji_update": "emoji-logs",
    "sticker_update": "sticker-logs",
    "scheduled_event": "event-logs",
    "stage_event": "stage-logs",
    "stage_update": "stage-logs",
    "failed_app_command": "failed-command-logs",
    "message_pin": "message-pin-logs",
    "message_unpin": "message-unpin-logs",
    "attachment": "attachment-logs",
    "bot_command": "bot-command-logs",
    "slash_command": "slash-command-logs",
    "username_change": "username-change-logs",
    "avatar_change": "avatar-change-logs",
    "failed_command": "failed-command-logs",
    "mod_action": "mod-action-logs",
    "warning": "warning-logs",
    "kick": "kick-logs",
    "ban": "ban-logs",
    "unban": "unban-logs",
    "timeout": "timeout-logs",
    "purge": "purge-logs",
    "anti_nuke": "anti-nuke-logs",
    "anti_raid": "anti-raid-logs",
    "anti_spam": "anti-spam-logs",
    "suspicious_account": "suspicious-account-logs",
    "webhook_security": "webhook-security-logs",
    "quarantine": "quarantine-logs",
    "security_incident": "security-incident-logs",
    "automod": "automod-logs",
    "verification": "verification-logs",
    "welcome": "welcome-logs",
    "ticket": "ticket-logs",
    "giveaway": "giveaway-logs",
    "music_play": "music-play-logs",
    "music_skip": "music-skip-logs",
    "music_stop": "music-stop-logs",
    "music_queue": "music-queue-logs",
    "music_error": "music-error-logs",
    "bot_startup": "bot-startup-logs",
    "bot_shutdown": "bot-shutdown-logs",
    "bot_error": "bot-error-logs",
    "database": "database-logs",
    "backup": "backup-logs",
    "vault": "vault-logs",
    "api": "api-logs",
    "performance": "performance-logs",
    "dashboard_login": "dashboard-login-logs",
    "dashboard_settings": "dashboard-settings-logs",
    "dashboard_admin": "dashboard-admin-logs",
    "dashboard_security": "dashboard-security-logs",
}

TOKEN_REGEX = re.compile(r"[a-zA-Z0-9_-]{23,28}\.[a-zA-Z0-9_-]{6,7}\.[a-zA-Z0-9_-]{27,}")


def _sanitize(text: str) -> str:
    """Mask potential bot tokens or credentials from message logs."""
    if not text:
        return ""
    return TOKEN_REGEX.sub("[REDACTED_TOKEN]", text)


def _format_time_ago(dt: Optional[datetime]) -> str:
    """Format duration into natural phrases like '5 days, 1 hour and 39 minutes'."""
    if dt is None:
        return "Unknown"
    now = datetime.now(timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    diff = now - dt
    total_seconds = max(0, int(diff.total_seconds()))
    days, rem = divmod(total_seconds, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, seconds = divmod(rem, 60)

    parts = []
    if days > 0:
        parts.append(f"{days} day{'s' if days != 1 else ''}")
    if hours > 0:
        parts.append(f"{hours} hour{'s' if hours != 1 else ''}")
    if minutes > 0:
        parts.append(f"{minutes} minute{'s' if minutes != 1 else ''}")
    if not parts or (len(parts) < 2 and seconds > 0):
        parts.append(f"{seconds} second{'s' if seconds != 1 else ''}")

    if len(parts) == 1:
        return parts[0]
    elif len(parts) == 2:
        return f"{parts[0]} and {parts[1]}"
    else:
        return f"{', '.join(parts[:-1])} and {parts[-1]}"


def _get_ordinal(n: int) -> str:
    """Convert number to ordinal string (1st, 2nd, 3rd, 5th, etc.)."""
    if 11 <= (n % 100) <= 13:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def _human_permission_name(name: str) -> str:
    """Convert a discord.py permission attribute name to a readable label."""
    return str(name).replace("_", " ").strip().title()


def _diff_permissions(before: discord.Permissions, after: discord.Permissions) -> tuple[list[str], list[str]]:
    """Return (added, removed) readable permission names between two permission sets."""
    added: list[str] = []
    removed: list[str] = []
    for perm_name, before_value in before:
        after_value = getattr(after, perm_name, before_value)
        if before_value == after_value:
            continue
        label = _human_permission_name(perm_name)
        if after_value and not before_value:
            added.append(label)
        elif before_value and not after_value:
            removed.append(label)
        else:
            # Defensive fallback; should not happen for boolean permissions.
            changed_to = "Enabled" if after_value else "Disabled"
            added.append(f"{label} ({changed_to})")
    # Deduplicate while preserving order
    def _dedupe(items: list[str]) -> list[str]:
        seen: set[str] = set()
        out: list[str] = []
        for item in items:
            if item in seen:
                continue
            seen.add(item)
            out.append(item)
        return out
    return _dedupe(added), _dedupe(removed)


def _safe_role_name(role: Optional[discord.Role], guild: Optional[discord.Guild] = None) -> str:
    """Return a safe human-readable role name without raw IDs."""
    if role is None:
        return "Unknown Role"
    guild_obj = guild or getattr(role, "guild", None)
    default_role = getattr(guild_obj, "default_role", None) if guild_obj else None
    if default_role is not None and getattr(role, "id", None) == getattr(default_role, "id", None):
        return "@everyone"
    name = getattr(role, "name", None)
    if isinstance(name, str) and name.strip():
        return name.strip()
    return "Unknown Role"


def _format_permission_change_lines(added: list[str], removed: list[str], *, max_items: int = 20) -> tuple[str, str]:
    def _fmt(items: list[str]) -> str:
        if not items:
            return "- None"
        shown = items[:max_items]
        lines = [f"- {item}" for item in shown]
        remaining = len(items) - len(shown)
        if remaining > 0:
            lines.append(f"- ... and {remaining} more")
        return "\n".join(lines)
    return _fmt(added), _fmt(removed)


def _safe_overwrite_target_name(target: object, guild: Optional[discord.Guild] = None) -> str:
    if isinstance(target, discord.Role):
        return _safe_role_name(target, guild)
    name = getattr(target, "name", None)
    if isinstance(name, str) and name.strip():
        return name.strip()
    return "Unknown Target"


def _diff_overwrite_permissions(before: Optional[discord.PermissionOverwrite], after: Optional[discord.PermissionOverwrite]) -> tuple[list[str], list[str]]:
    """Return (allowed/granted changes, denied/removed changes) as readable lines."""
    before = before or discord.PermissionOverwrite()
    after = after or discord.PermissionOverwrite()
    added: list[str] = []
    removed: list[str] = []
    keys = set(dict(before).keys()) | set(dict(after).keys())
    for perm_name in sorted(keys):
        b = dict(before).get(perm_name)
        a = dict(after).get(perm_name)
        if b == a:
            continue
        label = _human_permission_name(perm_name)
        if a is True:
            added.append(f"{label} (Allowed)")
        elif a is False:
            added.append(f"{label} (Denied)")
        else:
            # cleared / reset to inherit
            if b is True:
                removed.append(f"{label} (Allowed -> Inherit)")
            elif b is False:
                removed.append(f"{label} (Denied -> Inherit)")
            else:
                removed.append(f"{label} (Reset)")
    return _dedupe_strings(added), _dedupe_strings(removed)


def _dedupe_strings(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if item in seen:
            continue
        seen.add(item)
        out.append(item)
    return out


class LoggingService(commands.Cog):
    """Event listener service dispatching audit logs to configured channels."""

    def __init__(self, bot: "DeathBot") -> None:
        self.bot = bot
        self._status_cooldowns: Dict[int, float] = {}  # user_id -> last_log_timestamp
        self._invite_cache: Dict[int, Dict[str, int]] = {}  # guild_id -> {invite_code: uses}
        self._recent_events: Dict[str, float] = {}  # event_dedup_key -> timestamp
        self._startup_logged = False
        self._outbox_task: Optional[asyncio.Task] = None
        self._outbox_lock = asyncio.Lock()
        self._last_performance_emit = 0.0

    def _is_duplicate_event(self, key: str, window: float = 3.0) -> bool:
        """Check and record event key in sliding deduplication window to suppress spam."""
        now = time.time()
        if len(self._recent_events) > 1000:
            self._recent_events = {k: ts for k, ts in self._recent_events.items() if now - ts < 60.0}

        last_ts = self._recent_events.get(key, 0.0)
        if now - last_ts < window:
            return True
        self._recent_events[key] = now
        return False

    async def _format_user(
        self,
        user_or_id: Any,
        guild: Optional[discord.Guild] = None,
    ) -> Tuple[str, str]:
        """
        Resolve user display name according to priority:
        1. Server nickname (member.display_name)
        2. Global display name (user.global_name)
        3. Username (user.name)
        Fallback: ('Unknown User', '@unknown')
        Returns: (display_name, handle)
        """
        member: Optional[discord.Member] = None
        user: Optional[Union[discord.User, discord.Member]] = None

        if isinstance(user_or_id, discord.Member):
            member = user_or_id
            user = user_or_id
        elif isinstance(user_or_id, discord.User):
            user = user_or_id
            if guild:
                member = guild.get_member(user.id)
        elif isinstance(user_or_id, int):
            if guild:
                member = guild.get_member(user_or_id)
            if not member and hasattr(self.bot, "get_user"):
                user = self.bot.get_user(user_or_id)
                if not user and hasattr(self.bot, "fetch_user"):
                    try:
                        user = await self.bot.fetch_user(user_or_id)
                    except Exception:
                        user = None
        else:
            return "Unknown User", "@unknown"

        display_name: str = "Unknown User"
        handle: str = "@unknown"

        if member:
            display_name = member.display_name
            handle = f"@{member.name}"
        elif user:
            display_name = getattr(user, "global_name", None) or user.name
            handle = f"@{user.name}"

        return display_name, handle

    async def _is_channel_ignored(self, guild: discord.Guild, channel: Optional[discord.abc.GuildChannel]) -> bool:
        """Check if channel is an active audit log channel or matches an ignore filter."""
        if not channel or not hasattr(self.bot, "logging_repo") or not self.bot.logging_repo:
            return False

        # 1. Protect all active log channels from self-logging loops
        try:
            settings = await self.bot.logging_repo.get_settings(guild.id)
            log_channels = {
                settings.get("mod_log_channel"),
                settings.get("message_log_channel"),
                settings.get("member_log_channel"),
                settings.get("server_log_channel"),
                settings.get("voice_log_channel"),
                settings.get("status_log_channel"),
                settings.get("invite_log_channel"),
            }
            manifest_channels = {
                name for names in LOG_CHANNEL_MANIFEST.values() for name in names
            }
            manifest_categories = {f"{key.upper()} LOGS" for key in LOG_CHANNEL_MANIFEST}
            if (
                channel.id in log_channels
                or channel.name in manifest_channels
                or channel.name in manifest_categories
            ):
                return True
        except Exception:
            pass

        # 2. Check explicit database filters
        try:
            filters = await self.bot.logging_repo.get_filters(guild.id)
            ignored_ids = {int(f["target"]) for f in filters if f.get("filter_type") == "channel" and str(f.get("target", "")).isdigit()}
            if channel.id in ignored_ids:
                return True
        except Exception:
            pass

        return False

    async def _get_channel(
        self,
        guild: discord.Guild,
        category: str,
        event_name: Optional[str] = None,
    ) -> Optional[discord.TextChannel]:
        """Resolve a dedicated event destination, falling back to legacy settings."""
        if not hasattr(self.bot, "logging_repo") or not self.bot.logging_repo:
            return None

        channel_name = EVENT_CHANNEL_MAP.get(event_name or "")
        if event_name and not channel_name:
            logger.warning(
                "Unmapped audit event '%s' for guild %s; falling back to category '%s'",
                event_name, guild.id, category,
            )
        if channel_name:
            destinations: Dict[str, Any] = {}
            get_destinations = getattr(self.bot.logging_repo, "get_channel_destinations", None)
            if callable(get_destinations):
                try:
                    destination_result = get_destinations(guild.id)
                    if inspect.isawaitable(destination_result):
                        destinations = await destination_result
                    elif isinstance(destination_result, dict):
                        destinations = destination_result
                    if isinstance(destinations, dict):
                        record = destinations.get(channel_name, {})
                        channel_id = record.get("channel_id") if isinstance(record, dict) else None
                        if channel_id:
                            saved_channel = guild.get_channel(int(channel_id))
                            if isinstance(saved_channel, discord.TextChannel):
                                return saved_channel
                except Exception:
                    logger.exception("Could not read saved log destination %s for guild %s", channel_name, guild.id)
            guild_text_channels = getattr(guild, "text_channels", [])
            channel = discord.utils.get(guild_text_channels, name=channel_name) if isinstance(guild_text_channels, (list, tuple)) else None
            if isinstance(channel, discord.TextChannel):
                return channel
            legacy_name = NEW_TO_LEGACY_CHANNEL_MAP.get(channel_name)
            if legacy_name:
                if isinstance(destinations, dict):
                    legacy_rec = destinations.get(legacy_name, {})
                    legacy_id = legacy_rec.get("channel_id") if isinstance(legacy_rec, dict) else None
                    if legacy_id:
                        saved_legacy = guild.get_channel(int(legacy_id))
                        if isinstance(saved_legacy, discord.TextChannel):
                            return saved_legacy
                legacy_ch = discord.utils.get(guild_text_channels, name=legacy_name) if isinstance(guild_text_channels, (list, tuple)) else None
                if isinstance(legacy_ch, discord.TextChannel):
                    return legacy_ch

        settings = await self.bot.logging_repo.get_settings(guild.id)
        field_map = {
            "messages": "message_log_channel",
            "members": "member_log_channel",
            "voice": "voice_log_channel",
            "server": "server_log_channel",
            "mod": "mod_log_channel",
            "status": "status_log_channel",
            "invites": "invite_log_channel",
        }
        col = field_map.get(category, "server_log_channel")
        ch_id = settings.get(col) or settings.get("server_log_channel") or settings.get("mod_log_channel")
        if ch_id:
            ch = guild.get_channel(ch_id)
            if isinstance(ch, discord.TextChannel):
                return ch
        return None
    async def _is_event_enabled(self, guild_id: int, event_name: str) -> bool:
        if hasattr(self.bot, "logging_repo") and self.bot.logging_repo:
            if not await self.bot.logging_repo.is_logging_enabled(guild_id):
                return False
            return await self.bot.logging_repo.is_event_enabled(guild_id, event_name)
        return True

    async def _is_silent_notifications(self, guild_id: int) -> bool:
        repo = getattr(self.bot, "logging_repo", None)
        get_settings = getattr(repo, "get_settings", None) if repo else None
        if not callable(get_settings):
            return False
        try:
            res = get_settings(guild_id)
            if inspect.isawaitable(res):
                res = await res
            if isinstance(res, dict):
                return bool(res.get("silent_notifications", 0))
        except Exception:
            pass
        return False

    async def _emit_log(
        self,
        guild: discord.Guild,
        category: str,
        event_name: str,
        embed: discord.Embed,
        details: str,
        actor_id: Optional[int] = None,
        target_id: Optional[int] = None,
    ) -> None:
        """Helper to send log embed and record to database."""
        if not await self._is_event_enabled(guild.id, event_name):
            return

        # Ensure consistent KROVEX Cyber Void footer and UTC timestamp
        if embed:
            if not embed.timestamp:
                embed.timestamp = datetime.now(timezone.utc)
            if not embed.footer or not embed.footer.text:
                embed.set_footer(text="KROVEX CYBER VOID • LOGGING ENGINE")
            elif "KROVEX" not in embed.footer.text:
                embed.set_footer(text=f"{embed.footer.text} • KROVEX CYBER VOID")

        ch = await self._get_channel(guild, category, event_name)
        delivery_error = None
        repo = getattr(self.bot, "logging_repo", None)
        enqueue = getattr(repo, "enqueue_log_delivery", None) if repo else None
        delivery_id = None

        # Persist the exact audit card before network I/O when a destination channel exists.
        if ch and callable(enqueue):
            try:
                delivery_id = await enqueue(
                    guild.id,
                    event_name,
                    getattr(ch, "id", None),
                    json.dumps(embed.to_dict(), separators=(",", ":")),
                )
            except Exception:
                logger.exception("Could not persist audit delivery guild=%s event=%s", guild.id, event_name)

        is_silent = await self._is_silent_notifications(guild.id)
        if ch:
            send_kwargs: Dict[str, Any] = {
                "embed": embed,
                "allowed_mentions": discord.AllowedMentions.none(),
            }
            if is_silent:
                send_kwargs["silent"] = True
            for attempt in range(3):
                try:
                    await ch.send(**send_kwargs)
                    delivery_error = None
                    if delivery_id is not None and hasattr(repo, "mark_log_delivery_sent"):
                        await repo.mark_log_delivery_sent(delivery_id)
                    break
                except discord.Forbidden as exc:
                    delivery_error = f"Forbidden: {exc}"
                    break
                except discord.HTTPException as exc:
                    delivery_error = f"{type(exc).__name__}: {exc}"
                    if attempt < 2:
                        await asyncio.sleep(0.5 * (2 ** attempt))
                except Exception as exc:
                    delivery_error = f"{type(exc).__name__}: {exc}"
                    break
        else:
            delivery_error = "No configured destination channel was found"

        if delivery_error and delivery_id is not None and hasattr(repo, "retry_log_delivery"):
            try:
                await repo.retry_log_delivery(delivery_id, 0, delivery_error, 5)
            except Exception:
                logger.exception("Could not schedule audit delivery retry id=%s", delivery_id)

        if delivery_error:
            log_fn = logger.warning if ch is not None else logger.debug
            log_fn(
                "Log delivery queued/retry scheduled guild=%s event=%s channel=%s error=%s",
                guild.id, event_name, getattr(ch, "id", None), delivery_error,
            )

        if repo:
            audit_details = details
            if delivery_error:
                audit_details = f"{details} [delivery_failed: {delivery_error[:300]}]"
            await repo.log_event(guild.id, event_name, audit_details, actor_id, target_id)

    async def _cache_guild_invites(self, guild: discord.Guild) -> None:
        """Cache guild invites for invite tracking."""
        try:
            if guild.me.guild_permissions.manage_guild:
                invites = await guild.invites()
                self._invite_cache[guild.id] = {inv.code: (inv.uses or 0) for inv in invites}
        except Exception:
            pass

    # ── 1. Message Events ───────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_message_delete(self, message: discord.Message) -> None:
        if not message.guild or message.author.bot:
            return
        if await self._is_channel_ignored(message.guild, message.channel):
            return
        if self._is_duplicate_event(f"msg_delete:{message.id}", window=2.0):
            return

        disp_name, handle = await self._format_user(message.author, message.guild)
        content = _sanitize(message.content or "*No text content*")
        embed = discord.Embed(
            title="🗑️ Message Deleted",
            description=(
                f"**User:** {disp_name}\n"
                f"**Username:** {handle}\n"
                f"**Channel:** {message.channel.mention}\n\n"
                f"**Content:**\n{content[:1800]}"
            ),
            color=0xFF4444,
            timestamp=datetime.now(timezone.utc),
        )
        await self._emit_log(message.guild, "messages", "msg_delete", embed, f"Deleted message by {message.author.id} in {message.channel.id}", actor_id=message.author.id)

    @commands.Cog.listener()
    async def on_message_edit(self, before: discord.Message, after: discord.Message) -> None:
        if not before.guild or before.author.bot or (before.content == after.content and before.pinned == after.pinned):
            return
        if await self._is_channel_ignored(before.guild, before.channel):
            return

        if before.content != after.content:
            if self._is_duplicate_event(f"msg_edit:{after.id}:{hash(after.content)}", window=2.0):
                return
            disp_name, handle = await self._format_user(before.author, before.guild)
            old_c = _sanitize(before.content or "*Empty*")
            new_c = _sanitize(after.content or "*Empty*")
            embed = discord.Embed(
                title="✏️ Message Edited",
                description=(
                    f"**User:** {disp_name}\n"
                    f"**Username:** {handle}\n"
                    f"**Channel:** {before.channel.mention}\n"
                    f"[Jump to Message]({after.jump_url})"
                ),
                color=0xFFA500,
                timestamp=datetime.now(timezone.utc),
            )
            embed.add_field(name="Before", value=old_c[:1000], inline=False)
            embed.add_field(name="After", value=new_c[:1000], inline=False)
            await self._emit_log(before.guild, "messages", "msg_edit", embed, f"Edited message by {before.author.id}", actor_id=before.author.id)

        if before.pinned != after.pinned:
            pin_event = "message_pin" if after.pinned else "message_unpin"
            if self._is_duplicate_event(f"{pin_event}:{after.id}", window=2.0):
                return
            pin_title = "Message Pinned" if after.pinned else "Message Unpinned"
            pin_embed = discord.Embed(
                title=pin_title,
                description=f"**User:** {before.author.mention}\n**Channel:** {before.channel.mention}\n[Jump to Message]({after.jump_url})",
                color=0x8B5CF6,
                timestamp=datetime.now(timezone.utc),
            )
            await self._emit_log(before.guild, "messages", pin_event, pin_embed, f"{pin_title}: {after.id}", actor_id=before.author.id)
    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        """Log attachment metadata without copying message contents."""
        if not message.guild or message.author.bot or not message.attachments:
            return
        if await self._is_channel_ignored(message.guild, message.channel):
            return
        if self._is_duplicate_event(f"attachment:{message.id}", window=3.0):
            return
        embed = discord.Embed(
            title="Message Attachment",
            description=f"**User:** {message.author.mention}\n**Channel:** {message.channel.mention}\n**Files:** {len(message.attachments)}",
            color=0x22D3EE,
            timestamp=datetime.now(timezone.utc),
        )
        for attachment in message.attachments[:8]:
            embed.add_field(
                name=attachment.filename[:256],
                value=f"{attachment.size} bytes • {attachment.content_type or 'unknown type'}",
                inline=False,
            )
        await self._emit_log(message.guild, "messages", "attachment", embed, f"Attachment metadata for message {message.id}", actor_id=message.author.id)

    @commands.Cog.listener()
    async def on_user_update(self, before: discord.User, after: discord.User) -> None:
        """Track username/avatar changes in guilds where the user is a member."""
        if before.name == after.name and before.global_name == after.global_name and before.avatar == after.avatar:
            return
        for guild in self.bot.guilds:
            member = guild.get_member(after.id)
            if member is None:
                continue
            if before.name != after.name or before.global_name != after.global_name:
                embed = discord.Embed(
                    title="Username Updated",
                    description=f"**Before:** {before.name}\n**After:** {after.name}\n**Display name:** {after.global_name or after.name}",
                    color=BRAND_COLOR,
                    timestamp=datetime.now(timezone.utc),
                )
                await self._emit_log(guild, "members", "username_change", embed, f"Username changed for user {after.id}", target_id=after.id)
            if before.avatar != after.avatar:
                embed = discord.Embed(
                    title="Avatar Updated",
                    description=f"**Member:** {member.mention}\n**Username:** @{after.name}",
                    color=BRAND_COLOR,
                    timestamp=datetime.now(timezone.utc),
                )
                await self._emit_log(guild, "members", "avatar_change", embed, f"Avatar changed for user {after.id}", target_id=after.id)

    @commands.Cog.listener()
    async def on_bulk_message_delete(self, messages: List[discord.Message]) -> None:
        if not messages:
            return
        guild = messages[0].guild
        if not guild:
            return
        channel = messages[0].channel
        if await self._is_channel_ignored(guild, channel):
            return
        if self._is_duplicate_event(f"bulk_delete:{channel.id}:{len(messages)}", window=3.0):
            return

        embed = discord.Embed(
            title="💥 Bulk Message Deletion",
            description=f"**Channel:** {channel.mention}\n**Count:** **{len(messages)}** messages purged.",
            color=0xFF2222,
            timestamp=datetime.now(timezone.utc),
        )
        await self._emit_log(guild, "messages", "bulk_delete", embed, f"Purged {len(messages)} messages in {channel.id}")

    # ── 2. Member Events & Invite Tracking ─────────────────────────────────

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        guild = member.guild
        if self._is_duplicate_event(f"member_join:{guild.id}:{member.id}", window=3.0):
            return

        age = datetime.now(timezone.utc) - member.created_at
        disp_name, handle = await self._format_user(member, guild)

        # Check invites
        used_invite: Optional[discord.Invite] = None
        try:
            cached = self._invite_cache.get(guild.id, {})
            current_invites = await guild.invites() if guild.me.guild_permissions.manage_guild else []

            for inv in current_invites:
                prev_uses = cached.get(inv.code, 0)
                if (inv.uses or 0) > prev_uses:
                    used_invite = inv
                    break

            self._invite_cache[guild.id] = {inv.code: (inv.uses or 0) for inv in current_invites}
        except Exception:
            pass

        ordinal_str = _get_ordinal(guild.member_count or len(guild.members))
        created_ago = _format_time_ago(member.created_at)

        embed = discord.Embed(
            title="📥 Member Joined",
            description=f"{disp_name} ({handle}) {ordinal_str} to join\ncreated {created_ago} ago",
            color=0x57F287,
            timestamp=datetime.now(timezone.utc),
        )
        embed.set_author(name=f"{member.name}#{member.discriminator}" if member.discriminator != "0" else member.name, icon_url=member.display_avatar.url)
        embed.set_footer(text=f"ID: {member.id}")

        if used_invite:
            inviter_name, inviter_handle = await self._format_user(used_invite.inviter, guild)
            embed.add_field(name="Invite Code", value=f"`{used_invite.code}`", inline=True)
            embed.add_field(name="Invited By", value=f"{inviter_name} ({inviter_handle})", inline=True)
            embed.add_field(name="Total Uses", value=f"`{used_invite.uses}`", inline=True)

        await self._emit_log(
            guild,
            "members",
            "member_join",
            embed,
            f"Member join: {member.id}" + (f" via {used_invite.code}" if used_invite else ""),
            actor_id=used_invite.inviter.id if (used_invite and used_invite.inviter) else None,
            target_id=member.id
        )

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member) -> None:
        guild = member.guild
        if self._is_duplicate_event(f"member_leave:{guild.id}:{member.id}", window=3.0):
            return

        joined_ago = _format_time_ago(member.joined_at) if member.joined_at else "Unknown"
        roles = [r.name for r in member.roles if not r.is_default()]
        roles_str = ", ".join(roles) if roles else ""

        desc = f"{member.mention} joined {joined_ago} ago\nRoles: {roles_str}"
        embed = discord.Embed(
            title="Member left",
            description=desc,
            color=0xFEE75C,
            timestamp=datetime.now(timezone.utc),
        )
        embed.set_author(name=f"{member.name}#{member.discriminator}" if member.discriminator != "0" else member.name, icon_url=member.display_avatar.url)
        embed.set_footer(text=f"ID: {member.id}")

        await self._emit_log(guild, "members", "member_leave", embed, f"Member left: {member.id}", target_id=member.id)

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member) -> None:
        guild = before.guild

        # Nickname change
        if before.nick != after.nick:
            disp_name, handle = await self._format_user(after, guild)
            embed = discord.Embed(
                title="🏷️ Nickname Changed",
                description=(
                    f"**User:** {disp_name}\n"
                    f"**Username:** {handle}\n"
                    f"**Before:** {before.nick or '*None*'}\n"
                    f"**After:** {after.nick or '*None*'}"
                ),
                color=BRAND_COLOR,
                timestamp=datetime.now(timezone.utc),
            )
            await self._emit_log(guild, "members", "nick_change", embed, f"Nick changed: {before.nick} -> {after.nick}", target_id=after.id)

        # General member metadata changes not covered by dedicated profile/role events.
        if (
            getattr(before, "pending", None) != getattr(after, "pending", None)
            or getattr(before, "timed_out_until", None) != getattr(after, "timed_out_until", None)
            or getattr(before, "flags", None) != getattr(after, "flags", None)
        ):
            embed = discord.Embed(
                title="Member Account State Updated",
                description=f"Member: {after.mention}\nPending verification: {getattr(before, 'pending', None)} → {getattr(after, 'pending', None)}\nTimeout state updated: {getattr(after, 'timed_out_until', None)}",
                color=BRAND_COLOR,
                timestamp=datetime.now(timezone.utc),
            )
            await self._emit_log(guild, "members", "member_update", embed, f"Member state updated: {after.id}", target_id=after.id)

        if getattr(before, "timed_out_until", None) != getattr(after, "timed_out_until", None):
            until = getattr(after, "timed_out_until", None)
            timeout_embed = discord.Embed(
                title="⏳ Member Timeout Updated" if until else "✅ Member Timeout Removed",
                description=(
                    f"**Member:** {after.mention}\n"
                    f"**Timeout Until:** `{until.isoformat()}`" if until else f"**Member:** {after.mention}\nTimeout was cleared or expired."
                ),
                color=0xF59E0B if until else 0x22C55E,
                timestamp=datetime.now(timezone.utc),
            )
            await self._emit_log(guild, "mod", "timeout", timeout_embed, f"Timeout updated for {after.id}: {until}", target_id=after.id)

        # Server boost status changes
        if before.premium_since != after.premium_since:
            action = "started boosting" if after.premium_since else "stopped boosting"
            embed = discord.Embed(
                title="Server Boost Status Changed",
                description=f"{after.mention} {action} the server.",
                color=0xF47FFF if after.premium_since else BRAND_COLOR,
                timestamp=datetime.now(timezone.utc),
            )
            await self._emit_log(guild, "members", "boost_change", embed, f"Member {after.id} {action}", target_id=after.id)

        # Role change
        if before.roles != after.roles:
            added = [r.mention for r in after.roles if r not in before.roles]
            removed = [r.mention for r in before.roles if r not in after.roles]
            if added or removed:
                disp_name, handle = await self._format_user(after, guild)
                desc = f"**User:** {disp_name}\n**Username:** {handle}\n"
                if added:
                    desc += f"➕ **Added:** {', '.join(added)}\n"
                if removed:
                    desc += f"➖ **Removed:** {', '.join(removed)}"
                embed = discord.Embed(
                    title="🛡️ Member Roles Updated",
                    description=desc,
                    color=BRAND_COLOR,
                    timestamp=datetime.now(timezone.utc),
                )
                if added:
                    await self._emit_log(guild, "members", "role_add", embed, f"Roles added for {after.id}", target_id=after.id)
                if removed:
                    await self._emit_log(guild, "members", "role_remove", embed, f"Roles removed for {after.id}", target_id=after.id)

    # ── 3. Member Status & Presence Events ──────────────────────────────────

    @commands.Cog.listener()
    async def on_presence_update(self, before: discord.Member, after: discord.Member) -> None:
        if after.bot or not before.guild:
            return

        # 30-second cooldown per user to prevent rapid status-toggle spam
        now = time.time()
        last_logged = self._status_cooldowns.get(after.id, 0.0)
        if now - last_logged < 30.0:
            return

        if before.status != after.status:
            self._status_cooldowns[after.id] = now
            disp_name, handle = await self._format_user(after, before.guild)
            status_colors = {
                discord.Status.online: 0x00F5A0,
                discord.Status.idle: 0xFFA500,
                discord.Status.dnd: 0xFF4444,
                discord.Status.offline: 0x747F8D,
            }
            embed = discord.Embed(
                title="📡 Member Status Changed",
                description=(
                    f"**User:** {disp_name}\n"
                    f"**Username:** {handle}\n"
                    f"**Before:** `{before.status.name.upper()}`\n"
                    f"**After:** `{after.status.name.upper()}`"
                ),
                color=status_colors.get(after.status, BRAND_COLOR),
                timestamp=datetime.now(timezone.utc),
            )
            await self._emit_log(before.guild, "status", "status_change", embed, f"Status: {before.status.name} -> {after.status.name}", actor_id=after.id)

    # ── 4. Voice Events ─────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_voice_state_update(self, member: discord.Member, before: discord.VoiceState, after: discord.VoiceState) -> None:
        if member.id == self.bot.user.id:
            return  # Suppress bot's own voice connections from spamming audit logs

        guild = member.guild
        disp_name, handle = await self._format_user(member, guild)

        # 1. Channel connection changes
        if before.channel != after.channel:
            if before.channel is None and after.channel is not None:
                embed = discord.Embed(
                    title="🔊 Voice Channel Joined",
                    description=(
                        f"**User:** {disp_name}\n"
                        f"**Username:** {handle}\n"
                        f"**Channel:** **#{after.channel.name}**"
                    ),
                    color=0x00F5A0,
                    timestamp=datetime.now(timezone.utc),
                )
                await self._emit_log(guild, "voice", "voice_join", embed, f"Joined VC {after.channel.id}", actor_id=member.id)
            elif before.channel is not None and after.channel is None:
                embed = discord.Embed(
                    title="🔇 Voice Channel Left",
                    description=(
                        f"**User:** {disp_name}\n"
                        f"**Username:** {handle}\n"
                        f"**Channel:** **#{before.channel.name}**"
                    ),
                    color=0xFF5555,
                    timestamp=datetime.now(timezone.utc),
                )
                await self._emit_log(guild, "voice", "voice_leave", embed, f"Left VC {before.channel.id}", actor_id=member.id)
            elif before.channel is not None and after.channel is not None:
                embed = discord.Embed(
                    title="🔁 Voice Channel Moved",
                    description=(
                        f"**User:** {disp_name}\n"
                        f"**Username:** {handle}\n"
                        f"**Move:** **#{before.channel.name}** ➔ **#{after.channel.name}**"
                    ),
                    color=0x3B82F6,
                    timestamp=datetime.now(timezone.utc),
                )
                await self._emit_log(guild, "voice", "voice_move", embed, f"Moved VC {before.channel.id} -> {after.channel.id}", actor_id=member.id)

        # Screenshare/stream state changes
        if before.self_stream != after.self_stream:
            action = "started streaming" if after.self_stream else "stopped streaming"
            embed = discord.Embed(
                title="Voice Stream State Changed",
                description=f"{member.mention} {action} in {after.channel.mention if after.channel else 'a voice channel'}.",
                color=0x22D3EE,
                timestamp=datetime.now(timezone.utc),
            )
            await self._emit_log(guild, "voice", "voice_stream", embed, f"Voice stream state changed for {member.id}", actor_id=member.id)

        # If a member left voice, only classify it as a forced disconnect when
        # a matching recent audit-log entry confirms the moderator action.
        if before.channel is not None and after.channel is None and guild.me.guild_permissions.view_audit_log:
            try:
                async for entry in guild.audit_logs(limit=5, action=discord.AuditLogAction.member_disconnect):
                    if entry.target and entry.target.id == member.id:
                        age_seconds = (datetime.now(timezone.utc) - entry.created_at).total_seconds()
                        if 0 <= age_seconds <= 10:
                            actor_id = entry.user.id if entry.user else None
                            disconnect_embed = discord.Embed(
                                title="Member Force-Disconnected from Voice",
                                description=f"Member: {member.mention}\nChannel: {before.channel.mention}\nModerator: {entry.user.mention if entry.user else 'Unknown'}",
                                color=0xEF4444,
                                timestamp=datetime.now(timezone.utc),
                            )
                            await self._emit_log(guild, "voice", "voice_disconnect", disconnect_embed, f"Confirmed voice disconnect for {member.id}", actor_id=actor_id, target_id=member.id)
                            break
            except (discord.Forbidden, discord.HTTPException):
                logger.debug("Voice disconnect attribution unavailable for guild %s", guild.id)

        # 2. Server & self mute / deafen changes
        if before.mute != after.mute:
            state_str = "Server Muted" if after.mute else "Server Unmuted"
            embed = discord.Embed(
                title=f"🎙️ Voice State: {state_str}",
                description=f"**User:** {disp_name}\n**Username:** {handle}\nMember was **{state_str.lower()}**.",
                color=0xEF4444 if after.mute else 0x22C55E,
                timestamp=datetime.now(timezone.utc),
            )
            await self._emit_log(guild, "voice", "voice_mute", embed, f"VC Server Mute: {after.mute}", actor_id=member.id)

        if before.self_mute != after.self_mute:
            state_str = "Self Muted" if after.self_mute else "Self Unmuted"
            ch_str = f" in **#{after.channel.name}**" if after.channel else ""
            embed = discord.Embed(
                title=f"🎙️ Voice State: {state_str}",
                description=f"**User:** {disp_name}\n**Username:** {handle}\nMember **{state_str.lower()}**{ch_str}.",
                color=0xF59E0B if after.self_mute else 0x22C55E,
                timestamp=datetime.now(timezone.utc),
            )
            await self._emit_log(guild, "voice", "voice_mute", embed, f"VC Self Mute: {after.self_mute}", actor_id=member.id)

        if before.deaf != after.deaf:
            state_str = "Server Deafened" if after.deaf else "Server Undeafened"
            embed = discord.Embed(
                title=f"🎧 Voice State: {state_str}",
                description=f"**User:** {disp_name}\n**Username:** {handle}\nMember was **{state_str.lower()}**.",
                color=0xEF4444 if after.deaf else 0x22C55E,
                timestamp=datetime.now(timezone.utc),
            )
            await self._emit_log(guild, "voice", "voice_deafen", embed, f"VC Server Deaf: {after.deaf}", actor_id=member.id)

        if before.self_deaf != after.self_deaf:
            state_str = "Self Deafened" if after.self_deaf else "Self Undeafened"
            ch_str = f" in **#{after.channel.name}**" if after.channel else ""
            embed = discord.Embed(
                title=f"🎧 Voice State: {state_str}",
                description=f"**User:** {disp_name}\n**Username:** {handle}\nMember **{state_str.lower()}**{ch_str}.",
                color=0xF59E0B if after.self_deaf else 0x22C55E,
                timestamp=datetime.now(timezone.utc),
            )
            await self._emit_log(guild, "voice", "voice_deafen", embed, f"VC Self Deaf: {after.self_deaf}", actor_id=member.id)

    @commands.Cog.listener()
    async def on_member_ban(self, guild: discord.Guild, user: Union[discord.User, discord.Member]) -> None:
        if self._is_duplicate_event(f"ban:{guild.id}:{user.id}", window=3.0):
            return
        embed = discord.Embed(
            title="🔨 Member Banned",
            description=f"**User:** {user.mention} (`{user.id}`)",
            color=0xEF4444,
            timestamp=datetime.now(timezone.utc),
        )
        await self._emit_log(guild, "mod", "ban", embed, f"Member banned: {user.id}", target_id=user.id)

    @commands.Cog.listener()
    async def on_member_unban(self, guild: discord.Guild, user: discord.User) -> None:
        if self._is_duplicate_event(f"unban:{guild.id}:{user.id}", window=3.0):
            return
        embed = discord.Embed(
            title="🔓 Member Unbanned",
            description=f"**User:** {user.mention} (`{user.id}`)",
            color=0x22C55E,
            timestamp=datetime.now(timezone.utc),
        )
        await self._emit_log(guild, "mod", "unban", embed, f"Member unbanned: {user.id}", target_id=user.id)

    # ── 5. Channel & Role Events ────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_guild_channel_create(self, channel: discord.abc.GuildChannel) -> None:
        if await self._is_channel_ignored(channel.guild, channel):
            return
        if self._is_duplicate_event(f"channel_create:{channel.id}", window=3.0):
            return
        embed = discord.Embed(
            title="📁 Channel Created",
            description=f"**Name:** `#{channel.name}`\n**Type:** `{channel.type}`",
            color=0x00F5A0,
            timestamp=datetime.now(timezone.utc),
        )
        await self._emit_log(channel.guild, "server", "channel_create", embed, f"Channel created: {channel.name} ({channel.id})")

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel: discord.abc.GuildChannel) -> None:
        manifest_channels = {name for names in LOG_CHANNEL_MANIFEST.values() for name in names}
        manifest_categories = {f"{key.upper()} LOGS" for key in LOG_CHANNEL_MANIFEST}
        if channel.name in manifest_channels or channel.name in manifest_categories:
            embed = discord.Embed(
                title="Logging Destination Deleted",
                description=f"Deleted destination: {channel.name}\nRun /autolog to repair the logging layout.",
                color=0xFB4565,
                timestamp=datetime.now(timezone.utc),
            )
            await self._emit_log(
                channel.guild,
                "security",
                "security_incident",
                embed,
                f"Logging destination deleted: {channel.name} ({channel.id})",
            )
            return
        if await self._is_channel_ignored(channel.guild, channel):
            return
        if self._is_duplicate_event(f"channel_delete:{channel.id}", window=3.0):
            return
        embed = discord.Embed(
            title="🗑️ Channel Deleted",
            description=f"**Name:** `#{channel.name}`\n**Type:** `{channel.type}`",
            color=0xFF3333,
            timestamp=datetime.now(timezone.utc),
        )
        await self._emit_log(channel.guild, "server", "channel_delete", embed, f"Channel deleted: {channel.name} ({channel.id})")

    @commands.Cog.listener()
    async def on_guild_role_create(self, role: discord.Role) -> None:
        if self._is_duplicate_event(f"role_create:{role.id}", window=3.0):
            return
        hex_color = f"#{role.color.value:06X}" if role.color.value else "#000000"
        embed = discord.Embed(
            title="New role created",
            description=(
                f"**Name:** {role.name}\n"
                f"**Color:** {hex_color}\n"
                f"**Mentionable:** {role.mentionable}\n"
                f"**Displayed separately:** {role.hoist}"
            ),
            color=0x57F287,
            timestamp=datetime.now(timezone.utc),
        )
        embed.set_footer(text=f"Role ID: {role.id}")
        await self._emit_log(role.guild, "server", "role_create", embed, f"Role created: {role.name} ({role.id})")

    @commands.Cog.listener()
    async def on_guild_role_delete(self, role: discord.Role) -> None:
        if self._is_duplicate_event(f"role_delete:{role.id}", window=3.0):
            return
        hex_color = f"#{role.color.value:06X}" if role.color.value else "#000000"
        embed = discord.Embed(
            title="Role deleted",
            description=(
                f"**Name:** {role.name}\n"
                f"**Color:** {hex_color}"
            ),
            color=0xED4245,
            timestamp=datetime.now(timezone.utc),
        )
        embed.set_footer(text=f"Role ID: {role.id}")
        await self._emit_log(role.guild, "server", "role_delete", embed, f"Role deleted: {role.name} ({role.id})")

    @commands.Cog.listener()
    async def on_guild_role_update(self, before: discord.Role, after: discord.Role) -> None:
        if self._is_duplicate_event(f"role_update:{after.id}", window=2.0):
            return
        changes = []
        if before.name != after.name:
            changes.append(f"**Name:** `{before.name}` ➔ `{after.name}`")
        if before.color != after.color:
            b_hex = f"#{before.color.value:06X}" if before.color.value else "#000000"
            a_hex = f"#{after.color.value:06X}" if after.color.value else "#000000"
            changes.append(f"**Color:** `{b_hex}` ➔ `{a_hex}`")
        if before.hoist != after.hoist:
            changes.append(f"**Displayed separately:** `{before.hoist}` ➔ `{after.hoist}`")
        if before.mentionable != after.mentionable:
            changes.append(f"**Mentionable:** `{before.mentionable}` ➔ `{after.mentionable}`")

        if changes:
            role_name = _safe_role_name(after, after.guild)
            embed = discord.Embed(
                title="Role updated",
                description=f"**Role:** {role_name}\n" + "\n".join(changes),
                color=0x2B2D31,
                timestamp=datetime.now(timezone.utc),
            )
            embed.set_footer(text=f"Role ID: {after.id}")
            await self._emit_log(after.guild, "server", "role_update", embed, f"Role updated: {role_name} ({after.id})")

        if before.permissions != after.permissions:
            role_name = _safe_role_name(after, after.guild)
            added, removed = _diff_permissions(before.permissions, after.permissions)
            added_text, removed_text = _format_permission_change_lines(added, removed)
            permission_embed = discord.Embed(
                title="Role Permissions Changed",
                description=f"**Role:** {role_name}",
                color=0xF59E0B,
                timestamp=datetime.now(timezone.utc),
            )
            if added or removed:
                permission_embed.add_field(name="Added", value=added_text, inline=False)
                permission_embed.add_field(name="Removed", value=removed_text, inline=False)
            else:
                permission_embed.add_field(
                    name="Changes",
                    value="Permissions were updated, but no individual permission flag differences were detected.",
                    inline=False,
                )
            permission_embed.add_field(name="Actor", value="Unknown (audit log actor unavailable)", inline=False)
            permission_embed.set_footer(text=f"Role ID: {after.id}")
            await self._emit_log(after.guild, "server", "role_permissions_update", permission_embed, f"Role permissions changed: {after.name} ({after.id})")
    @commands.Cog.listener()
    async def on_guild_channel_update(self, before: discord.abc.GuildChannel, after: discord.abc.GuildChannel) -> None:
        if await self._is_channel_ignored(after.guild, after):
            return
        changes = []
        for field in ("name", "topic", "nsfw", "slowmode_delay"):
            if getattr(before, field, None) != getattr(after, field, None):
                changes.append(f"**{field.replace('_', ' ').title()}:** {getattr(before, field, None)} → {getattr(after, field, None)}")
        if changes:
            embed = discord.Embed(title="Channel Updated", description=f"{getattr(after, 'name', 'Unknown')}\n" + "\n".join(changes), color=BRAND_COLOR, timestamp=datetime.now(timezone.utc))
            await self._emit_log(after.guild, "server", "channel_update", embed, f"Channel updated: {after.id}")
        if getattr(before, "overwrites", {}) != getattr(after, "overwrites", {}):
            before_overwrites = getattr(before, "overwrites", {}) or {}
            after_overwrites = getattr(after, "overwrites", {}) or {}
            targets = list(dict.fromkeys([*before_overwrites.keys(), *after_overwrites.keys()]))
            lines: list[str] = []
            for target in targets[:10]:
                b = before_overwrites.get(target)
                a = after_overwrites.get(target)
                if b == a:
                    continue
                target_name = _safe_overwrite_target_name(target, after.guild)
                if b is None and a is not None:
                    lines.append(f"**{target_name}**: overwrite added")
                    added, removed = _diff_overwrite_permissions(None, a)
                elif a is None and b is not None:
                    lines.append(f"**{target_name}**: overwrite removed")
                    added, removed = _diff_overwrite_permissions(b, None)
                else:
                    lines.append(f"**{target_name}**: overwrite updated")
                    added, removed = _diff_overwrite_permissions(b, a)
                if added:
                    lines.append("Added/Allowed: " + ", ".join(added[:10]) + (" ..." if len(added) > 10 else ""))
                if removed:
                    lines.append("Removed/Reset: " + ", ".join(removed[:10]) + (" ..." if len(removed) > 10 else ""))
                if not added and not removed:
                    lines.append("No explicit allow/deny flag differences detected.")
            if not lines:
                lines = ["Permission overwrites changed, but no target differences could be summarized."]
            remaining_targets = max(0, len(targets) - 10)
            if remaining_targets > 0:
                lines.append(f"... and {remaining_targets} more target(s)")
            embed = discord.Embed(
                title="Channel Permissions Updated",
                description=f"**Channel:** {getattr(after, 'name', 'Unknown Channel')}\n" + "\n".join(lines[:25]),
                color=0xF59E0B,
                timestamp=datetime.now(timezone.utc),
            )
            embed.add_field(name="Actor", value="Unknown (audit log actor unavailable)", inline=False)
            await self._emit_log(after.guild, "server", "channel_permission_update", embed, f"Channel permissions changed: {after.id}")

    @commands.Cog.listener()
    async def on_invite_create(self, invite: discord.Invite) -> None:
        if invite.guild is None:
            return
        inviter = invite.inviter.mention if invite.inviter else "Unknown"
        channel = getattr(invite.channel, "mention", "Unknown")
        embed = discord.Embed(title="Invite Created", description=f"Code: {invite.code}\nInviter: {inviter}\nChannel: {channel}", color=0x22C55E, timestamp=datetime.now(timezone.utc))
        await self._emit_log(invite.guild, "invites", "invite_create", embed, f"Invite created: {invite.code}", actor_id=invite.inviter.id if invite.inviter else None)

    @commands.Cog.listener()
    async def on_invite_delete(self, invite: discord.Invite) -> None:
        if invite.guild is None:
            return
        channel = getattr(invite.channel, "mention", "Unknown")
        embed = discord.Embed(title="Invite Deleted", description=f"Code: {invite.code}\nChannel: {channel}", color=0xEF4444, timestamp=datetime.now(timezone.utc))
        await self._emit_log(invite.guild, "invites", "invite_delete", embed, f"Invite deleted: {invite.code}")

    @commands.Cog.listener()
    async def on_guild_emojis_update(self, guild: discord.Guild, before: List[discord.Emoji], after: List[discord.Emoji]) -> None:
        old = {emoji.id: emoji for emoji in before}
        new = {emoji.id: emoji for emoji in after}
        added = [emoji.name for emoji_id, emoji in new.items() if emoji_id not in old]
        removed = [emoji.name for emoji_id, emoji in old.items() if emoji_id not in new]
        renamed = [f"{old[eid].name} -> {new[eid].name}" for eid in old.keys() & new.keys() if old[eid].name != new[eid].name]
        if not (added or removed or renamed):
            return
        embed = discord.Embed(title="Server Emojis Updated", description=f"Added: {', '.join(added) or 'None'}\nRemoved: {', '.join(removed) or 'None'}\nRenamed: {', '.join(renamed) or 'None'}", color=BRAND_COLOR, timestamp=datetime.now(timezone.utc))
        await self._emit_log(guild, "server", "emoji_update", embed, "Server emoji inventory changed")

    @commands.Cog.listener()
    async def on_guild_stickers_update(self, guild: discord.Guild, before: List[discord.GuildSticker], after: List[discord.GuildSticker]) -> None:
        old = {sticker.id: sticker for sticker in before}
        new = {sticker.id: sticker for sticker in after}
        added = [sticker.name for sticker_id, sticker in new.items() if sticker_id not in old]
        removed = [sticker.name for sticker_id, sticker in old.items() if sticker_id not in new]
        if not (added or removed):
            return
        embed = discord.Embed(title="Server Stickers Updated", description=f"Added: {', '.join(added) or 'None'}\nRemoved: {', '.join(removed) or 'None'}", color=BRAND_COLOR, timestamp=datetime.now(timezone.utc))
        await self._emit_log(guild, "server", "sticker_update", embed, "Server sticker inventory changed")

    @commands.Cog.listener()
    async def on_guild_scheduled_event_create(self, event: discord.ScheduledEvent) -> None:
        embed = discord.Embed(title="Scheduled Event Created", description=f"Name: {event.name}\nStart: {event.start_time}\nStatus: {event.status}", color=0x22C55E, timestamp=datetime.now(timezone.utc))
        await self._emit_log(event.guild, "server", "scheduled_event", embed, f"Scheduled event created: {event.id}")

    @commands.Cog.listener()
    async def on_guild_scheduled_event_delete(self, event: discord.ScheduledEvent) -> None:
        embed = discord.Embed(title="Scheduled Event Deleted", description=f"Name: {event.name}\nStatus: {event.status}", color=0xEF4444, timestamp=datetime.now(timezone.utc))
        await self._emit_log(event.guild, "server", "scheduled_event", embed, f"Scheduled event deleted: {event.id}")

    @commands.Cog.listener()
    async def on_guild_scheduled_event_update(self, before: discord.ScheduledEvent, after: discord.ScheduledEvent) -> None:
        if before.name == after.name and before.start_time == after.start_time and before.status == after.status:
            return
        embed = discord.Embed(title="Scheduled Event Updated", description=f"Name: {before.name} -> {after.name}\nStart: {before.start_time} -> {after.start_time}\nStatus: {before.status} -> {after.status}", color=BRAND_COLOR, timestamp=datetime.now(timezone.utc))
        await self._emit_log(after.guild, "server", "scheduled_event", embed, f"Scheduled event updated: {after.id}")

    @commands.Cog.listener()
    async def on_stage_instance_create(self, stage: discord.StageInstance) -> None:
        embed = discord.Embed(title="Stage Session Started", description=f"Channel: {stage.channel.mention}\nTopic: {stage.topic}", color=0x22C55E, timestamp=datetime.now(timezone.utc))
        await self._emit_log(stage.guild, "server", "stage_event", embed, f"Stage session started: {stage.id}")

    @commands.Cog.listener()
    async def on_stage_instance_delete(self, stage: discord.StageInstance) -> None:
        embed = discord.Embed(title="Stage Session Ended", description=f"Channel: {stage.channel.mention}\nTopic: {stage.topic}", color=0xEF4444, timestamp=datetime.now(timezone.utc))
        await self._emit_log(stage.guild, "server", "stage_event", embed, f"Stage session ended: {stage.id}")

    @commands.Cog.listener()
    async def on_command_completion(self, ctx: commands.Context) -> None:
        if ctx.guild is None or ctx.command is None:
            return
        embed = discord.Embed(title="Prefix Command Executed", description=f"Command: {ctx.command.qualified_name}\nUser: {ctx.author.mention}\nChannel: {ctx.channel.mention}", color=0x22D3EE, timestamp=datetime.now(timezone.utc))
        await self._emit_log(ctx.guild, "server", "bot_command", embed, f"Prefix command executed: {ctx.command.qualified_name}", actor_id=ctx.author.id)

    @commands.Cog.listener()
    async def on_app_command_completion(self, interaction: discord.Interaction, command: app_commands.Command) -> None:
        if interaction.guild is None:
            return
        command_name = getattr(command, "qualified_name", getattr(command, "name", "unknown"))
        channel = interaction.channel.mention if interaction.channel else "Unknown"
        embed = discord.Embed(title="Slash Command Executed", description=f"Command: /{command_name}\nUser: {interaction.user.mention}\nChannel: {channel}", color=0x22D3EE, timestamp=datetime.now(timezone.utc))
        await self._emit_log(interaction.guild, "server", "slash_command", embed, f"Slash command executed: {command_name}", actor_id=interaction.user.id)

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        """Start durable delivery recovery and write one startup event per process."""
        if self._outbox_task is None or self._outbox_task.done():
            self._outbox_task = asyncio.create_task(
                self._log_outbox_loop(), name="krovex-log-outbox"
            )
        if self._startup_logged:
            return
        self._startup_logged = True
        for guild in self.bot.guilds:
            await self.on_krovex_audit_event(
                guild,
                "bot_startup",
                "KROVEX Online",
                f"KROVEX connected successfully and is ready in {guild.name}.",
                None,
                None,
                0x22C55E,
            )
            await self.on_krovex_audit_event(
                guild,
                "database",
                "SQLite Database Ready",
                "KROVEX database services are initialized and available.",
                None,
                None,
                0x22C55E,
            )

    async def _log_outbox_loop(self) -> None:
        """Retry persisted audit cards until delivered or dead-lettered."""
        await self.bot.wait_until_ready()
        while not self.bot.is_closed():
            try:
                await self._drain_log_outbox()
                now = time.monotonic()
                if now - self._last_performance_emit >= 900:
                    self._last_performance_emit = now
                    latency_ms = max(0, int(float(getattr(self.bot, "latency", 0.0) or 0.0) * 1000))
                    uptime = int(getattr(self.bot, "uptime_seconds", 0) or 0)
                    snapshot = (
                        f"Gateway latency: {latency_ms} ms\n"
                        f"Connected servers: {len(getattr(self.bot, 'guilds', []))}\n"
                        f"Cached users: {len(getattr(self.bot, 'users', []))}\n"
                        f"Process uptime: {uptime} seconds"
                    )
                    for guild in getattr(self.bot, "guilds", []):
                        await self.on_krovex_audit_event(
                            guild, "performance", "KROVEX Runtime Snapshot",
                            snapshot, None, None, 0x22D3EE,
                        )
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Unexpected error while draining KROVEX audit outbox")
            await asyncio.sleep(5)

    async def _drain_log_outbox(self, limit: int = 25) -> None:
        repo = getattr(self.bot, "logging_repo", None)
        fetch_due = getattr(repo, "get_due_log_deliveries", None) if repo else None
        if not callable(fetch_due):
            return
        async with self._outbox_lock:
            rows = await fetch_due(limit)
            for row in rows:
                delivery_id = int(row["id"])
                guild_id = int(row["guild_id"])
                event_name = str(row["event_name"])
                attempts = int(row.get("attempts", 0))
                try:
                    guild = self.bot.get_guild(guild_id)
                    if guild is None:
                        raise RuntimeError("Guild is not currently available in cache")
                    channel = guild.get_channel(int(row["channel_id"])) if row.get("channel_id") else None
                    if not isinstance(channel, discord.TextChannel):
                        channel_name = EVENT_CHANNEL_MAP.get(event_name)
                        category = next(
                            (key for key, names in LOG_CHANNEL_MANIFEST.items() if channel_name in names),
                            "system",
                        )
                        channel = await self._get_channel(guild, category, event_name)
                    if not isinstance(channel, discord.TextChannel):
                        raise RuntimeError("Log destination channel is unavailable")
                    embed = discord.Embed.from_dict(json.loads(row["embed_json"]))
                    send_kwargs: Dict[str, Any] = {
                        "embed": embed,
                        "allowed_mentions": discord.AllowedMentions.none(),
                    }
                    if await self._is_silent_notifications(guild_id):
                        send_kwargs["silent"] = True
                    await channel.send(**send_kwargs)
                    await repo.mark_log_delivery_sent(delivery_id)
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    delay = min(900, 5 * (2 ** min(attempts, 7)))
                    try:
                        await repo.retry_log_delivery(
                            delivery_id, attempts, f"{type(exc).__name__}: {exc}", delay
                        )
                    except Exception:
                        logger.exception("Could not update failed audit outbox row id=%s", delivery_id)
                    logger.warning(
                        "Audit outbox delivery deferred id=%s guild=%s event=%s retry_in=%ss error=%s",
                        delivery_id, guild_id, event_name, delay, exc,
                    )

    async def cog_unload(self) -> None:
        """Stop the retry worker cleanly during extension unload."""
        task = self._outbox_task
        self._outbox_task = None
        if task and not task.done():
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

    @commands.Cog.listener()
    async def on_krovex_audit_event(
        self,
        guild: discord.Guild,
        event_name: str,
        title: str,
        description: str,
        actor_id: Optional[int] = None,
        target_id: Optional[int] = None,
        color: int = BRAND_COLOR,
    ) -> None:
        """Receive structured audit events emitted by KROVEX internal subsystems."""
        channel_name = EVENT_CHANNEL_MAP.get(event_name)
        if not channel_name:
            logger.warning("Unmapped internal audit event received: %s", event_name)
            return
        category = next(
            (key for key, names in LOG_CHANNEL_MANIFEST.items() if channel_name in names),
            "system",
        )
        embed = discord.Embed(
            title=title[:256],
            description=description[:4000],
            color=color,
            timestamp=datetime.now(timezone.utc),
        )
        details = f"{title}: {description}"
        await self._emit_log(guild, category, event_name, embed, details, actor_id, target_id)

    @commands.Cog.listener()
    async def on_command_error(self, ctx: commands.Context, error: commands.CommandError) -> None:
        if ctx.guild is None:
            return
        command_name = ctx.command.qualified_name if ctx.command else "unknown"
        embed = discord.Embed(
            title="Prefix Command Failed",
            description=f"Command: {command_name}\nUser: {ctx.author.mention}\nError type: {type(error).__name__}",
            color=0xEF4444,
            timestamp=datetime.now(timezone.utc),
        )
        await self._emit_log(ctx.guild, "automation", "failed_command", embed, f"Prefix command failed: {command_name} ({type(error).__name__})", actor_id=ctx.author.id)
    @commands.Cog.listener()
    async def on_stage_instance_update(self, before: discord.StageInstance, after: discord.StageInstance) -> None:
        if before.topic == after.topic and before.channel_id == after.channel_id:
            return
        embed = discord.Embed(
            title="Stage Session Updated",
            description=f"Channel: {after.channel.mention}\nTopic: {before.topic} -> {after.topic}",
            color=BRAND_COLOR,
            timestamp=datetime.now(timezone.utc),
        )
        await self._emit_log(after.guild, "server", "stage_update", embed, f"Stage session updated: {after.id}")

    @commands.Cog.listener()
    async def on_app_command_error(self, interaction: discord.Interaction, error: app_commands.AppCommandError) -> None:
        if interaction.guild is None:
            return
        command_name = getattr(getattr(interaction, "command", None), "qualified_name", "unknown")
        channel = interaction.channel.mention if interaction.channel else "Unknown"
        embed = discord.Embed(
            title="Slash Command Failed",
            description=f"Command: /{command_name}\nUser: {interaction.user.mention}\nChannel: {channel}\nError type: {type(error).__name__}",
            color=0xEF4444,
            timestamp=datetime.now(timezone.utc),
        )
        await self._emit_log(interaction.guild, "automation", "failed_app_command", embed, f"Slash command failed: {command_name} ({type(error).__name__})", actor_id=interaction.user.id)

    @commands.Cog.listener()
    async def on_guild_update(self, before: discord.Guild, after: discord.Guild) -> None:
        changes = []
        if before.name != after.name:
            changes.append(f"**Name:** `{before.name}` ➔ `{after.name}`")
        if before.icon != after.icon:
            changes.append("**Icon:** Updated server avatar/icon.")
        if changes:
            embed = discord.Embed(
                title="⚙️ Server Configuration Updated",
                description="\n".join(changes),
                color=BRAND_COLOR,
                timestamp=datetime.now(timezone.utc),
            )
            await self._emit_log(after, "server", "server_update", embed, f"Server updated: {', '.join(changes)}")


async def setup(bot: "DeathBot") -> None:
    await bot.add_cog(LoggingService(bot))
