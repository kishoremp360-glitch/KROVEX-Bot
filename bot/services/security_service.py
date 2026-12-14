"""Security service: event-driven anti-nuke, anti-raid, and incident tracking."""
from __future__ import annotations

import asyncio
import hashlib
import json
import re
import unicodedata
from collections import defaultdict
from datetime import datetime, timezone, timedelta
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple

import discord
from discord.ext import commands

from bot.utils.emojis import KrovexEmoji
from bot.utils.logger import get_logger

if TYPE_CHECKING:
    from bot.core.bot import DeathBot

logger = get_logger("death_bot.security")

QUARANTINE_ROLE_NAME = "⚠️ Quarantined"
DANGEROUS_PERMISSIONS = (
    "administrator",
    "manage_guild",
    "manage_roles",
    "manage_channels",
    "ban_members",
    "kick_members",
    "manage_webhooks",
    "mention_everyone",
)


def _encode_perm_state(value: Optional[bool]) -> str:
    if value is True:
        return "true"
    if value is False:
        return "false"
    return "none"


def _decode_perm_state(value: Optional[str]) -> Optional[bool]:
    if value == "true":
        return True
    if value == "false":
        return False
    return None


SUSPICIOUS_NAME_PATTERN = re.compile(
    r"(discord\.gg/|nitro|airdrop|free.?gift|hypesquad|support_?\d+|admin_?\d+|\d{5,}$)",
    re.IGNORECASE,
)


def compute_join_risk_score(
    member: discord.Member,
    age_threshold_hours: int = 24,
    join_count: int = 1,
    join_rate_max: int = 5,
) -> Tuple[int, List[str]]:
    """Compute a composite 0-100 join risk score from multiple observable signals."""
    score = 0
    signals: List[str] = []

    created_at = getattr(member, "created_at", None)
    if isinstance(created_at, datetime) and age_threshold_hours > 0:
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=timezone.utc)
        age = datetime.now(timezone.utc) - created_at
        if age < timedelta(hours=age_threshold_hours):
            score += 35
            signals.append(f"new_account(<{age_threshold_hours}h)")
            if age < timedelta(hours=1):
                score += 15
                signals.append("ultra_new(<1h)")

    if getattr(member, "avatar", None) is None:
        score += 15
        signals.append("default_avatar")

    username = f"{getattr(member, 'name', '')} {getattr(member, 'display_name', '')}".strip()
    if username and SUSPICIOUS_NAME_PATTERN.search(username):
        score += 25
        signals.append("suspicious_username")

    if join_rate_max > 0 and join_count >= join_rate_max:
        score += 35
        signals.append(f"raid_burst({join_count}/{join_rate_max})")

    return min(100, score), signals


_CONFUSABLE_CHARS = str.maketrans({
    "а": "a", "в": "b", "е": "e", "к": "k", "м": "m", "н": "h",
    "о": "o", "р": "p", "с": "c", "т": "t", "х": "x", "і": "i", "ԁ": "d",
    "0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t",
})


def normalize_impersonation_name(name: str) -> str:
    """Normalize display/username by removing zero-width chars, diacritics, and homoglyphs."""
    if not isinstance(name, str):
        return ""
    decomposed = unicodedata.normalize("NFKD", name)
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) not in ("Mn", "Cf"))
    mapped = stripped.lower().translate(_CONFUSABLE_CHARS)
    return re.sub(r"[^a-z0-9]", "", mapped)


def is_impersonation_lookalike(candidate: str, protected: str) -> bool:
    """Return True if candidate closely mimics a protected staff/owner name."""
    norm_p = normalize_impersonation_name(protected)
    norm_c = normalize_impersonation_name(candidate)
    if len(norm_p) < 3 or not norm_c:
        return False
    return norm_c == norm_p


def resolve_response_punishment(configured: str, explicitly_configured: bool, response_level: int) -> str:
    """Apply the security response-level ceiling to an event punishment policy."""
    if response_level <= 0:
        return "log_only"
    if response_level == 1:
        return configured if explicitly_configured else "log_only"
    if response_level == 2 and configured in ("ban", "kick"):
        return "timeout"
    return configured


def capture_guild_structure_snapshot(guild: discord.Guild) -> Dict[str, Any]:
    """Capture a lightweight, deterministic snapshot of guild roles and channels."""
    roles = []
    for r in getattr(guild, "roles", []):
        if getattr(r, "is_default", lambda: False)():
            continue
        roles.append({
            "id": int(r.id),
            "name": str(r.name),
            "permissions": int(getattr(getattr(r, "permissions", None), "value", 0)),
            "position": int(getattr(r, "position", 0)),
        })
    channels = []
    for ch in getattr(guild, "channels", []):
        channels.append({
            "id": int(ch.id),
            "name": str(ch.name),
            "type": str(getattr(ch, "type", "text")),
            "position": int(getattr(ch, "position", 0)),
        })
    payload = {
        "guild_id": int(guild.id),
        "guild_name": str(getattr(guild, "name", "")),
        "roles": sorted(roles, key=lambda x: x["id"]),
        "channels": sorted(channels, key=lambda x: x["id"]),
    }
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()
    payload["sha256"] = digest
    return payload


def diff_guild_structure(guild: discord.Guild, snapshot: Dict[str, Any]) -> Dict[str, List[str]]:
    """Compare live guild roles/channels against a saved snapshot for recovery preview."""
    live_roles = {int(r.id): r for r in getattr(guild, "roles", [])}
    live_channels = {int(ch.id): ch for ch in getattr(guild, "channels", [])}
    missing_roles = [
        r["name"] for r in snapshot.get("roles", []) if int(r["id"]) not in live_roles
    ]
    missing_channels = [
        c["name"] for c in snapshot.get("channels", []) if int(c["id"]) not in live_channels
    ]
    modified_roles = [
        r["name"]
        for r in snapshot.get("roles", [])
        if int(r["id"]) in live_roles
        and int(getattr(getattr(live_roles[int(r["id"])], "permissions", None), "value", 0)) != int(r["permissions"])
    ]
    return {
        "missing_roles": missing_roles,
        "missing_channels": missing_channels,
        "modified_roles": modified_roles,
    }


async def safe_lockdown_guild(
    guild: discord.Guild,
    db: Any,
    reason: str = "Emergency lockdown",
) -> Tuple[int, List[str]]:
    """Lock all text channels for @everyone while backing up prior send_messages overwrites."""
    locked_count = 0
    failed: List[str] = []
    default_role = getattr(guild, "default_role", None)
    if default_role is None:
        return 0, failed

    for channel in getattr(guild, "text_channels", []):
        try:
            overwrite = channel.overwrites_for(default_role)
            if db is not None:
                prev_state = _encode_perm_state(overwrite.send_messages)
                await db.execute(
                    "INSERT OR IGNORE INTO lockdown_channel_backups (guild_id, channel_id, prev_send_messages) VALUES (?, ?, ?)",
                    (guild.id, channel.id, prev_state),
                )
            if overwrite.send_messages is not False:
                overwrite.send_messages = False
                await channel.set_permissions(default_role, overwrite=overwrite, reason=reason)
            locked_count += 1
        except discord.Forbidden:
            failed.append(channel.name)
        except Exception as exc:
            logger.warning("Lockdown failed for #%s: %s", channel.name, exc)
            failed.append(channel.name)
    return locked_count, failed


async def safe_unlockdown_guild(
    guild: discord.Guild,
    db: Any,
    reason: str = "Lockdown lifted",
) -> Tuple[int, List[str]]:
    """Restore text channels to their pre-lockdown @everyone send_messages overwrites."""
    restored_count = 0
    failed: List[str] = []
    default_role = getattr(guild, "default_role", None)
    if default_role is None:
        return 0, failed

    backups: Dict[int, Optional[str]] = {}
    if db is not None:
        try:
            rows = await db.fetchall(
                "SELECT channel_id, prev_send_messages FROM lockdown_channel_backups WHERE guild_id = ?",
                (guild.id,),
            )
            for row in rows or []:
                backups[int(row["channel_id"])] = row["prev_send_messages"]
        except Exception as exc:
            logger.warning("Could not read lockdown backups for guild %s: %s", guild.id, exc)

    has_backups = bool(backups)
    for channel in getattr(guild, "text_channels", []):
        try:
            if has_backups:
                if channel.id not in backups:
                    continue
                target_val = _decode_perm_state(backups[channel.id])
                overwrite = channel.overwrites_for(default_role)
                if overwrite.send_messages != target_val:
                    overwrite.send_messages = target_val
                    await channel.set_permissions(default_role, overwrite=overwrite, reason=reason)
                restored_count += 1
            else:
                # Legacy fallback when no backup exists: only reset channels that are explicitly False
                overwrite = channel.overwrites_for(default_role)
                if overwrite.send_messages is False:
                    overwrite.send_messages = None
                    await channel.set_permissions(default_role, overwrite=overwrite, reason=reason)
                    restored_count += 1
        except discord.Forbidden:
            failed.append(channel.name)
        except Exception as exc:
            logger.warning("Unlockdown failed for #%s: %s", channel.name, exc)
            failed.append(channel.name)

    if db is not None and has_backups:
        try:
            await db.execute("DELETE FROM lockdown_channel_backups WHERE guild_id = ?", (guild.id,))
        except Exception as exc:
            logger.warning("Could not clear lockdown backups for guild %s: %s", guild.id, exc)

    return restored_count, failed


class SecurityService(commands.Cog):
    """Monitors guild events and enforces anti-nuke / anti-raid protection."""

    def __init__(self, bot: "DeathBot") -> None:
        self.bot = bot
        # guild_id → list of (actor_id, action_type, timestamp)
        self._action_log: Dict[int, List[Tuple[int, str, datetime]]] = defaultdict(list)
        self._guild_locks: Dict[int, asyncio.Lock] = {}
        self._expiry_task: Optional[asyncio.Task] = None
        self._last_maintenance_at: Optional[datetime] = None

    async def cog_load(self) -> None:
        if self._expiry_task is None or self._expiry_task.done():
            self._expiry_task = asyncio.create_task(self._lockdown_expiry_loop())

    async def cog_unload(self) -> None:
        if self._expiry_task and not self._expiry_task.done():
            self._expiry_task.cancel()

    async def _lockdown_expiry_loop(self) -> None:
        """Periodically lift expired raid lockdowns, sweep trackers, and run auto-snapshots."""
        while True:
            try:
                await asyncio.sleep(30)
                await self.process_expired_lockdowns()
                self._sweep_stale_trackers()
                now = datetime.now(timezone.utc)
                if self._last_maintenance_at is None or (now - self._last_maintenance_at).total_seconds() >= 21600:
                    self._last_maintenance_at = now
                    await self.auto_snapshot_changed_guilds()
                    await self.prune_old_records()
            except asyncio.CancelledError:
                break
            except Exception as err:
                logger.debug("Lockdown expiry check error: %s", err)

    async def auto_snapshot_changed_guilds(self) -> int:
        """Automatically capture guild structure snapshots only when SHA-256 changed."""
        db = getattr(self.bot, "db", None)
        if db is None:
            return 0
        bot_uid = getattr(getattr(self.bot, "user", None), "id", None) or 0
        saved = 0
        for guild in getattr(self.bot, "guilds", []) or []:
            try:
                snap = capture_guild_structure_snapshot(guild)
                latest = await db.fetchone(
                    "SELECT sha256 FROM guild_structure_snapshots WHERE guild_id = ? ORDER BY id DESC LIMIT 1",
                    (guild.id,),
                )
                if latest and latest.get("sha256") == snap["sha256"]:
                    continue
                await db.execute(
                    "INSERT INTO guild_structure_snapshots (guild_id, created_by, snapshot_json, sha256) VALUES (?, ?, ?, ?)",
                    (guild.id, int(bot_uid), json.dumps(snap), snap["sha256"]),
                )
                saved += 1
            except Exception as err:
                logger.debug("Auto-snapshot error for guild %s: %s", getattr(guild, "id", "?"), err)
        return saved

    async def prune_old_records(self, retention_days: int = 30) -> None:
        """Automatically prune security incidents and automod violations older than retention_days."""
        db = getattr(self.bot, "db", None)
        if db is None:
            return
        modifier = f"-{max(1, int(retention_days))} days"
        for table in ("security_incidents", "automod_violations"):
            try:
                await db.execute(
                    f"DELETE FROM {table} WHERE timestamp < datetime('now', ?)",
                    (modifier,),
                )
            except Exception as err:
                logger.debug("Retention prune failed for %s: %s", table, err)

    def _sweep_stale_trackers(self, max_age_seconds: int = 3600) -> int:
        """Evict idle guild/action-log entries older than max_age_seconds to bound memory."""
        cutoff = datetime.now(timezone.utc) - timedelta(seconds=max_age_seconds)
        removed = 0
        for gid in list(self._action_log.keys()):
            before_len = len(self._action_log[gid])
            kept = [e for e in self._action_log[gid] if e[2] > cutoff]
            removed += before_len - len(kept)
            if kept:
                self._action_log[gid] = kept
            else:
                del self._action_log[gid]
        return removed

    async def process_expired_lockdowns(self) -> int:
        """Restore guilds whose lockdown_auto_unlock_at timestamp has passed."""
        db = getattr(self.bot, "db", None)
        if db is None:
            return 0
        try:
            rows = await db.fetchall(
                "SELECT guild_id, lockdown_auto_unlock_at FROM security_settings WHERE lockdown_auto_unlock_at IS NOT NULL"
            )
        except Exception:
            return 0

        now = datetime.now(timezone.utc)
        unlocked = 0
        for row in rows or []:
            raw_ts = row.get("lockdown_auto_unlock_at")
            if not raw_ts:
                continue
            try:
                unlock_at = datetime.fromisoformat(str(raw_ts))
                if unlock_at.tzinfo is None:
                    unlock_at = unlock_at.replace(tzinfo=timezone.utc)
            except Exception:
                continue
            if now >= unlock_at:
                gid = int(row["guild_id"])
                guild = self.bot.get_guild(gid)
                if guild is not None:
                    await safe_unlockdown_guild(guild, db, reason="KROVEX Automatic Raid Lockdown Expiry")
                    unlocked += 1
                try:
                    await db.execute(
                        "UPDATE security_settings SET lockdown_auto_unlock_at = NULL WHERE guild_id = ?",
                        (gid,),
                    )
                except Exception:
                    pass
        return unlocked

    def _get_guild_lock(self, guild_id: int) -> asyncio.Lock:
        lock = self._guild_locks.get(guild_id)
        if lock is None:
            lock = asyncio.Lock()
            self._guild_locks[guild_id] = lock
        return lock

    # ─── Internal Helpers ───────────────────────────────────────────────────

    def _prune_window(self, guild_id: int, window_seconds: int) -> None:
        cutoff = datetime.now(timezone.utc) - timedelta(seconds=window_seconds)
        self._action_log[guild_id] = [
            e for e in self._action_log[guild_id] if e[2] > cutoff
        ]

    @staticmethod
    def _newly_granted_dangerous_perms(
        before_perms: discord.Permissions,
        after_perms: discord.Permissions,
    ) -> List[str]:
        """Return dangerous permission names newly enabled between before and after."""
        granted: List[str] = []
        for perm_name in DANGEROUS_PERMISSIONS:
            if not getattr(before_perms, perm_name, False) and getattr(after_perms, perm_name, False):
                granted.append(perm_name)
        return granted

    async def _resolve_audit_actor(
        self,
        guild: discord.Guild,
        action: discord.AuditLogAction,
        target_id: Optional[int] = None,
        max_age_seconds: int = 15,
        limit: int = 5,
    ) -> Tuple[Optional[int], Optional[Any]]:
        """Correlate a gateway event with a recent, target-matched audit log entry."""
        now = datetime.now(timezone.utc)
        try:
            async for entry in guild.audit_logs(limit=limit, action=action):
                created_at = getattr(entry, "created_at", None)
                if isinstance(created_at, datetime):
                    if created_at.tzinfo is None:
                        created_at = created_at.replace(tzinfo=timezone.utc)
                    if (now - created_at).total_seconds() > max_age_seconds:
                        break
                if isinstance(target_id, int):
                    entry_target = getattr(entry, "target", None)
                    entry_target_id = getattr(entry_target, "id", None) if entry_target else None
                    if isinstance(entry_target_id, int) and entry_target_id != target_id:
                        continue
                actor = getattr(entry, "user", None)
                if actor and getattr(actor, "id", None) is not None:
                    return actor.id, getattr(entry, "target", None)
        except Exception as err:
            logger.debug("Audit log lookup failed for %s in %s: %s", action, getattr(guild, "id", "?"), err)
        return None, None

    def _track(self, guild_id: int, actor_id: int, action_type: str, window_seconds: int) -> int:
        self._action_log[guild_id].append((actor_id, action_type, datetime.now(timezone.utc)))
        self._prune_window(guild_id, window_seconds)
        return sum(
            1 for e in self._action_log[guild_id]
            if e[0] == actor_id and e[1] == action_type
        )

    def _is_bot_owner(self, user_id: int) -> bool:
        """Helper to determine whether a user ID belongs to a configured bot owner."""
        raw_owners = getattr(getattr(self.bot, "config", None), "owner_ids", []) or []
        try:
            if user_id in raw_owners or str(user_id) in [str(x) for x in raw_owners]:
                return True
        except Exception:
            pass

        bot_owners = getattr(self.bot, "owner_ids", None) or []
        try:
            if user_id in bot_owners or str(user_id) in [str(x) for x in bot_owners]:
                return True
        except Exception:
            pass

        return False

    def _is_whitelisted(
        self,
        actor_id: int,
        guild: discord.Guild,
        whitelist_users: Any = None,
        whitelist_roles: Any = None,
        member: Optional[discord.Member] = None,
    ) -> bool:
        """Evaluate if an actor ID or member bypasses security thresholds via ownership or whitelist.

        Order of precedence:
        1. Server Sovereign (guild owner)
        2. Bot Owner (listed in config.owner_ids)
        3. Direct User Whitelist (whitelist_users)
        4. Role-based Whitelist (whitelist_roles)
        """
        # 1. Server Owner Immunity
        if guild and actor_id == getattr(guild, "owner_id", None):
            return True

        # 2. Bot Owner Immunity
        if self._is_bot_owner(actor_id):
            return True

        # 3. Direct user whitelist
        whitelist_u = set()
        if isinstance(whitelist_users, (list, set, tuple)):
            for u in whitelist_users:
                try:
                    whitelist_u.add(int(u))
                except (ValueError, TypeError):
                    pass
        elif isinstance(whitelist_users, str) and whitelist_users.strip():
            try:
                parsed = json.loads(whitelist_users)
                if isinstance(parsed, list):
                    for u in parsed:
                        try:
                            whitelist_u.add(int(u))
                        except (ValueError, TypeError):
                            pass
            except Exception:
                pass

        if actor_id in whitelist_u:
            return True

        # 4. Role-Based Whitelist
        whitelist_r = set()
        if isinstance(whitelist_roles, (list, set, tuple)):
            for r in whitelist_roles:
                try:
                    whitelist_r.add(int(r))
                except (ValueError, TypeError):
                    pass
        elif isinstance(whitelist_roles, str) and whitelist_roles.strip():
            try:
                parsed = json.loads(whitelist_roles)
                if isinstance(parsed, list):
                    for r in parsed:
                        try:
                            whitelist_r.add(int(r))
                        except (ValueError, TypeError):
                            pass
            except Exception:
                pass

        if whitelist_r:
            if member is None and guild and hasattr(guild, "get_member"):
                try:
                    member = guild.get_member(actor_id)
                except Exception:
                    member = None

            if member and hasattr(member, "roles"):
                for role in getattr(member, "roles", []):
                    role_id = getattr(role, "id", None)
                    if role_id is not None:
                        try:
                            if int(role_id) in whitelist_r:
                                return True
                        except (ValueError, TypeError):
                            pass

        return False

    async def _get_quarantine_role(self, guild: discord.Guild) -> Optional[discord.Role]:
        role = discord.utils.get(guild.roles, name=QUARANTINE_ROLE_NAME)
        if not role:
            try:
                role = await guild.create_role(
                    name=QUARANTINE_ROLE_NAME,
                    permissions=discord.Permissions.none(),
                    color=discord.Color.red(),
                    reason="Death Bot: Quarantine role auto-created",
                )
                # Deny send/view in all channels
                for channel in guild.channels:
                    try:
                        await channel.set_permissions(
                            role,
                            send_messages=False,
                            view_channel=False,
                            reason="Death Bot: Quarantine lock",
                        )
                    except Exception:
                        pass
            except Exception as e:
                logger.error("Could not create quarantine role in %s: %s", guild.id, e)
        return role

    async def _apply_punishment(
        self,
        guild: discord.Guild,
        member: Optional[discord.Member],
        punishment: str,
        reason: str,
    ) -> str:
        if not member:
            return "skipped: member_not_found"

        norm_punishment = (punishment or "not_configured").lower()

        # 1. Server Owner Sovereign Immunity
        if member.id == getattr(guild, "owner_id", None):
            logger.info(
                "Server Sovereign immunity safeguard active: Skipped punishment '%s' for owner %s (%s) in '%s'.",
                norm_punishment,
                getattr(member, "name", member.id),
                member.id,
                getattr(guild, "name", guild.id),
            )
            return "skipped: server_owner_immunity"

        # 2. Bot Owner Immunity
        if self._is_bot_owner(member.id):
            logger.info(
                "Bot Owner immunity safeguard active: Skipped punishment '%s' for owner %s (%s) in '%s'.",
                norm_punishment,
                getattr(member, "name", member.id),
                member.id,
                getattr(guild, "name", guild.id),
            )
            return "skipped: bot_owner_immunity"

        if norm_punishment in ("not_configured", "log_only", "none"):
            logger.info(
                "Security policy for %s in '%s' is '%s': Logged without destructive action.",
                member.id, guild.name, norm_punishment,
            )
            return "not_configured"

        # Check role hierarchy: bot must be strictly above the member to execute actions
        me = getattr(guild, "me", None)
        if me and hasattr(member, "top_role") and hasattr(me, "top_role"):
            pos_me = getattr(getattr(me, "top_role", None), "position", 0)
            pos_member = getattr(getattr(member, "top_role", None), "position", 0)
            if isinstance(pos_me, (int, float)) and isinstance(pos_member, (int, float)):
                if pos_member >= pos_me:
                    logger.warning(
                        "Cannot execute %s on %s in '%s': Member's top role (pos %d) >= bot's top role (pos %d).",
                        norm_punishment, member.id, guild.name, pos_member, pos_me,
                    )
                    return "skipped: role_hierarchy"

        try:
            if norm_punishment == "warn":
                try:
                    await member.send(
                        f"⚠️ **Security Warning ({guild.name}):** Your recent actions triggered server security thresholds ({reason}). Further unauthorized activity may result in moderation action."
                    )
                except Exception as exc:
                    logger.warning("Could not DM security warning to %s in %s: %s", member.id, guild.id, exc)
                    return "failed: warn_dm"
                return "applied: warn"
            elif norm_punishment == "ban":
                if me and hasattr(me, "guild_permissions") and not me.guild_permissions.ban_members:
                    logger.warning("Missing permissions to ban %s in %s", member.id, guild.id)
                    return "failed: missing_ban_members"
                await guild.ban(member, reason=f"KROVEX Security: {reason}", delete_message_days=0)
                return "applied: ban"
            elif norm_punishment == "kick":
                if me and hasattr(me, "guild_permissions") and not me.guild_permissions.kick_members:
                    logger.warning("Missing permissions to kick %s in %s", member.id, guild.id)
                    return "failed: missing_kick_members"
                await guild.kick(member, reason=f"KROVEX Security: {reason}")
                return "applied: kick"
            elif norm_punishment == "timeout":
                if me and hasattr(me, "guild_permissions") and not me.guild_permissions.moderate_members:
                    logger.warning("Missing permissions to timeout %s in %s", member.id, guild.id)
                    return "failed: missing_moderate_members"
                until = datetime.now(timezone.utc) + timedelta(minutes=10)
                await member.timeout(until, reason=f"KROVEX Security: {reason}")
                return "applied: timeout (10m)"
            elif norm_punishment == "quarantine":
                if me and hasattr(me, "guild_permissions") and not me.guild_permissions.manage_roles:
                    logger.warning("Missing permissions to quarantine %s in %s", member.id, guild.id)
                    return "failed: missing_manage_roles"
                role = await self._get_quarantine_role(guild)
                if role:
                    await member.add_roles(role, reason=f"KROVEX Security: {reason}")
                    return "applied: quarantine"
                return "failed: quarantine_role_unavailable"
            return f"failed: unsupported_policy ({norm_punishment})"
        except discord.Forbidden:
            logger.warning("Missing permissions to execute %s on %s in %s", norm_punishment, member.id, guild.id)
            return f"failed: forbidden ({norm_punishment})"
        except Exception as e:
            logger.error(
                "Punishment error (%s) for %s: %s",
                norm_punishment,
                member.id if member else "?",
                e,
            )
            return f"failed: {norm_punishment} ({type(e).__name__})"

    async def _handle_nuke_action(
        self,
        guild: discord.Guild,
        actor_id: Optional[int],
        action_type: str,
        detail: str,
        threshold: int,
    ) -> None:
        if actor_id is None:
            return
        bot_user_id = getattr(getattr(self.bot, "user", None), "id", None)
        if bot_user_id is not None and actor_id == bot_user_id:
            return
        if not hasattr(self.bot, "security_repo"):
            return
        async with self._get_guild_lock(guild.id):
            settings = await self.bot.security_repo.get_or_create_settings(guild.id)
            if not settings.get("enabled") or not settings.get("anti_nuke"):
                return
            window = settings.get("time_window_seconds", 15)
            whitelist_raw = settings.get("whitelist_users", "[]")
            roles_raw = settings.get("whitelist_roles", "[]")
            member = guild.get_member(actor_id)
            if self._is_whitelisted(actor_id, guild, whitelist_raw, roles_raw, member=member):
                return
            count = self._track(guild.id, actor_id, action_type, window)
            if count < threshold:
                return

            raw_level = settings.get("response_level")
            response_level = int(raw_level) if raw_level is not None else 3
            event_punishments = settings.get("event_punishments") or {}
            if isinstance(event_punishments, str):
                try:
                    event_punishments = json.loads(event_punishments)
                except Exception:
                    event_punishments = {}

            # Internal event names map to the policy names exposed in the security panel.
            policy_event = {"bot_add": "anti_bot", "webhook_create": "anti_webhook"}.get(action_type, action_type)

            # Specific event policy -> anti_nuke general policy -> fallback (default: not_configured)
            configured_punishment = (
                event_punishments.get(policy_event)
                or event_punishments.get("anti_nuke")
                or settings.get("punishment")
                or "not_configured"
            )
            if configured_punishment in ("none", None):
                configured_punishment = "not_configured"

            # Enforce Response Level (0-4) safeguards
            if response_level <= 0:
                effective_punishment = "log_only"
            elif response_level == 1:
                # Level 1: Alert staff; only act if an explicit per-event override is configured
                effective_punishment = event_punishments.get(policy_event) or "log_only"
            elif response_level == 2:
                # Level 2: Non-destructive containment only (downgrade ban/kick to timeout)
                if configured_punishment in ("ban", "kick"):
                    effective_punishment = "timeout"
                else:
                    effective_punishment = configured_punishment
            else:
                effective_punishment = configured_punishment

            member = guild.get_member(actor_id)
            punishment_result = await self._apply_punishment(
                guild, member, effective_punishment, f"{action_type} threshold exceeded"
            )

            # Level 4: Emergency Lockdown + Owner Alert
            lockdown_note = ""
            if response_level >= 4:
                db = getattr(self.bot, "db", None)
                locked_cnt, _ = await safe_lockdown_guild(
                    guild, db, reason=f"KROVEX Level-4 Emergency Lockdown ({action_type})"
                )
                lockdown_note = f"\n**Emergency Lockdown:** Engaged ({locked_cnt} channels)"
                owner = getattr(guild, "owner", None)
                if owner is not None:
                    try:
                        await owner.send(
                            f"🚨 **KROVEX Level-4 Emergency Lockdown in {guild.name}**\n"
                            f"Detected `{action_type}` by <@{actor_id}> ({detail}). "
                            f"Locked {locked_cnt} text channels safely."
                        )
                    except Exception:
                        pass

            incident_details = f"{detail} (count={count}, threshold={threshold}, level={response_level}; punishment={punishment_result})"
            await self.bot.security_repo.log_incident(
                guild.id,
                actor_id,
                action_type,
                incident_details,
                effective_punishment,
            )
            self.bot.dispatch(
                "krovex_audit_event", guild, "anti_nuke", "Anti-Nuke Threshold Triggered",
                f"Action: {action_type}\nActor ID: {actor_id}\n{incident_details}",
                actor_id, None, 0xFB4565,
            )
            self.bot.dispatch(
                "krovex_audit_event", guild, "security_incident", "Security Incident Recorded",
                f"Action: {action_type}\nActor ID: {actor_id}\n{incident_details}",
                actor_id, None, 0xFB4565,
            )
            if "webhook" in action_type.casefold():
                self.bot.dispatch(
                    "krovex_audit_event", guild, "webhook_security", "Webhook Security Event",
                    f"Action: {action_type}\nActor ID: {actor_id}\n{incident_details}",
                    actor_id, None, 0xFB4565,
                )

            if response_level >= 1:
                log_ch_id = settings.get("log_channel_id")
                if log_ch_id:
                    ch = guild.get_channel(log_ch_id)
                    if ch:
                        embed = discord.Embed(
                            title=f"{KrovexEmoji.SECURITY} Security Alert (Level {response_level})",
                            description=(
                                f"**Action:** {action_type}\n"
                                f"**Actor:** <@{actor_id}>\n"
                                f"**Detail:** {detail}\n"
                                f"**Count:** {count}/{threshold}\n"
                                f"**Punishment Policy:** {effective_punishment}\n"
                                f"**Punishment Result:** {punishment_result}"
                                f"{lockdown_note}"
                            ),
                            color=0xFF0000,
                            timestamp=datetime.now(timezone.utc),
                        )
                        try:
                            await ch.send(embed=embed)
                        except Exception:
                            pass

    # ─── Event Listeners ────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_member_ban(self, guild: discord.Guild, user: discord.User) -> None:
        if not hasattr(self.bot, "security_repo"):
            return
        settings = await self.bot.security_repo.get_or_create_settings(guild.id)
        threshold = settings.get("mass_ban_threshold", 3)
        actor_id, _ = await self._resolve_audit_actor(
            guild, discord.AuditLogAction.ban, target_id=user.id
        )
        await self._handle_nuke_action(guild, actor_id, "mass_ban", f"Banned {user}", threshold)

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member) -> None:
        guild = member.guild
        if not hasattr(self.bot, "security_repo"):
            return
        settings = await self.bot.security_repo.get_or_create_settings(guild.id)
        threshold = settings.get("mass_kick_threshold", 3)
        actor_id, _ = await self._resolve_audit_actor(
            guild, discord.AuditLogAction.kick, target_id=member.id
        )
        if actor_id is not None:
            await self._handle_nuke_action(guild, actor_id, "mass_kick", f"Kicked {member}", threshold)

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel: discord.abc.GuildChannel) -> None:
        guild = channel.guild
        if not hasattr(self.bot, "security_repo"):
            return
        settings = await self.bot.security_repo.get_or_create_settings(guild.id)
        threshold = settings.get("channel_del_threshold", 3)
        actor_id, _ = await self._resolve_audit_actor(
            guild, discord.AuditLogAction.channel_delete, target_id=channel.id
        )
        await self._handle_nuke_action(guild, actor_id, "channel_delete", f"Deleted #{channel.name}", threshold)

    @commands.Cog.listener()
    async def on_guild_channel_create(self, channel: discord.abc.GuildChannel) -> None:
        guild = channel.guild
        # Enforce quarantine role restrictions on newly created channels
        q_role = discord.utils.get(getattr(guild, "roles", []), name=QUARANTINE_ROLE_NAME)
        if q_role is not None:
            try:
                await channel.set_permissions(
                    q_role,
                    send_messages=False,
                    view_channel=False,
                    reason="KROVEX Security: Enforce quarantine on new channel",
                )
            except Exception:
                pass
        if not hasattr(self.bot, "security_repo"):
            return
        settings = await self.bot.security_repo.get_or_create_settings(guild.id)
        threshold = settings.get("channel_create_threshold", settings.get("channel_del_threshold", 3))
        actor_id, _ = await self._resolve_audit_actor(
            guild, discord.AuditLogAction.channel_create, target_id=channel.id
        )
        await self._handle_nuke_action(guild, actor_id, "channel_create", f"Created #{channel.name}", threshold)

    @commands.Cog.listener()
    async def on_guild_channel_update(
        self, before: discord.abc.GuildChannel, after: discord.abc.GuildChannel
    ) -> None:
        guild = after.guild
        if not hasattr(self.bot, "security_repo"):
            return
        default_role = getattr(guild, "default_role", None)
        if default_role is None:
            return
        before_ov = before.overwrites_for(default_role)
        after_ov = after.overwrites_for(default_role)
        dangerous_ch_perms = ("administrator", "manage_channels", "manage_webhooks", "mention_everyone", "manage_roles")
        newly_exposed = [
            p for p in dangerous_ch_perms
            if getattr(before_ov, p, None) is not True and getattr(after_ov, p, None) is True
        ]
        if not newly_exposed:
            return
        actor_id, _ = await self._resolve_audit_actor(
            guild, discord.AuditLogAction.overwrite_update, target_id=after.id
        )
        await self._handle_nuke_action(
            guild,
            actor_id,
            "channel_perm_escalation",
            f"Granted @everyone {', '.join(newly_exposed)} in #{after.name}",
            1,
        )

    @commands.Cog.listener()
    async def on_guild_role_delete(self, role: discord.Role) -> None:
        guild = role.guild
        if not hasattr(self.bot, "security_repo"):
            return
        settings = await self.bot.security_repo.get_or_create_settings(guild.id)
        threshold = settings.get("role_del_threshold", 3)
        actor_id, _ = await self._resolve_audit_actor(
            guild, discord.AuditLogAction.role_delete, target_id=role.id
        )
        await self._handle_nuke_action(guild, actor_id, "role_delete", f"Deleted @{role.name}", threshold)

    @commands.Cog.listener()
    async def on_guild_role_create(self, role: discord.Role) -> None:
        guild = role.guild
        if not hasattr(self.bot, "security_repo"):
            return
        settings = await self.bot.security_repo.get_or_create_settings(guild.id)
        threshold = settings.get("role_create_threshold", settings.get("role_del_threshold", 3))
        actor_id, _ = await self._resolve_audit_actor(
            guild, discord.AuditLogAction.role_create, target_id=role.id
        )
        await self._handle_nuke_action(guild, actor_id, "role_create", f"Created @{role.name}", threshold)

    @commands.Cog.listener()
    async def on_guild_role_update(self, before: discord.Role, after: discord.Role) -> None:
        guild = after.guild
        if not hasattr(self.bot, "security_repo"):
            return
        granted = self._newly_granted_dangerous_perms(before.permissions, after.permissions)
        if not granted:
            return
        actor_id, _ = await self._resolve_audit_actor(
            guild, discord.AuditLogAction.role_update, target_id=after.id
        )
        await self._handle_nuke_action(
            guild,
            actor_id,
            "role_perm_escalation",
            f"Granted {', '.join(granted)} to @{after.name}",
            1,
        )

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member) -> None:
        guild = after.guild
        if not hasattr(self.bot, "security_repo"):
            return

        # Quarantine Anti-Bypass Guard: re-apply quarantine if removed by non-whitelisted actor
        before_roles = getattr(before, "roles", []) or []
        after_roles = getattr(after, "roles", []) or []
        before_ids = {r.id for r in before_roles}
        after_ids = {r.id for r in after_roles}
        removed_quarantine = [
            r for r in before_roles
            if r.id not in after_ids and getattr(r, "name", "") == QUARANTINE_ROLE_NAME
        ]
        if removed_quarantine:
            settings = await self.bot.security_repo.get_or_create_settings(guild.id)
            if settings.get("enabled"):
                actor_id, _ = await self._resolve_audit_actor(
                    guild, discord.AuditLogAction.member_role_update, target_id=after.id
                )
                bot_uid = getattr(getattr(self.bot, "user", None), "id", None)
                if actor_id is not None and actor_id != bot_uid:
                    whitelist_raw = settings.get("whitelist_users", "[]")
                    roles_raw = settings.get("whitelist_roles", "[]")
                    actor_member = guild.get_member(actor_id)
                    if not self._is_whitelisted(actor_id, guild, whitelist_raw, roles_raw, member=actor_member):
                        try:
                            await after.add_roles(
                                removed_quarantine[0],
                                reason="KROVEX Security: Blocked unauthorized quarantine removal",
                            )
                        except Exception:
                            pass
                        await self.bot.security_repo.log_incident(
                            guild.id,
                            actor_id,
                            "quarantine_bypass_attempt",
                            f"Unauthorized quarantine removal for {after}",
                            "quarantine_reapplied",
                            target_id=after.id,
                            severity="high",
                        )
                        self.bot.dispatch(
                            "krovex_audit_event", guild, "quarantine", "Quarantine Bypass Blocked",
                            f"Actor ID: {actor_id}\nTarget ID: {after.id}\nUnauthorized quarantine removal was reversed.",
                            actor_id, after.id, 0xFB4565,
                        )
                        self.bot.dispatch(
                            "krovex_audit_event", guild, "security_incident", "Quarantine Security Incident",
                            f"Actor ID: {actor_id}\nTarget ID: {after.id}\nQuarantine role removal was blocked.",
                            actor_id, after.id, 0xFB4565,
                        )

        if hasattr(self.bot, "joingate_repo") and self.bot.joingate_repo:
            try:
                joingate_settings = await self.bot.joingate_repo.get(guild.id)
                unverified_role_id = getattr(joingate_settings, "unverified_role_id", None) or (joingate_settings.get("unverified_role_id") if isinstance(joingate_settings, dict) else None)
                if unverified_role_id and int(unverified_role_id) in before_ids and int(unverified_role_id) not in after_ids:
                    self.bot.dispatch("krovex_audit_event", guild, "verification", "Member Verification Completed", f"Member ID: {after.id}\\nUnverified role was removed.", None, after.id, 0x22C55E)
            except Exception as exc:
                logger.debug("Could not determine verification state for %s: %s", after.id, exc)

        added_roles = [r for r in after_roles if r.id not in before_ids]
        dangerous_roles = [
            r for r in added_roles
            if any(getattr(r.permissions, p, False) for p in DANGEROUS_PERMISSIONS if p != "mention_everyone")
        ]
        if not dangerous_roles:
            return
        actor_id, _ = await self._resolve_audit_actor(
            guild, discord.AuditLogAction.member_role_update, target_id=after.id
        )
        role_names = ", ".join(f"@{r.name}" for r in dangerous_roles)
        await self._handle_nuke_action(
            guild,
            actor_id,
            "admin_role_grant",
            f"Granted dangerous role(s) {role_names} to {after}",
            1,
        )

    @commands.Cog.listener()
    async def on_guild_update(self, before: discord.Guild, after: discord.Guild) -> None:
        if not hasattr(self.bot, "security_repo"):
            return
        changed: List[str] = []
        if before.name != after.name:
            changed.append("name")
        if getattr(before, "vanity_url_code", None) != getattr(after, "vanity_url_code", None):
            changed.append("vanity_url")
        if getattr(before, "verification_level", None) != getattr(after, "verification_level", None):
            changed.append("verification_level")
        if not changed:
            return
        actor_id, _ = await self._resolve_audit_actor(
            after, discord.AuditLogAction.guild_update, target_id=after.id
        )
        await self._handle_nuke_action(
            after,
            actor_id,
            "guild_update",
            f"Modified server settings ({', '.join(changed)})",
            1,
        )

    @commands.Cog.listener()
    async def on_webhooks_update(self, channel: discord.abc.GuildChannel) -> None:
        """Trigger anti-nuke threshold and auto-deletion on unauthorized webhook creation."""
        guild = channel.guild
        if not hasattr(self.bot, "security_repo"):
            return
        settings = await self.bot.security_repo.get_or_create_settings(guild.id)
        if not settings.get("enabled") or not settings.get("anti_webhook"):
            return
        actor_id, webhook_target = await self._resolve_audit_actor(
            guild, discord.AuditLogAction.webhook_create, target_id=None
        )
        if actor_id is None:
            return
        await self._handle_nuke_action(guild, actor_id, "webhook_create", f"Created webhook in #{channel.name}", 1)
        # Delete unauthorized webhook if created by non-whitelisted user
        if webhook_target and hasattr(webhook_target, "delete"):
            whitelist_raw = settings.get("whitelist_users", "[]")
            roles_raw = settings.get("whitelist_roles", "[]")
            member = guild.get_member(actor_id)
            if not self._is_whitelisted(actor_id, guild, whitelist_raw, roles_raw, member=member):
                try:
                    await webhook_target.delete(reason="Death Bot: Unauthorized webhook creation deleted")
                except Exception:
                    pass

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        guild = member.guild
        if not hasattr(self.bot, "security_repo"):
            return
        settings = await self.bot.security_repo.get_or_create_settings(guild.id)
        if not settings.get("enabled"):
            return

        whitelist_raw = settings.get("whitelist_users", "[]")
        roles_raw = settings.get("whitelist_roles", "[]")

        event_punishments = settings.get("event_punishments") or {}
        if isinstance(event_punishments, str):
            try:
                event_punishments = json.loads(event_punishments)
            except Exception:
                event_punishments = {}

        # Joingate Quarantine Check
        if hasattr(self.bot, "joingate_repo") and self.bot.joingate_repo and not member.bot:
            try:
                jg = await self.bot.joingate_repo.get(guild.id)
                if jg and jg.enabled and jg.unverified_role_id:
                    u_role = guild.get_role(jg.unverified_role_id)
                    if u_role and u_role not in member.roles:
                        await member.add_roles(u_role, reason="KROVEX Joingate: New member quarantine")
                        self.bot.dispatch("krovex_audit_event", guild, "verification", "Member Awaiting Verification", f"Member ID: {member.id}\\nUnverified role: {u_role.name}", None, member.id, 0xF59E0B)
            except Exception as jg_err:
                logger.debug("Joingate on_member_join role assignment error: %s", jg_err)

        # Anti-bot check
        if settings.get("anti_bot") and member.bot:
            if not self._is_whitelisted(member.id, guild, whitelist_raw, roles_raw, member=member):
                adder_id, _ = await self._resolve_audit_actor(
                    guild, discord.AuditLogAction.bot_add, target_id=member.id
                )
                if adder_id is not None:
                    await self._handle_nuke_action(guild, adder_id, "bot_add", f"Added bot {member}", 1)

        # Anti-raid + Composite Risk Scoring
        age_threshold_hours = int(settings.get("account_age_threshold_hours", 24) or 0)
        join_rate_max = int(settings.get("join_rate_max", 5) or 5)
        join_rate_window = int(settings.get("join_rate_seconds", 10) or 10)
        join_count = 1
        if settings.get("anti_raid"):
            async with self._get_guild_lock(guild.id):
                self._action_log[guild.id].append((member.id, "join", datetime.now(timezone.utc)))
                self._prune_window(guild.id, join_rate_window)
                join_count = sum(1 for e in self._action_log[guild.id] if e[1] == "join")

        if self._is_whitelisted(member.id, guild, whitelist_raw, roles_raw, member=member):
            return

        # Anti-impersonation check against server owner and bot identity
        protected_names: List[str] = []
        owner = getattr(guild, "owner", None)
        if owner is not None:
            protected_names.extend([getattr(owner, "name", ""), getattr(owner, "display_name", "")])
        bot_user = getattr(self.bot, "user", None)
        if bot_user is not None:
            protected_names.append(getattr(bot_user, "name", ""))
        candidate_names = [getattr(member, "name", ""), getattr(member, "display_name", "")]
        matched_target = next(
            (p for p in protected_names if p and any(is_impersonation_lookalike(c, p) for c in candidate_names)),
            None,
        )
        if matched_target:
            await self.bot.security_repo.log_incident(
                guild.id,
                member.id,
                "impersonation_alert",
                f"Member '{member}' mimics protected identity '{matched_target}'",
                "alert_only",
                target_id=member.id,
                severity="high",
            )

        raw_response_level = settings.get("response_level")
        response_level = int(raw_response_level) if raw_response_level is not None else 1
        risk_score, signals = compute_join_risk_score(
            member,
            age_threshold_hours=age_threshold_hours,
            join_count=join_count,
            join_rate_max=join_rate_max,
        )

        # Multi-signal suspicious account check (never punish destructively on age alone)
        if signals and (settings.get("anti_raid") or settings.get("anti_bot")):
            if risk_score >= 60 or ("new_account" in "|".join(signals) and event_punishments.get("account_age")):
                configured_punishment = event_punishments.get("account_age") or "not_configured"
                if risk_score < 60 and configured_punishment in ("ban", "kick"):
                    punishment = "log_only"
                else:
                    punishment = resolve_response_punishment(
                        configured_punishment,
                        bool(event_punishments.get("account_age")),
                        response_level,
                    )
                punishment_result = await self._apply_punishment(
                    guild, member, punishment, f"Join risk {risk_score}/100 ({', '.join(signals)})"
                )
                await self.bot.security_repo.log_incident(
                    guild.id,
                    member.id,
                    "suspicious_join",
                    f"Risk={risk_score}/100 signals=[{', '.join(signals)}]; punishment={punishment_result}",
                    punishment,
                    target_id=member.id,
                    severity="high" if risk_score >= 70 else "medium",
                )
                self.bot.dispatch(
                    "krovex_audit_event", guild, "suspicious_account", "Suspicious Account Detected",
                    f"Member ID: {member.id}\nRisk score: {risk_score}/100\nSignals: {', '.join(signals)}\nPunishment: {punishment_result}",
                    None, member.id, 0xFB4565,
                )

        # Raid burst containment + auto-lockdown with 15-minute expiry
        if settings.get("anti_raid") and join_count >= join_rate_max:
            configured_punishment = event_punishments.get("anti_raid") or "not_configured"
            punishment = resolve_response_punishment(
                configured_punishment,
                bool(event_punishments.get("anti_raid")),
                response_level,
            )
            if response_level >= 4 or settings.get("auto_lockdown_enabled"):
                db = getattr(self.bot, "db", None)
                await safe_lockdown_guild(
                    guild,
                    db,
                    reason=f"KROVEX Anti-Raid Auto-Lockdown ({join_count} joins in {join_rate_window}s)",
                )
                if db is not None:
                    unlock_at = (datetime.now(timezone.utc) + timedelta(minutes=15)).isoformat()
                    try:
                        await db.execute(
                            "UPDATE security_settings SET lockdown_auto_unlock_at = ? WHERE guild_id = ?",
                            (unlock_at, guild.id),
                        )
                    except Exception:
                        pass
            punishment_result = await self._apply_punishment(
                guild, member, punishment, "Anti-raid join rate exceeded"
            )
            await self.bot.security_repo.log_incident(
                guild.id,
                member.id,
                "raid_detected",
                f"Join rate {join_count}/{join_rate_max} in {join_rate_window}s (risk={risk_score}); punishment={punishment_result}",
                punishment,
                target_id=member.id,
                severity="critical",
            )
            self.bot.dispatch(
                "krovex_audit_event", guild, "anti_raid", "Anti-Raid Threshold Triggered",
                f"Join rate: {join_count}/{join_rate_max} in {join_rate_window}s\nRisk: {risk_score}/100\nPunishment: {punishment_result}",
                None, member.id, 0xFB4565,
            )
            self.bot.dispatch(
                "krovex_audit_event", guild, "security_incident", "Raid Security Incident",
                f"Join rate: {join_count}/{join_rate_max} in {join_rate_window}s\nMember ID: {member.id}\nPunishment: {punishment_result}",
                None, member.id, 0xFB4565,
            )

    @commands.Cog.listener()
    async def on_voice_state_update(
        self,
        member: discord.Member,
        before: discord.VoiceState,
        after: discord.VoiceState,
    ) -> None:
        """Detect rapid voice channel hopping / mass voice-join disruption."""
        if getattr(member, "bot", False) or not getattr(member, "guild", None):
            return
        if before.channel == after.channel or after.channel is None:
            return
        guild = member.guild
        if not hasattr(self.bot, "security_repo"):
            return
        settings = await self.bot.security_repo.get_or_create_settings(guild.id)
        if not settings.get("enabled") or not settings.get("anti_raid"):
            return
        whitelist_raw = settings.get("whitelist_users", "[]")
        roles_raw = settings.get("whitelist_roles", "[]")
        if self._is_whitelisted(member.id, guild, whitelist_raw, roles_raw, member=member):
            return
        hop_count = self._track(guild.id, member.id, "voice_hop", 10)
        if hop_count >= 5:
            punishment_result = await self._apply_punishment(
                guild, member, "timeout", "Voice channel hopping disruption"
            )
            await self.bot.security_repo.log_incident(
                guild.id,
                member.id,
                "voice_disruption",
                f"Rapid voice channel hopping ({hop_count} joins in 10s); punishment={punishment_result}",
                "timeout",
                target_id=member.id,
                severity="medium",
            )


async def setup(bot: "DeathBot") -> None:
    await bot.add_cog(SecurityService(bot))
