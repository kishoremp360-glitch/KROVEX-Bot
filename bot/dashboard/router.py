"""REST API endpoints and OAuth2 authentication handlers for the Death Bot web dashboard."""
from __future__ import annotations

from typing import TYPE_CHECKING, Any, Dict, List, Optional
import aiohttp

from bot.utils.logger import get_logger

if TYPE_CHECKING:
    from bot.core.bot import DeathBot

logger = get_logger("death_bot.dashboard.api")


class DashboardAPI:
    """REST API service powering dashboard web clients."""

    def __init__(self, bot: "DeathBot") -> None:
        self.bot = bot

    async def verify_oauth_user(self, access_token: str) -> Optional[Dict[str, Any]]:
        """Validate Discord OAuth2 Bearer token with Discord API."""
        if not access_token:
            return None
        url = "https://discord.com/api/v10/users/@me"
        headers = {"Authorization": f"Bearer {access_token}"}
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url, headers=headers) as resp:
                    if resp.status == 200:
                        return await resp.json()
        except Exception as e:
            logger.error("OAuth2 user validation failed: %s", e)
        return None

    async def verify_guild_permission(self, access_token: str, guild_id: int) -> bool:
        """Verify that the OAuth2 user has Administrator or Manage Guild permissions."""
        url = "https://discord.com/api/v10/users/@me/guilds"
        headers = {"Authorization": f"Bearer {access_token}"}
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url, headers=headers) as resp:
                    if resp.status == 200:
                        guilds = await resp.json()
                        for g in guilds:
                            if int(g["id"]) == guild_id:
                                perms = int(g.get("permissions", 0))
                                # 0x8 = Administrator, 0x20 = Manage Guild
                                return bool(perms & 0x8 or perms & 0x20 or g.get("owner", False))
        except Exception as e:
            logger.error("OAuth2 guild permissions verification failed: %s", e)
        return False

    # =========================================================
    # BACKEND API DATA ENDPOINTS
    # =========================================================

    async def get_ticket_dashboard_data(self, guild_id: int) -> Dict[str, Any]:
        """Fetch ticket configuration, categories, and resolution statistics."""
        if not self.bot.ticket_repo:
            return {"error": "Repository unavailable"}
        settings = await self.bot.ticket_repo.get_settings(guild_id)
        categories = await self.bot.ticket_repo.get_categories(guild_id)
        stats = await self.bot.ticket_repo.get_ticket_stats(guild_id)
        return {"settings": settings, "categories": categories, "stats": stats}

    async def get_leveling_dashboard_data(self, guild_id: int) -> Dict[str, Any]:
        """Fetch leveling settings, rewards, and top rank leaderboard."""
        if not self.bot.level_repo:
            return {"error": "Repository unavailable"}
        settings = await self.bot.level_repo.get_settings(guild_id)
        rewards = await self.bot.level_repo.get_rewards(guild_id)
        stats = await self.bot.level_repo.get_guild_stats(guild_id)
        top = await self.bot.level_repo.get_leaderboard(guild_id, limit=5)
        return {"settings": settings, "rewards": rewards, "stats": stats, "top_members": top}

    async def get_economy_dashboard_data(self, guild_id: int) -> Dict[str, Any]:
        """Fetch economy rules, circulation, and recent financial transactions."""
        if not self.bot.economy_repo:
            return {"error": "Repository unavailable"}
        settings = await self.bot.economy_repo.get_settings(guild_id)
        stats = await self.bot.economy_repo.get_economy_stats(guild_id)
        logs = await self.bot.economy_repo.get_transaction_logs(guild_id, limit=10)
        return {"settings": settings, "stats": stats, "recent_transactions": logs}

    async def get_shop_dashboard_data(self, guild_id: int) -> Dict[str, Any]:
        """Fetch marketplace merchandise, stock, and orders."""
        if not self.bot.shop_repo:
            return {"error": "Repository unavailable"}
        items = await self.bot.shop_repo.get_items(guild_id)
        categories = await self.bot.shop_repo.get_categories(guild_id)
        stats = await self.bot.shop_repo.get_shop_stats(guild_id)
        orders = await self.bot.shop_repo.get_purchases(guild_id, limit=10)
        return {"items": items, "categories": categories, "stats": stats, "recent_orders": orders}

    async def get_minigames_dashboard_data(self, guild_id: int) -> Dict[str, Any]:
        """Fetch betting limits, active challenges, and player leaderboards."""
        if not self.bot.minigame_repo:
            return {"error": "Repository unavailable"}
        settings = await self.bot.minigame_repo.get_settings(guild_id)
        top_players = await self.bot.minigame_repo.get_leaderboard(guild_id, limit=5)
        return {"settings": settings, "leaderboard": top_players}

    async def get_giveaway_dashboard_data(self, guild_id: int) -> Dict[str, Any]:
        """Fetch active giveaways, entry counts, and totals."""
        repo = getattr(self.bot, "giveaway_repo", None)
        if not repo:
            return {"error": "Repository unavailable"}
        active = await repo.get_active_giveaways(guild_id)
        giveaways = []
        for g in active:
            entry_count = await repo.get_entry_count(g.giveaway_id)
            giveaways.append({
                "giveaway_id": g.giveaway_id,
                "prize": g.prize,
                "winners_count": g.winners_count,
                "ends_at": str(g.ends_at),
                "host_id": g.host_id,
                "entries": entry_count,
            })
        return {"active": giveaways, "total": len(giveaways)}

    async def get_welcome_dashboard_data(self, guild_id: int) -> Dict[str, Any]:
        """Fetch welcome/goodbye configuration."""
        repo = getattr(self.bot, "welcome_repo", None)
        if not repo:
            return {"error": "Repository unavailable"}
        settings = await repo.get_or_create(guild_id)
        if hasattr(settings, "to_dict"):
            settings = settings.to_dict()
        return {"settings": settings}

    async def get_reactionroles_dashboard_data(self, guild_id: int) -> Dict[str, Any]:
        """Fetch reaction role panels and their items."""
        repo = getattr(self.bot, "rr_repo", None)
        if not repo:
            return {"error": "Repository unavailable"}
        panels = await repo.get_panels(guild_id)
        items = []
        for panel in panels:
            message_id = panel.get("message_id") if isinstance(panel, dict) else None
            if message_id is None:
                continue
            for item in await repo.get_items(message_id):
                row = dict(item)
                row.setdefault("panel_message_id", message_id)
                items.append(row)
        return {"panels": panels, "items": items}

    async def get_starboard_dashboard_data(self, guild_id: int) -> Dict[str, Any]:
        """Fetch starboard settings and persisted entries."""
        repo = getattr(self.bot, "starboard_repo", None)
        if not repo:
            return {"error": "Repository unavailable"}
        db = getattr(self.bot, "db", None)
        settings = await repo.get_or_create_settings(guild_id)
        if hasattr(settings, "to_dict"):
            settings = settings.to_dict()
        entries = []
        if db is not None:
            try:
                rows = await db.fetchall("SELECT * FROM starboard_entries WHERE guild_id = ?", (guild_id,)) or []
                entries = [dict(r) for r in rows]
            except Exception:
                entries = []
        return {"settings": settings, "entries": entries}

    async def get_social_dashboard_data(self, guild_id: int) -> Dict[str, Any]:
        """Fetch top reputation and social leaderboard data."""
        repo = getattr(self.bot, "social_repo", None)
        if not repo:
            return {"error": "Repository unavailable"}
        top = await repo.get_top_reputation(limit=10)
        return {"top_reputation": top}

    async def get_music_dashboard_data(self, guild_id: int) -> Dict[str, Any]:
        """Fetch music player settings."""
        repo = getattr(self.bot, "music_repo", None)
        if not repo:
            return {"error": "Repository unavailable"}
        settings = await repo.get_or_create(guild_id)
        if hasattr(settings, "to_dict"):
            settings = settings.to_dict()
        return {"settings": settings}

    async def get_ownervc_dashboard_data(self, guild_id: int) -> Dict[str, Any]:
        """Fetch OwnerVC control settings, temp channels, staff roles, and action logs."""
        repo = getattr(self.bot, "vc_repo", None)
        if not repo:
            return {"error": "Repository unavailable"}
        control = await repo.get_control_settings(guild_id)
        temp_channels = await repo.get_temp_channels(guild_id)
        staff_roles = await repo.get_staff_roles(guild_id)
        logs = await repo.get_action_logs(guild_id, limit=15)
        return {
            "control_settings": control,
            "temp_channels": temp_channels,
            "staff_roles": staff_roles,
            "action_logs": logs,
        }

    async def get_logging_dashboard_data(self, guild_id: int) -> Dict[str, Any]:
        """Fetch logging settings, event toggles, and recent logs."""
        repo = getattr(self.bot, "logging_repo", None)
        if not repo:
            return {"error": "Repository unavailable"}
        settings = await repo.get_settings(guild_id)
        toggles = await repo.get_event_toggles(guild_id)
        logs = await repo.get_recent_logs(guild_id, limit=20)
        return {"settings": settings, "event_toggles": toggles, "recent_logs": logs}

    async def get_security_dashboard_data(self, guild_id: int) -> Dict[str, Any]:
        """Fetch guild-isolated security status, incidents, moderation cases, and automod violations."""
        if not getattr(self.bot, "security_repo", None):
            return {"error": "Repository unavailable"}
        settings = await self.bot.security_repo.get_settings(guild_id)
        incidents = await self.bot.security_repo.get_recent_incidents(guild_id, limit=25)
        trusted_users = await self.bot.security_repo.get_trusted_users(guild_id)
        automod_violations: List[Dict[str, Any]] = []
        recent_cases: List[Dict[str, Any]] = []
        db = getattr(self.bot, "db", None)
        if db is not None:
            try:
                automod_violations = await db.fetchall(
                    "SELECT * FROM automod_violations WHERE guild_id = ? ORDER BY timestamp DESC LIMIT 25",
                    (guild_id,),
                ) or []
                recent_cases = await db.fetchall(
                    "SELECT * FROM moderation_logs WHERE guild_id = ? ORDER BY case_id DESC LIMIT 25",
                    (guild_id,),
                ) or []
            except Exception:
                pass
        guild = self.bot.get_guild(guild_id) if hasattr(self.bot, "get_guild") else None
        diagnostics: Dict[str, Any] = {"bot_present": guild is not None, "missing_perms": [], "bot_top_role_pos": 0}
        if guild is not None and getattr(guild, "me", None) is not None:
            perms = getattr(guild.me, "guild_permissions", None)
            if perms is not None:
                needed = ("view_audit_log", "manage_roles", "manage_channels", "manage_messages", "moderate_members", "kick_members", "ban_members", "manage_webhooks")
                diagnostics["missing_perms"] = [p for p in needed if not getattr(perms, p, False)]
            diagnostics["bot_top_role_pos"] = int(getattr(getattr(guild.me, "top_role", None), "position", 0))
        return {
            "guild_id": int(guild_id),
            "theme": {
                "primary": "#8B5CF6",
                "secondary": "#22D3EE",
                "success": "#22C55E",
                "error": "#EF4444",
            },
            "diagnostics": diagnostics,
            "settings": settings,
            "trusted_users": trusted_users,
            "incidents": incidents,
            "automod_violations": automod_violations,
            "moderation_cases": recent_cases,
        }

