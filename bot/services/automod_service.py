"""AutoMod service: on_message event listener and rule enforcement pipeline."""
from __future__ import annotations
import json
import re
import asyncio
import time
from collections import defaultdict
from datetime import datetime, timezone, timedelta
from typing import TYPE_CHECKING, Dict, List, Optional, Tuple
import discord
from discord.ext import commands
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


class AutoModService(commands.Cog):
    """Monitors messages and enforces automod rules."""

    def __init__(self, bot: "DeathBot") -> None:
        self.bot = bot
        self.threat_service = get_threat_service()
        # Flood tracking: guild_id -> user_id -> list of message timestamps
        self._flood_tracker: Dict[int, Dict[int, List[datetime]]] = defaultdict(lambda: defaultdict(list))
        # Duplicate content tracking: guild_id -> user_id -> list of (normalized_text, timestamp)
        self._duplicate_tracker: Dict[int, Dict[int, List[Tuple[str, datetime]]]] = defaultdict(lambda: defaultdict(list))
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
                              matched: str, action: str, channel_id: int) -> None:
        await self.bot.db.execute(
            "INSERT INTO automod_violations (guild_id, user_id, rule_type, matched_content, action_taken, channel_id) VALUES (?,?,?,?,?,?)",
            (guild_id, user_id, rule_type, matched[:500], action, channel_id)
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
        deleted = False
        try:
            await message.delete()
            deleted = True
        except discord.NotFound:
            deleted = True
        except Exception as exc:
            logger.warning("AutoMod could not delete message %s: %s", getattr(message, "id", "?"), exc)

        # Check rolling 24h violation count for automated punishment ladder escalation
        recent_count = 0
        try:
            if hasattr(self.bot, "db") and self.bot.db:
                row = await self.bot.db.fetchone(
                    "SELECT COUNT(*) as cnt FROM automod_violations WHERE guild_id=? AND user_id=? AND timestamp > datetime('now', '-24 hours')",
                    (message.guild.id, message.author.id)
                )
                if row:
                    recent_count = row.get("cnt") or 0
        except Exception:
            pass

        # Automated Punishment Escalation Ladder:
        # 5+ infractions -> 1-hour timeout
        # 3-4 infractions -> 10-minute timeout
        # <3 infractions -> base action
        escalated_reason = None
        infraction_number = recent_count + 1
        if infraction_number >= 5:
            action = "timeout"
            duration_seconds = 3600
            escalated_reason = f"Automated Punishment Ladder (Infraction #{infraction_number} in 24h): {reason}"
        elif infraction_number >= 3:
            action = "timeout"
            duration_seconds = 600
            escalated_reason = f"Automated Punishment Ladder (Infraction #{infraction_number} in 24h): {reason}"

        active_reason = escalated_reason or reason
        suffix = "+delete" if deleted else "+delete_failed"

        if action == "delete":
            return "delete" if deleted else "delete_failed"

        if action == "warn":
            try:
                await message.channel.send(
                    f"⚠️ {message.author.mention} your message was removed: **{active_reason}**",
                    delete_after=8
                )
            except Exception as exc:
                logger.warning("AutoMod warning failed for user %s: %s", message.author.id, exc)
                return f"warn_failed{suffix}"
            return f"warn{suffix}"
        elif action == "timeout":
            try:
                until = datetime.now(timezone.utc) + timedelta(seconds=duration_seconds)
                await message.author.timeout(until, reason=f"AutoMod: {active_reason}")
                await message.channel.send(
                    f"🛑 {message.author.mention} has been placed in timeout for {max(1, duration_seconds // 60)}m: **{active_reason}**",
                    delete_after=10
                )
            except Exception as exc:
                logger.warning("AutoMod timeout failed for user %s: %s", message.author.id, exc)
                return f"timeout_{max(1, duration_seconds // 60)}m_failed{suffix}"
            return f"timeout_{max(1, duration_seconds // 60)}m{suffix}"
        elif action == "dm":
            try:
                content = f"Your message in **{message.guild.name}** was removed: **{active_reason}**"
                queue_service = getattr(self.bot, "dm_queue_service", None)
                if queue_service:
                    await queue_service.enqueue(
                        recipient_id=message.author.id,
                        guild_id=message.guild.id,
                        message_type="automod",
                        content=content,
                        idempotency_key=f"automod:{message.guild.id}:{message.id}:{message.author.id}",
                    )
                else:
                    await message.author.send(content)
            except Exception as exc:
                logger.warning("AutoMod DM failed for user %s: %s", message.author.id, exc)
                return f"dm_failed{suffix}"
            return f"dm{suffix}"
        return f"{action}_unsupported{suffix}"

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

        # 0. Zero-Day Threat Intelligence: Malicious Phishing & Token-Grabber Detection
        if settings.get("phishing_protection", 1):
            try:
                allowlist = json.loads(settings.get("phishing_allowlist", "[]") or "[]")
            except Exception:
                allowlist = []
            is_threat, threat_url, threat_reason = self.threat_service.scan_message(content, allowlist=allowlist)
            if is_threat:
                # Immediate escalation: 1-hour timeout for zero-day phishing / token grabbers
                applied = await self._apply_action(message, "timeout", 3600, reason=threat_reason or "Malicious Phishing / Scam URL Detected")
                await self._log_violation(guild_id, user_id, "phishing_threat", threat_url or content[:100], applied, channel_id)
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
                    applied = await self._apply_action(message, "timeout", 300, reason=f"Dangerous attachment blocked ({fname})")
                    await self._log_violation(guild_id, user_id, "dangerous_attachment", fname, applied, channel_id)
                    return

        # 0c. Sticker spam protection
        stickers = getattr(message, "stickers", []) or []
        if len(stickers) > 3:
            applied = await self._apply_action(message, "warn", reason=f"Sticker spam ({len(stickers)} stickers)")
            await self._log_violation(guild_id, user_id, "sticker_spam", f"{len(stickers)} stickers", applied, channel_id)
            return

        # 1. Bad words filter
        if settings.get("bad_words_enabled"):
            try:
                bad_words = json.loads(settings.get("bad_words_list", "[]") or "[]")
                content_lower = content.lower()
                for word in bad_words:
                    if word.lower() in content_lower:
                        applied = await self._apply_action(message, "warn", reason="Bad word filter")
                        await self._log_violation(guild_id, user_id, "bad_word", word, applied, channel_id)
                        return
            except Exception:
                pass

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
            except Exception:
                pass
            if matched:
                applied = await self._apply_action(message, rule.get("action", "delete"),
                                          rule.get("duration_seconds", 300), reason=f"Rule: {rule['name']}")
                await self._log_violation(guild_id, user_id, f"rule:{rule['name']}", match_text, applied, channel_id)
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
                    applied = await self._apply_action(message, "warn", reason="Discord invite links are not allowed")
                    await self._log_violation(guild_id, user_id, "invite_link", content[:100], applied, channel_id)
                    return

        # 4. Link filter
        if settings.get("links_blocked"):
            if URL_PATTERN.search(content):
                applied = await self._apply_action(message, "warn", reason="External links are not allowed")
                await self._log_violation(guild_id, user_id, "external_link", content[:100], applied, channel_id)
                return

        # 5. Caps filter
        if settings.get("caps_enabled"):
            min_chars = settings.get("caps_min_chars", 10)
            caps_pct = settings.get("caps_percentage", 70)
            letters = [c for c in content if c.isalpha()]
            if len(letters) >= min_chars:
                upper_pct = sum(1 for c in letters if c.isupper()) / len(letters) * 100
                if upper_pct >= caps_pct:
                    applied = await self._apply_action(message, "warn", reason="Excessive caps")
                    await self._log_violation(guild_id, user_id, "caps", content[:100], applied, channel_id)
                    return

        # 6. Emoji filter
        if settings.get("emojis_enabled"):
            emoji_limit = settings.get("emoji_limit", 8)
            emoji_count = len(re.findall(r"<a?:[^:]+:\d+>|[\U00010000-\U0010ffff]", content))
            if emoji_count > emoji_limit:
                applied = await self._apply_action(message, "warn", reason=f"Too many emojis (max {emoji_limit})")
                await self._log_violation(guild_id, user_id, "emoji_spam", f"{emoji_count} emojis", applied, channel_id)
                return

        # 7. Mention filter
        if settings.get("mentions_enabled", 1):
            mention_limit = settings.get("mention_limit", 5)
            mention_count = len(message.mentions) + len(message.role_mentions)
            if mention_count > mention_limit:
                applied = await self._apply_action(message, "timeout", 300, reason=f"Mass mention (>{mention_limit})")
                await self._log_violation(guild_id, user_id, "mass_mention", f"{mention_count} mentions", applied, channel_id)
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
            if len(self._flood_tracker[guild_id][user_id]) > flood_messages:
                applied = await self._apply_action(message, "timeout", 60, reason="Message flooding")
                await self._log_violation(guild_id, user_id, "flood", f"{len(self._flood_tracker[guild_id][user_id])} msgs/{flood_interval}s", applied, channel_id)
                self._flood_tracker[guild_id][user_id].clear()
                return

        # 8b. Duplicate content filter (15s rolling window)
        if check_flood:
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
                    applied = await self._apply_action(message, "timeout", 120, reason="Repeated duplicate message spam")
                    await self._log_violation(guild_id, user_id, "duplicate_spam", norm_text[:100], applied, channel_id)
                    self._duplicate_tracker[guild_id][user_id].clear()
                    return

        # 9. Zalgo glitch text filter
        if settings.get("zalgo_blocked", 1):
            zalgo_chars = ZALGO_PATTERN.findall(content)
            if len(zalgo_chars) >= 6:
                applied = await self._apply_action(message, "warn", reason="Zalgo text / character glitching is prohibited")
                await self._log_violation(guild_id, user_id, "zalgo_text", f"{len(zalgo_chars)} combining chars", applied, channel_id)
                return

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
