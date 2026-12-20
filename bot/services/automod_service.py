"""AutoMod service: on_message event listener and rule enforcement pipeline."""
from __future__ import annotations
import json
import re
import asyncio
import time
from collections import OrderedDict, defaultdict
from datetime import datetime, timezone, timedelta
from typing import TYPE_CHECKING, Dict, List, Optional, Tuple
from urllib.parse import urlsplit
import discord
from discord.ext import commands
from bot.services.automod_mentions import count_mention_occurrences
from bot.services.threat_intelligence import get_threat_service
from bot.utils.logger import get_logger

if TYPE_CHECKING:
    from bot.core.bot import DeathBot

logger = get_logger("death_bot.automod")

# Common Discord invite pattern
INVITE_PATTERN = re.compile(r"discord(?:\.gg|app\.com/invite|\.com/invite)/([\w-]+)", re.IGNORECASE)
# External URL pattern
URL_PATTERN = re.compile(r"https?://[\w\-\.]+\.[a-zA-Z]{2,}(?:/[^\s]*)?", re.IGNORECASE)
# Zalgo combining unicode character pattern
ZALGO_PATTERN = re.compile(r"[\u0300-\u036f\u1ab0-\u1aff\u1dc0-\u1dff\u20d0-\u20ff\ufe20-\ufe2f]", re.UNICODE)
# Potentially dangerous executable/script attachments
DANGEROUS_EXTENSIONS = (".exe", ".scr", ".bat", ".cmd", ".ps1", ".vbs", ".hta", ".msi", ".dll", ".jar")
VALID_ACTIONS = {"delete", "warn", "timeout", "kick", "ban", "quarantine", "dm"}


class AutoModService(commands.Cog):
    """Monitors messages and enforces automod rules."""

    def __init__(self, bot: "DeathBot") -> None:
        self.bot = bot
        self.threat_service = get_threat_service()
        # Flood tracking: guild_id -> user_id -> list of message timestamps
        self._flood_tracker: Dict[int, Dict[int, List[datetime]]] = defaultdict(lambda: defaultdict(list))
        # Duplicate content tracking: guild_id -> user_id -> list of (normalized_text, timestamp)
        self._duplicate_tracker: Dict[int, Dict[int, List[Tuple[str, datetime]]]] = defaultdict(lambda: defaultdict(list))
        self._mention_tracker: Dict[int, Dict[int, List[Tuple[datetime, int]]]] = defaultdict(lambda: defaultdict(list))
        self._seen_messages: OrderedDict[Tuple[int, int, str], float] = OrderedDict()
        self._claimed_mention_messages: OrderedDict[Tuple[int, int], float] = OrderedDict()
        self._state_lock = asyncio.Lock()
        self._seen_ttl_seconds = 300.0
        # Short-lived per-guild TTL caches to avoid per-message SQLite contention
        self._settings_cache: Dict[int, Tuple[float, dict]] = {}
        self._rules_cache: Dict[int, Tuple[float, List[dict]]] = {}
        self._cache_ttl_seconds: float = 10.0
        self._feed_task: Optional[asyncio.Task] = None

    def invalidate_guild_cache(self, guild_id: int) -> None:
        self._settings_cache.pop(guild_id, None)
        self._rules_cache.pop(guild_id, None)

    def _sweep_stale_trackers(self, max_age_seconds: int = 300) -> None:
        """Remove stale user/guild flood and duplicate tracking entries to bound memory."""
        cutoff = datetime.now(timezone.utc) - timedelta(seconds=max_age_seconds)
        for gid in list(self._flood_tracker.keys()):
            users = self._flood_tracker[gid]
            for uid in list(users.keys()):
                kept = [ts for ts in users[uid] if ts > cutoff]
                if kept:
                    users[uid] = kept
                else:
                    del users[uid]
            if not users:
                del self._flood_tracker[gid]
        for gid in list(self._duplicate_tracker.keys()):
            users = self._duplicate_tracker[gid]
            for uid in list(users.keys()):
                kept = [(txt, ts) for (txt, ts) in users[uid] if ts > cutoff]
                if kept:
                    users[uid] = kept
                else:
                    del users[uid]
            if not users:
                del self._duplicate_tracker[gid]
        for gid in list(self._mention_tracker.keys()):
            users = self._mention_tracker[gid]
            for uid in list(users.keys()):
                kept = [(ts, count) for ts, count in users[uid] if ts > cutoff]
                if kept:
                    users[uid] = kept
                else:
                    del users[uid]
            if not users:
                del self._mention_tracker[gid]

    async def cog_load(self) -> None:
        """Asynchronously initialize and periodically refresh threat intelligence feeds."""
        if hasattr(self.threat_service, "update_feed_async"):
            asyncio.create_task(self.threat_service.update_feed_async())
            if self._feed_task is None or self._feed_task.done():
                self._feed_task = asyncio.create_task(self._threat_feed_refresh_loop())

    async def cog_unload(self) -> None:
        if self._feed_task and not self._feed_task.done():
            self._feed_task.cancel()

    async def _threat_feed_refresh_loop(self) -> None:
        """Periodically refresh phishing domain intelligence every 6 hours."""
        while True:
            try:
                await asyncio.sleep(21600)
                await self.threat_service.update_feed_async()
            except asyncio.CancelledError:
                break
            except Exception as err:
                logger.debug("Threat feed auto-refresh error: %s", err)

    async def _get_settings(self, guild_id: int) -> dict:
        now = time.monotonic()
        cached = self._settings_cache.get(guild_id)
        if cached and (now - cached[0]) < self._cache_ttl_seconds:
            return cached[1]
        row = await self.bot.db.fetchone(
            "SELECT * FROM automod_settings WHERE guild_id=?", (guild_id,)
        )
        if not row:
            await self.bot.db.execute(
                "INSERT OR IGNORE INTO automod_settings (guild_id) VALUES (?)", (guild_id,)
            )
            row = await self.bot.db.fetchone(
                "SELECT * FROM automod_settings WHERE guild_id=?", (guild_id,)
            )
        result = dict(row) if row else {}
        self._settings_cache[guild_id] = (now, result)
        return result

    async def _get_custom_rules(self, guild_id: int) -> List[dict]:
        now = time.monotonic()
        cached = self._rules_cache.get(guild_id)
        if cached and (now - cached[0]) < self._cache_ttl_seconds:
            return cached[1]
        rows = await self.bot.db.fetchall(
            "SELECT * FROM automod_rules WHERE guild_id=? AND enabled=1", (guild_id,)
        )
        rules = [dict(r) for r in (rows or [])]
        self._rules_cache[guild_id] = (now, rules)
        return rules

    async def _log_violation(self, guild_id: int, user_id: int, rule_type: str,
                              matched: str, action: str, channel_id: int,
                              message_id: Optional[int] = None) -> None:
        primary_outcome = action.split("+", 1)[0]
        action_success = "_failed" not in primary_outcome and "_unsupported" not in primary_outcome
        failure_detail = action.partition(":")[2]
        if not failure_detail:
            failure_detail = next(
                (part for part in action.split("+") if "_failed" in part or "_unsupported" in part),
                "",
            )
        action_error = failure_detail[:500]
        await self.bot.db.execute(
            "INSERT INTO automod_violations "
            "(guild_id, user_id, rule_type, matched_content, action_taken, channel_id, message_id, action_success, action_error) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (guild_id, user_id, rule_type, matched[:500], action, channel_id, message_id, int(action_success), action_error)
        )
        guild = self.bot.get_guild(guild_id) if hasattr(self.bot, "get_guild") else None
        if guild:
            is_spam = "spam" in rule_type.casefold() or "flood" in rule_type.casefold()
            event_name = "anti_spam" if is_spam else "automod"
            title = "Anti-Spam Violation" if is_spam else "AutoMod Violation"
            self.bot.dispatch(
                "krovex_audit_event", guild, event_name, title,
                f"User ID: {user_id}\nRule: {rule_type}\nAction: {action}\nChannel ID: {channel_id}",
                None, user_id, 0xEF4444,
            )

    @staticmethod
    def _configured_action(settings: dict, rule: str, default: str) -> str:
        try:
            configured = settings.get("actions_json", "{}")
            actions = json.loads(configured) if isinstance(configured, str) else configured
        except (TypeError, ValueError):
            logger.error("Invalid AutoMod actions_json; using safe default for rule %s.", rule)
            return default
        action = actions.get(rule, default) if isinstance(actions, dict) else default
        if action not in VALID_ACTIONS:
            logger.error("Unsupported AutoMod action %r for rule %s; using safe default.", action, rule)
            return default
        return action

    async def _claim_message_event(self, message: discord.Message) -> bool:
        content_signature = re.sub(r"\s+", " ", (message.content or "").strip().casefold())
        key = (message.guild.id, message.id, content_signature)
        now = time.monotonic()
        async with self._state_lock:
            expired = [item for item, timestamp in self._seen_messages.items() if now - timestamp > self._seen_ttl_seconds]
            for item in expired:
                self._seen_messages.pop(item, None)
            if key in self._seen_messages:
                return False
            self._seen_messages[key] = now
            while len(self._seen_messages) > 10_000:
                self._seen_messages.popitem(last=False)
            return True

    async def _claim_mention_action(self, message: discord.Message) -> bool:
        key = (message.guild.id, message.id)
        now = time.monotonic()
        async with self._state_lock:
            expired = [
                item for item, timestamp in self._claimed_mention_messages.items()
                if now - timestamp > self._seen_ttl_seconds
            ]
            for item in expired:
                self._claimed_mention_messages.pop(item, None)
            if key in self._claimed_mention_messages:
                return False
            self._claimed_mention_messages[key] = now
            while len(self._claimed_mention_messages) > 10_000:
                self._claimed_mention_messages.popitem(last=False)
            return True

    def _is_exempt(self, member: discord.Member, channel: discord.TextChannel,
                    exempt_roles: List[int], exempt_channels: List[int]) -> bool:
        if getattr(getattr(member, "guild", None), "owner_id", None) == member.id:
            return True
        raw_owners = getattr(getattr(self.bot, "config", None), "owner_ids", []) or []
        bot_owners = getattr(self.bot, "owner_ids", None) or []
        if member.id in raw_owners or str(member.id) in [str(x) for x in raw_owners] or member.id in bot_owners:
            return True
        if member.guild_permissions.administrator:
            return True
        if channel.id in exempt_channels:
            return True
        for role in getattr(member, "roles", []):
            if role.id in exempt_roles:
                return True
        return False

    async def _apply_action(self, message: discord.Message, action: str,
                             duration_seconds: int = 300, reason: str = "AutoMod") -> str:
        if action not in VALID_ACTIONS:
            return f"{action}_unsupported"

        guild = message.guild
        member = message.author
        if action in {"timeout", "kick", "ban", "quarantine"}:
            if member.id == getattr(guild, "owner_id", None):
                return f"{action}_failed:protected_guild_owner"
            if getattr(getattr(member, "guild_permissions", None), "administrator", None) is True:
                return f"{action}_failed:protected_administrator"
            bot_user_id = getattr(getattr(self.bot, "user", None), "id", None)
            if getattr(member, "bot", None) is True or (
                isinstance(member.id, int) and isinstance(bot_user_id, int) and member.id == bot_user_id
            ):
                return f"{action}_failed:protected_bot_account"

        recent_count = 0
        escalation_lookup_failed = False
        try:
            row = await self.bot.db.fetchone(
                "SELECT COUNT(*) as cnt FROM automod_violations "
                "WHERE guild_id=? AND user_id=? AND timestamp > datetime('now', '-24 hours')",
                (guild.id, member.id),
            )
            recent_count = int((row or {}).get("cnt") or 0)
        except Exception as exc:
            escalation_lookup_failed = True
            logger.error("AutoMod escalation lookup failed for guild %s user %s: %s", guild.id, member.id, exc)

        settings: dict = {}
        try:
            settings = await self._get_settings(guild.id)
        except Exception as exc:
            logger.error("AutoMod settings lookup failed while enforcing guild %s: %s", guild.id, exc)

        infraction_number = recent_count + 1
        active_reason = reason
        policy = settings.get("punishment_escalation", "[]")
        try:
            policy = json.loads(policy) if isinstance(policy, str) else policy
        except (TypeError, ValueError):
            logger.error("Invalid AutoMod escalation policy for guild %s; using built-in policy.", guild.id)
            policy = []
        if isinstance(policy, list) and policy:
            for step in sorted(policy, key=lambda item: int(item.get("threshold", 0))):
                threshold = int(step.get("threshold", 0))
                step_action = step.get("action")
                if threshold > infraction_number:
                    break
                if step_action in VALID_ACTIONS and threshold > 0:
                    action = step_action
                    duration_seconds = max(1, min(int(step.get("duration_seconds", duration_seconds)), 2_419_200))
                    active_reason = f"Escalation #{infraction_number}: {reason}"
        elif infraction_number >= 5:
            action, duration_seconds = "timeout", 3600
            active_reason = f"Automated Punishment Ladder (Infraction #{infraction_number} in 24h): {reason}"
        elif infraction_number >= 3:
            action, duration_seconds = "timeout", 600
            active_reason = f"Automated Punishment Ladder (Infraction #{infraction_number} in 24h): {reason}"

        bot_member = getattr(guild, "me", None)
        permissions = None
        if bot_member is not None:
            try:
                permissions = message.channel.permissions_for(bot_member)
            except (AttributeError, TypeError):
                permissions = getattr(bot_member, "guild_permissions", None)

        def permission_missing(permission: str) -> bool:
            return permissions is not None and getattr(permissions, permission, None) is False

        if action == "delete" and permission_missing("manage_messages"):
            return "delete_failed:missing_manage_messages"

        deleted = False
        delete_error = ""
        try:
            await message.delete()
            deleted = True
        except discord.NotFound:
            deleted = True
        except Exception as exc:
            delete_error = type(exc).__name__
            logger.warning("AutoMod could not delete message %s: %s", getattr(message, "id", "?"), exc)

        suffix = "+delete" if deleted else "+delete_failed"
        if action == "delete":
            result = "delete" if deleted else "delete_failed"
        elif action == "warn":
            try:
                await message.channel.send(
                    f"⚠️ {member.mention} your message was removed: **{active_reason}**",
                    delete_after=8,
                )
                result = f"warn{suffix}"
            except Exception as exc:
                logger.warning("AutoMod warning failed for user %s: %s", member.id, exc)
                result = f"warn_failed{suffix}:{type(exc).__name__}"
        elif action == "timeout":
            if permission_missing("moderate_members"):
                result = f"timeout_failed{suffix}:missing_moderate_members"
            else:
                try:
                    bot_position = getattr(getattr(bot_member, "top_role", None), "position", None)
                    member_position = getattr(getattr(member, "top_role", None), "position", None)
                    if isinstance(bot_position, int) and isinstance(member_position, int) and bot_position <= member_position:
                        raise PermissionError("bot_role_hierarchy")
                    until = datetime.now(timezone.utc) + timedelta(seconds=duration_seconds)
                    await member.timeout(until, reason=f"AutoMod: {active_reason}")
                    result = f"timeout_{max(1, duration_seconds // 60)}m{suffix}"
                except Exception as exc:
                    logger.warning("AutoMod timeout failed for user %s: %s", member.id, exc)
                    error_detail = str(exc) if isinstance(exc, PermissionError) else type(exc).__name__
                    result = f"timeout_{max(1, duration_seconds // 60)}m_failed{suffix}:{error_detail}"
                else:
                    try:
                        await message.channel.send(
                            f"🛑 {member.mention} has been placed in timeout for "
                            f"{max(1, duration_seconds // 60)}m: **{active_reason}**",
                            delete_after=10,
                        )
                    except Exception as exc:
                        logger.warning("AutoMod timeout notification failed for user %s: %s", member.id, exc)
                        result = f"{result}+notification_failed:{type(exc).__name__}"
        elif action == "kick":
            if permission_missing("kick_members"):
                result = f"kick_failed{suffix}:missing_kick_members"
            else:
                try:
                    bot_position = getattr(getattr(bot_member, "top_role", None), "position", None)
                    member_position = getattr(getattr(member, "top_role", None), "position", None)
                    if isinstance(bot_position, int) and isinstance(member_position, int) and bot_position <= member_position:
                        raise PermissionError("bot_role_hierarchy")
                    await member.kick(reason=f"AutoMod: {active_reason}")
                    result = f"kick{suffix}"
                except Exception as exc:
                    logger.warning("AutoMod kick failed for user %s: %s", member.id, exc)
                    result = f"kick_failed{suffix}:{type(exc).__name__}"
        elif action == "ban":
            if permission_missing("ban_members"):
                result = f"ban_failed{suffix}:missing_ban_members"
            else:
                try:
                    bot_position = getattr(getattr(bot_member, "top_role", None), "position", None)
                    member_position = getattr(getattr(member, "top_role", None), "position", None)
                    if isinstance(bot_position, int) and isinstance(member_position, int) and bot_position <= member_position:
                        raise PermissionError("bot_role_hierarchy")
                    await member.ban(reason=f"AutoMod: {active_reason}", delete_message_seconds=0)
                    result = f"ban{suffix}"
                except Exception as exc:
                    logger.warning("AutoMod ban failed for user %s: %s", member.id, exc)
                    result = f"ban_failed{suffix}:{type(exc).__name__}"
        elif action == "quarantine":
            role_id = settings.get("quarantine_role_id")
            role = guild.get_role(role_id) if role_id and hasattr(guild, "get_role") else None
            if not role:
                result = f"quarantine_failed{suffix}:quarantine_role_not_configured"
            elif permission_missing("manage_roles"):
                result = f"quarantine_failed{suffix}:missing_manage_roles"
            else:
                try:
                    bot_position = getattr(getattr(bot_member, "top_role", None), "position", None)
                    member_position = getattr(getattr(member, "top_role", None), "position", None)
                    if isinstance(bot_position, int) and isinstance(member_position, int) and bot_position <= member_position:
                        raise PermissionError("bot_role_hierarchy")
                    await member.add_roles(role, reason=f"AutoMod: {active_reason}")
                    result = f"quarantine{suffix}"
                except Exception as exc:
                    logger.warning("AutoMod quarantine failed for user %s: %s", member.id, exc)
                    result = f"quarantine_failed{suffix}:{type(exc).__name__}"
        else:
            try:
                content = f"Your message in **{guild.name}** was removed: **{active_reason}**"
                queue_service = getattr(self.bot, "dm_queue_service", None)
                if queue_service:
                    await queue_service.enqueue(
                        recipient_id=member.id,
                        guild_id=guild.id,
                        message_type="automod",
                        content=content,
                        idempotency_key=f"automod:{guild.id}:{message.id}:{member.id}",
                    )
                else:
                    await member.send(content)
                result = f"dm{suffix}"
            except Exception as exc:
                logger.warning("AutoMod DM failed for user %s: %s", member.id, exc)
                result = f"dm_failed{suffix}:{type(exc).__name__}"

        if escalation_lookup_failed and "_failed" not in result:
            logger.warning("AutoMod used base action because escalation history was unavailable.")
        if not deleted and delete_error:
            result = f"{result}:{delete_error}" if ":" not in result else f"{result}:delete:{delete_error}"
        return result

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        await self._inspect_message(message, check_flood=True)

    @commands.Cog.listener()
    async def on_message_edit(self, before: discord.Message, after: discord.Message) -> None:
        if getattr(before, "content", None) == getattr(after, "content", None):
            return
        await self._inspect_message(after, check_flood=False)

    async def _inspect_message(self, message: discord.Message, *, check_flood: bool = True) -> None:
        if not message.guild or message.author.bot:
            return
        if not isinstance(message.author, discord.Member):
            return
        if not await self._claim_message_event(message):
            return

        guild_id = message.guild.id
        settings = await self._get_settings(guild_id)
        if not settings.get("enabled"):
            return

        try:
            exempt_roles = json.loads(settings.get("exempt_roles", "[]") or "[]")
            exempt_channels = json.loads(settings.get("exempt_channels", "[]") or "[]")
        except Exception:
            exempt_roles, exempt_channels = [], []

        if self._is_exempt(message.author, message.channel, exempt_roles, exempt_channels):
            return

        content = message.content
        channel_id = message.channel.id
        user_id = message.author.id
        max_message_length = int(settings.get("max_message_length", 2000) or 0)
        if max_message_length > 0 and len(content) > max_message_length:
            action = self._configured_action(settings, "message_length", "delete")
            applied = await self._apply_action(message, action, reason="Message length limit exceeded")
            await self._log_violation(
                guild_id, user_id, "message_length", f"{len(content)} characters", applied, channel_id, message.id
            )
            return

        # 0. Zero-Day Threat Intelligence: Malicious Phishing & Token-Grabber Detection
        if settings.get("phishing_protection", 1):
            try:
                allowlist = json.loads(settings.get("phishing_allowlist", "[]") or "[]")
            except Exception:
                allowlist = []
            is_threat, threat_url, threat_reason = self.threat_service.scan_message(content, allowlist=allowlist)
            if is_threat:
                # Immediate escalation: 1-hour timeout for zero-day phishing / token grabbers
                action = self._configured_action(settings, "phishing", "timeout")
                applied = await self._apply_action(message, action, 3600, reason=threat_reason or "Malicious Phishing / Scam URL Detected")
                await self._log_violation(guild_id, user_id, "phishing_threat", threat_url or content[:100], applied, channel_id, message.id)
                logger.warning(
                    "AutoMod blocked phishing URL in guild %d from user %d: %s (%s)",
                    guild_id, user_id, threat_url, threat_reason,
                )
                return

        # 0b. Dangerous attachment extension protection
        if settings.get("dangerous_attachments_blocked", 1):
            for att in getattr(message, "attachments", []) or []:
                fname = (getattr(att, "filename", "") or "").lower().strip()
                if fname.endswith(DANGEROUS_EXTENSIONS):
                    action = self._configured_action(settings, "attachment", "timeout")
                    applied = await self._apply_action(message, action, 300, reason=f"Dangerous attachment blocked ({fname})")
                    await self._log_violation(guild_id, user_id, "dangerous_attachment", fname, applied, channel_id, message.id)
                    return

        # 0c. Sticker spam protection
        stickers = getattr(message, "stickers", []) or []
        if len(stickers) > 3:
            action = self._configured_action(settings, "sticker", "warn")
            applied = await self._apply_action(message, action, reason=f"Sticker spam ({len(stickers)} stickers)")
            await self._log_violation(guild_id, user_id, "sticker_spam", f"{len(stickers)} stickers", applied, channel_id, message.id)
            return

        # 1. Bad words filter
        if settings.get("bad_words_enabled"):
            try:
                bad_words = json.loads(settings.get("bad_words_list", "[]") or "[]")
                content_lower = content.lower()
                for word in bad_words:
                    word_pattern = r"(?<!\w)" + re.escape(str(word).lower()) + r"(?!\w)"
                    if re.search(word_pattern, content_lower, re.IGNORECASE):
                        action = self._configured_action(settings, "bad_words", "warn")
                        applied = await self._apply_action(message, action, reason="Bad word filter")
                        await self._log_violation(guild_id, user_id, "bad_word", word, applied, channel_id, message.id)
                        return
            except (TypeError, ValueError) as exc:
                logger.error("Bad-words configuration is invalid for guild %s: %s", guild_id, exc)

        # 2. Custom rules (regex/word/domain)
        custom_rules = await self._get_custom_rules(guild_id)
        for rule in custom_rules:
            matched = False
            match_text = ""
            try:
                if rule["rule_type"] == "regex":
                    m = re.search(rule["pattern"], content, re.IGNORECASE)
                    if m:
                        matched = True
                        match_text = m.group(0)
                elif rule["rule_type"] == "word":
                    if rule["pattern"].lower() in content.lower():
                        matched = True
                        match_text = rule["pattern"]
                elif rule["rule_type"] == "domain":
                    if rule["pattern"].lower() in content.lower():
                        matched = True
                        match_text = rule["pattern"]
            except (re.error, TypeError, KeyError) as exc:
                logger.error("Skipping invalid AutoMod rule in guild %s: %s", guild_id, exc)
            if matched:
                applied = await self._apply_action(message, rule.get("action", "delete"),
                                          rule.get("duration_seconds", 300), reason=f"Rule: {rule['name']}")
                await self._log_violation(guild_id, user_id, f"rule:{rule['name']}", match_text, applied, channel_id, message.id)
                return

        # 3. Invite filter
        if settings.get("invites_blocked"):
            m = INVITE_PATTERN.search(content)
            if m:
                invite_code = m.group(1).lower()
                whitelist_raw = settings.get("invite_whitelist", "[]") or "[]"
                try:
                    whitelist = [x.lower() for x in json.loads(whitelist_raw)]
                except Exception:
                    whitelist = []

                # Allow current guild's vanity URL or explicitly whitelisted invite codes
                vanity_code = getattr(message.guild, "vanity_url_code", None)
                is_whitelisted = (invite_code in whitelist) or (bool(vanity_code) and invite_code == vanity_code.lower())

                if not is_whitelisted:
                    action = self._configured_action(settings, "invites", "warn")
                    applied = await self._apply_action(message, action, reason="Discord invite links are not allowed")
                    await self._log_violation(guild_id, user_id, "invite_link", content[:100], applied, channel_id, message.id)
                    return

        # 4. Link filter
        try:
            blocked_domains = json.loads(settings.get("blocked_domains", "[]") or "[]")
        except (TypeError, ValueError):
            blocked_domains = []
            logger.error("Blocked-domain configuration is invalid for guild %s.", guild_id)
        urls = URL_PATTERN.findall(content)
        blocked_domain = None
        for url in urls:
            host = (urlsplit(url).hostname or "").casefold().rstrip(".")
            for domain in blocked_domains:
                normalized_domain = str(domain).casefold().strip().lstrip(".").rstrip(".")
                if normalized_domain and (host == normalized_domain or host.endswith("." + normalized_domain)):
                    blocked_domain = normalized_domain
                    break
            if blocked_domain:
                break
        if blocked_domain:
            action = self._configured_action(settings, "blocked_domain", "delete")
            applied = await self._apply_action(message, action, reason=f"Blocked domain: {blocked_domain}")
            await self._log_violation(guild_id, user_id, "blocked_domain", blocked_domain, applied, channel_id, message.id)
            return
        if settings.get("links_blocked"):
            if urls:
                action = self._configured_action(settings, "links", "warn")
                applied = await self._apply_action(message, action, reason="External links are not allowed")
                await self._log_violation(guild_id, user_id, "external_link", content[:100], applied, channel_id, message.id)
                return

        # 5. Caps filter
        if settings.get("caps_enabled"):
            min_chars = settings.get("caps_min_chars", 10)
            caps_pct = settings.get("caps_percentage", 70)
            letters = [c for c in content if c.isalpha()]
            if len(letters) >= min_chars:
                upper_pct = sum(1 for c in letters if c.isupper()) / len(letters) * 100
                if upper_pct >= caps_pct:
                    action = self._configured_action(settings, "caps", "warn")
                    applied = await self._apply_action(message, action, reason="Excessive caps")
                    await self._log_violation(guild_id, user_id, "caps", content[:100], applied, channel_id, message.id)
                    return

        # 6. Emoji filter
        if settings.get("emojis_enabled"):
            emoji_limit = settings.get("emoji_limit", 8)
            emoji_count = len(re.findall(r"<a?:[^:]+:\d+>|[\U00010000-\U0010ffff]", content))
            if emoji_count > emoji_limit:
                action = self._configured_action(settings, "emoji", "warn")
                applied = await self._apply_action(message, action, reason=f"Too many emojis (max {emoji_limit})")
                await self._log_violation(guild_id, user_id, "emoji_spam", f"{emoji_count} emojis", applied, channel_id, message.id)
                return

        # 7. Mention filter
        if settings.get("mentions_enabled", 1):
            if len(self._mention_tracker) > 50:
                self._sweep_stale_trackers()
            mention_limit = int(settings.get("mention_limit", 5) or 5)
            mention_count = count_mention_occurrences(content)
            if mention_count > mention_limit:
                if not await self._claim_mention_action(message):
                    return
                async with self._state_lock:
                    users = self._mention_tracker.get(guild_id)
                    if users:
                        users.pop(user_id, None)
                        if not users:
                            self._mention_tracker.pop(guild_id, None)
                action = self._configured_action(settings, "mentions", "timeout")
                applied = await self._apply_action(message, action, 300, reason=f"Mass mention (>{mention_limit})")
                await self._log_violation(guild_id, user_id, "mass_mention", f"{mention_count} mentions", applied, channel_id, message.id)
                return
            if check_flood and mention_count:
                window = max(1, min(300, int(settings.get("mention_window_seconds", 5) or 5)))
                threshold = max(1, min(100, int(settings.get("mention_window_limit", 10) or 10)))
                async with self._state_lock:
                    cutoff = datetime.now(timezone.utc) - timedelta(seconds=window)
                    history = [
                        (ts, count)
                        for ts, count in self._mention_tracker[guild_id][user_id]
                        if ts > cutoff
                    ]
                    history.append((datetime.now(timezone.utc), mention_count))
                    total_mentions = sum(count for _, count in history)
                    mention_burst = total_mentions > threshold
                    if mention_burst:
                        self._mention_tracker[guild_id].pop(user_id, None)
                        if not self._mention_tracker[guild_id]:
                            self._mention_tracker.pop(guild_id, None)
                    else:
                        self._mention_tracker[guild_id][user_id] = history
                if mention_burst:
                    if not await self._claim_mention_action(message):
                        return
                    action = self._configured_action(settings, "mentions", "timeout")
                    applied = await self._apply_action(message, action, 300, reason="Mention flooding")
                    await self._log_violation(
                        guild_id, user_id, "mention_flood", f"{total_mentions} mentions/{window}s", applied, channel_id, message.id
                    )
                    return

        # 8. Flood filter
        if check_flood and settings.get("flood_enabled", 1):
            if len(self._flood_tracker) > 50 or len(self._duplicate_tracker) > 50:
                self._sweep_stale_trackers()
            flood_interval = settings.get("flood_interval_seconds", 1.0)
            flood_messages = int(settings.get("flood_messages", settings.get("repeat_threshold", 5)) or 5)
            flood_messages = max(2, min(30, flood_messages))
            self._flood_tracker[guild_id][user_id].append(datetime.now(timezone.utc))
            cutoff = datetime.now(timezone.utc) - timedelta(seconds=max(1.0, float(flood_interval)))
            self._flood_tracker[guild_id][user_id] = [
                t for t in self._flood_tracker[guild_id][user_id] if t > cutoff
            ]
            if len(self._flood_tracker[guild_id][user_id]) >= flood_messages:
                action = self._configured_action(settings, "flood", "timeout")
                applied = await self._apply_action(message, action, 60, reason="Message flooding")
                await self._log_violation(guild_id, user_id, "flood", f"{len(self._flood_tracker[guild_id][user_id])} msgs/{flood_interval}s", applied, channel_id, message.id)
                self._flood_tracker[guild_id][user_id].clear()
                return

        # 8b. Duplicate content filter (15s rolling window)
        if check_flood and settings.get("repeat_enabled", 1):
            norm_text = re.sub(r"\s+", " ", content.strip().lower())
            if len(norm_text) >= 8:
                now_utc = datetime.now(timezone.utc)
                dup_cutoff = now_utc - timedelta(seconds=15)
                history = [
                    (txt, ts) for (txt, ts) in self._duplicate_tracker[guild_id][user_id]
                    if ts > dup_cutoff
                ]
                history.append((norm_text, now_utc))
                self._duplicate_tracker[guild_id][user_id] = history
                if sum(1 for txt, _ in history if txt == norm_text) >= 3:
                    action = self._configured_action(settings, "repeat", "timeout")
                    applied = await self._apply_action(message, action, 120, reason="Repeated duplicate message spam")
                    await self._log_violation(guild_id, user_id, "duplicate_spam", norm_text[:100], applied, channel_id, message.id)
                    self._duplicate_tracker[guild_id][user_id].clear()
                    return

        # 9. Zalgo glitch text filter
        if settings.get("zalgo_blocked", 1):
            zalgo_chars = ZALGO_PATTERN.findall(content)
            if len(zalgo_chars) >= 6:
                action = self._configured_action(settings, "zalgo", "warn")
                applied = await self._apply_action(message, action, reason="Zalgo text / character glitching is prohibited")
                await self._log_violation(guild_id, user_id, "zalgo_text", f"{len(zalgo_chars)} combining chars", applied, channel_id, message.id)
                return

    async def evaluate_message(self, guild_id: int, content: str) -> List[dict]:
        """Evaluate sample content without mutating state or invoking Discord actions."""
        settings = await self._get_settings(guild_id)
        if not settings.get("enabled"):
            return []

        hits: List[dict] = []

        def add(rule: str, reason: str, default_action: str) -> None:
            hits.append({
                "rule": rule,
                "reason": reason,
                "action": self._configured_action(settings, rule, default_action),
            })

        text = content or ""
        lowered = text.casefold()
        max_length = int(settings.get("max_message_length", 2000) or 0)
        if max_length and len(text) > max_length:
            add("message_length", f"{len(text)} characters (limit {max_length})", "delete")
        if settings.get("bad_words_enabled"):
            try:
                words = json.loads(settings.get("bad_words_list", "[]") or "[]")
            except (TypeError, ValueError):
                words = []
            if any(re.search(r"(?<!\w)" + re.escape(str(word).casefold()) + r"(?!\w)", lowered) for word in words):
                add("bad_words", "blocked word or phrase", "warn")
        if settings.get("invites_blocked") and INVITE_PATTERN.search(text):
            add("invites", "Discord invite URL", "warn")

        urls = URL_PATTERN.findall(text)
        try:
            blocked_domains = json.loads(settings.get("blocked_domains", "[]") or "[]")
        except (TypeError, ValueError):
            blocked_domains = []
        hosts = [(urlsplit(url).hostname or "").casefold().rstrip(".") for url in urls]
        if any(
            domain and any(host == domain or host.endswith("." + domain) for host in hosts)
            for domain in (str(item).casefold().strip().lstrip(".").rstrip(".") for item in blocked_domains)
        ):
            add("blocked_domain", "blocked domain", "delete")
        elif settings.get("links_blocked") and urls:
            add("links", "external URL", "warn")

        if settings.get("caps_enabled"):
            letters = [char for char in text if char.isalpha()]
            if len(letters) >= int(settings.get("caps_min_chars", 10) or 10):
                caps_pct = 100 * sum(char.isupper() for char in letters) / len(letters)
                if caps_pct >= int(settings.get("caps_percentage", 70) or 70):
                    add("caps", f"{caps_pct:.0f}% uppercase", "warn")
        if settings.get("emojis_enabled"):
            emoji_count = len(re.findall(r"<a?:[^:]+:\d+>|[\U00010000-\U0010ffff]", text))
            if emoji_count > int(settings.get("emoji_limit", 8) or 8):
                add("emoji", f"{emoji_count} emoji-like characters", "warn")
        mention_count = count_mention_occurrences(text)
        if settings.get("mentions_enabled", 1) and mention_count > int(settings.get("mention_limit", 5) or 5):
            add("mentions", f"{mention_count} mentions", "timeout")
        try:
            for rule in await self._get_custom_rules(guild_id):
                rule_type, pattern = rule["rule_type"], rule["pattern"]
                matched = (
                    bool(re.search(pattern, text, re.IGNORECASE))
                    if rule_type == "regex"
                    else pattern.casefold() in lowered
                    if rule_type in {"word", "domain"}
                    else False
                )
                if matched:
                    hits.append({"rule": rule["name"], "reason": f"custom {rule_type} rule", "action": rule["action"]})
        except (re.error, KeyError, TypeError) as exc:
            logger.error("AutoMod dry-run skipped invalid custom rule for guild %s: %s", guild_id, exc)

        return hits

    async def sync_native_automod(self, guild: discord.Guild, settings: Optional[dict] = None) -> Tuple[bool, str]:
        """Synchronize KROVEX bad-words/mention settings to Discord's native AutoMod API."""
        me = getattr(guild, "me", None)
        if me and not getattr(getattr(me, "guild_permissions", None), "manage_guild", False):
            return False, "Missing `Manage Server` permission to sync Discord AutoMod."
        cfg = settings or await self._get_settings(guild.id)
        try:
            bad_words = json.loads(cfg.get("bad_words_list", "[]") or "[]")
        except Exception:
            bad_words = []
        keywords = [str(w)[:100] for w in bad_words if str(w).strip()][:100]
        if not keywords:
            return False, "No bad words configured to sync to native Discord AutoMod."

        rule_name = "KROVEX Native Shield"
        try:
            existing_rules = await guild.fetch_automod_rules()
            target_rule = next((r for r in existing_rules if getattr(r, "name", "") == rule_name), None)
            trigger = discord.AutoModTrigger(
                type=discord.AutoModRuleTriggerType.keyword,
                keyword_filter=keywords,
            )
            actions = [discord.AutoModRuleAction(type=discord.AutoModRuleActionType.block_message)]
            if target_rule is not None:
                await target_rule.edit(
                    trigger=trigger,
                    actions=actions,
                    enabled=bool(cfg.get("enabled", 1) and cfg.get("bad_words_enabled", 0)),
                    reason="KROVEX Native AutoMod Sync",
                )
                return True, f"Updated native Discord AutoMod rule `{rule_name}` ({len(keywords)} keywords)."
            await guild.create_automod_rule(
                name=rule_name,
                event_type=discord.AutoModRuleEventType.message_send,
                trigger=trigger,
                actions=actions,
                enabled=bool(cfg.get("enabled", 1) and cfg.get("bad_words_enabled", 0)),
                reason="KROVEX Native AutoMod Sync",
            )
            return True, f"Created native Discord AutoMod rule `{rule_name}` ({len(keywords)} keywords)."
        except discord.Forbidden:
            return False, "Missing Discord permissions to manage AutoMod rules."
        except Exception as exc:
            return False, f"Native AutoMod sync failed: {exc}"


async def setup(bot: "DeathBot") -> None:
    await bot.add_cog(AutoModService(bot))
