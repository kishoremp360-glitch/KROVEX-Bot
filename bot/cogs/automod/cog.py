"""Advanced AutoMod cog — 22 admin commands for filter management, rule CRUD, and violation logs."""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone, timedelta
from typing import TYPE_CHECKING, List, Optional, Literal

import discord
from discord import app_commands
from discord.ext import commands

from bot.core.context import UnifiedContext
from bot.utils.embeds import EmbedBuilder, COLOR_PRIMARY, COLOR_SUCCESS, COLOR_ERROR, COLOR_WARNING, COLOR_DARK
from bot.utils.logger import get_logger

if TYPE_CHECKING:
    from bot.core.bot import DeathBot

# ── helpers ──────────────────────────────────────────────────────────────────

BRAND = 0x2B2D31
logger = get_logger("death_bot.automod.cog")

FILTER_COLUMNS = {
    "bad_words": "bad_words_enabled",
    "invites":   "invites_blocked",
    "links":     "links_blocked",
    "caps":      "caps_enabled",
    "emoji":     "emojis_enabled",
    "mentions":  "mention_limit",   # toggled differently — see _execute_toggle
    "flood":     "flood_enabled",
    "zalgo":     "zalgo_blocked",
}

TOGGLE_MAP = {
    "filterbadwords":  "bad_words_enabled",
    "filterinvites":   "invites_blocked",
    "filterlinks":     "links_blocked",
    "filtercaps":      "caps_enabled",
    "filteremoji":     "emojis_enabled",
    "filtermentions":  "mentions_enabled",
    "filterflood":     "flood_enabled",
    "filterzalgo":     "zalgo_blocked",
}

FILTER_LABELS = {
    "bad_words_enabled": "Bad Words",
    "invites_blocked":   "Discord Invites",
    "links_blocked":     "External Links",
    "caps_enabled":      "Caps Lock",
    "emojis_enabled":    "Emoji Spam",
    "mentions_enabled":  "Mass Mentions",
    "flood_enabled":     "Message Flood",
    "zalgo_blocked":     "Zalgo Glitch Text",
}


def _bool_icon(val: object) -> str:
    return "🟢" if val else "🔴"


async def _ensure_settings(bot: "DeathBot", guild_id: int) -> dict:
    row = await bot.db.fetchone(
        "SELECT * FROM automod_settings WHERE guild_id=?", (guild_id,)
    )
    if not row:
        await bot.db.execute(
            "INSERT OR IGNORE INTO automod_settings (guild_id) VALUES (?)", (guild_id,)
        )
        row = await bot.db.fetchone(
            "SELECT * FROM automod_settings WHERE guild_id=?", (guild_id,)
        )
    return row or {}

def _invalidate_automod_cache(bot: "DeathBot", guild_id: int) -> None:
    am_svc = bot.get_cog("AutoModService")
    if am_svc and hasattr(am_svc, "invalidate_guild_cache"):
        am_svc.invalidate_guild_cache(guild_id)


# ── cog ───────────────────────────────────────────────────────────────────────


class AutoMod(commands.GroupCog, group_name="automod", group_description="Advanced automated moderation and filters"):
    """Advanced automated moderation: filters, custom rules, violation logs."""

    settings_group = app_commands.Group(
        name="settings",
        description="Configure live AutoMod detection and enforcement.",
    )

    def __init__(self, bot: "DeathBot") -> None:
        super().__init__()
        self.bot = bot

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        guild = interaction.guild
        member = interaction.user
        if guild is None:
            await interaction.response.send_message("AutoMod commands can only be used in a server.", ephemeral=True)
            return False
        is_admin = (
            getattr(getattr(member, "guild_permissions", None), "administrator", False)
            or getattr(member, "id", None) == getattr(guild, "owner_id", None)
        )
        if not is_admin:
            await interaction.response.send_message("Administrator permission is required.", ephemeral=True)
        return bool(is_admin)

    async def _require_runtime(self, ctx: UnifiedContext):
        if not ctx.guild:
            await ctx.send_error("Server Only", "This command can only be used in a server.")
            return None
        service = self.bot.get_cog("AutoModService") if hasattr(self.bot, "get_cog") else None
        if service is None or not hasattr(service, "_inspect_message"):
            await ctx.send_error(
                "AutoMod Unavailable",
                "Settings were not changed because the live detection service is not loaded.",
            )
            return None
        return service

    async def _persist_settings(self, ctx: UnifiedContext, updates: dict, title: str, message: str) -> bool:
        service = await self._require_runtime(ctx)
        if service is None or ctx.guild is None:
            return False
        try:
            await _ensure_settings(self.bot, ctx.guild.id)
            set_clause = ", ".join(f"{column}=?" for column in updates)
            await self.bot.db.execute(
                f"UPDATE automod_settings SET {set_clause} WHERE guild_id=?",
                tuple(list(updates.values()) + [ctx.guild.id]),
            )
            _invalidate_automod_cache(self.bot, ctx.guild.id)
            saved = await self.bot.db.fetchone(
                "SELECT * FROM automod_settings WHERE guild_id=?", (ctx.guild.id,)
            )
            if not saved or any(saved.get(column) != value for column, value in updates.items()):
                await ctx.send_error("AutoMod Save Failed", "The database did not confirm the requested settings.")
                return False
        except Exception as exc:
            logger.exception("AutoMod settings write failed for guild %s.", ctx.guild.id)
            await ctx.send_error(
                "AutoMod Save Failed",
                f"Database write failed ({type(exc).__name__}); settings were not confirmed.",
            )
            return False
        await ctx.send_success(title, message)
        return True

    # ══════════════════════════════════════════════════════════════════════════
    # 1. automod — full status overview
    # ══════════════════════════════════════════════════════════════════════════

    async def _execute_automod(self, ctx: UnifiedContext) -> None:
        if not ctx.guild:
            await ctx.send_error("Server Only", "This command can only be used in a server.")
            return
        await ctx.defer(ephemeral=False)
        s = await _ensure_settings(self.bot, ctx.guild.id)

        try:
            exempt_roles    = json.loads(s.get("exempt_roles", "[]") or "[]")
            exempt_channels = json.loads(s.get("exempt_channels", "[]") or "[]")
        except Exception:
            exempt_roles, exempt_channels = [], []

        global_state = _bool_icon(s.get("enabled"))
        embed = EmbedBuilder.base(
            title="🛡️ AutoMod Status — Enabled" if s.get("enabled") else "🛡️ AutoMod Status",
            description=f"**Global AutoMod:** {global_state} {'Enabled' if s.get('enabled') else 'Disabled'}",
            color=COLOR_DARK,
            footer_text="KROVEX • AutoMod System",
        )

        # Filter states
        filters = "\n".join(
            f"{'✅' if s.get(key) else '❌'}  · {label}"
            for key, label in (
                ("phishing_protection", "Anti-phishing"),
                ("bad_words_enabled", "Bad words"),
                ("caps_enabled", "Anti-caps"),
                ("links_blocked", "Anti-link"),
                ("invites_blocked", "Anti-invites"),
                ("mentions_enabled", "Anti-mass mention"),
                ("emojis_enabled", "Anti-emoji spam"),
                ("flood_enabled", "Anti-flood"),
                ("zalgo_blocked", "Zalgo glitch text"),
            )
        )
        embed.add_field(name="Filters", value=filters, inline=False)

        # Exempt roles
        if exempt_roles:
            roles_str = " ".join(f"<@&{r}>" for r in exempt_roles[:10])
            embed.add_field(name="Exempt Roles", value=roles_str, inline=True)
        else:
            embed.add_field(name="Exempt Roles", value="None", inline=True)

        # Exempt channels
        if exempt_channels:
            chans_str = " ".join(f"<#{c}>" for c in exempt_channels[:10])
            embed.add_field(name="Exempt Channels", value=chans_str, inline=True)
        else:
            embed.add_field(name="Exempt Channels", value="None", inline=True)

        await ctx.reply(embed=embed)

    @commands.command(name="automod", help="Show full automod status.")
    @commands.has_permissions(administrator=True)
    async def automod_prefix(self, ctx: commands.Context) -> None:
        await self._execute_automod(UnifiedContext.from_prefix(ctx))

    @app_commands.command(name="automod", description="Show full automod status embed.")
    @app_commands.default_permissions(administrator=True)
    async def automod_slash(self, interaction: discord.Interaction) -> None:
        await self._execute_automod(UnifiedContext.from_interaction(interaction))

    async def _execute_global_toggle(self, ctx: UnifiedContext, state: str) -> None:
        """Enable or disable the live AutoMod enforcement pipeline for this guild."""
        if not ctx.guild:
            await ctx.send_error("Server Only", "This command can only be used in a server.")
            return
        state = state.lower()
        if state not in ("enable", "disable"):
            await ctx.send_error("Invalid Argument", "Use `enable` or `disable`.")
            return
        enabled = 1 if state == "enable" else 0
        await self._persist_settings(
            ctx,
            {"enabled": enabled},
            f"AutoMod {'Enabled' if enabled else 'Disabled'}",
            f"AutoMod is now **{'enabled' if enabled else 'disabled'}** in this server.",
        )

    @commands.command(name="automodenable", help="Enable AutoMod for this server.")
    @commands.has_permissions(administrator=True)
    async def automodenable_prefix(self, ctx: commands.Context) -> None:
        await self._execute_global_toggle(UnifiedContext.from_prefix(ctx), "enable")

    @commands.command(name="automoddisable", help="Disable AutoMod for this server.")
    @commands.has_permissions(administrator=True)
    async def automoddisable_prefix(self, ctx: commands.Context) -> None:
        await self._execute_global_toggle(UnifiedContext.from_prefix(ctx), "disable")

    # ══════════════════════════════════════════════════════════════════════════
    # 2. automodrules — list custom rules
    # ══════════════════════════════════════════════════════════════════════════

    async def _execute_automodrules(self, ctx: UnifiedContext, page: int = 1) -> None:
        if not ctx.guild:
            await ctx.send_error("Server Only", "This command can only be used in a server.")
            return
        await ctx.defer(ephemeral=False)
        rules = await self.bot.db.fetchall(
            "SELECT * FROM automod_rules WHERE guild_id=? ORDER BY rule_id", (ctx.guild.id,)
        )
        if not rules:
            await ctx.send_info("No Rules", "No custom automod rules configured yet.")
            return

        per_page = 10
        pages = max(1, (len(rules) + per_page - 1) // per_page)
        page = max(1, min(page, pages))
        slice_ = rules[(page - 1) * per_page: page * per_page]

        embed = EmbedBuilder.base(
            title="📋 AutoMod Custom Rules",
            description=f"Page {page}/{pages} — {len(rules)} rule(s) total",
            color=BRAND,
            footer_text="KROVEX • AutoMod Rules",
        )
        for r in slice_:
            state = _bool_icon(r.get("enabled", 1))
            action = r.get("action", "delete")
            embed.add_field(
                name=f"`#{r['rule_id']}` {state} {r['name']}",
                value=f"**Type:** `{r['rule_type']}` | **Action:** `{action}`\n**Pattern:** `{r['pattern'][:80]}`",
                inline=False,
            )
        await ctx.reply(embed=embed)

    @commands.command(name="automodrules", help="List all custom automod rules.")
    @commands.has_permissions(administrator=True)
    async def automodrules_prefix(self, ctx: commands.Context, page: int = 1) -> None:
        await self._execute_automodrules(UnifiedContext.from_prefix(ctx), page)

    @app_commands.command(name="automodrules", description="List all custom automod rules.")
    @app_commands.describe(page="Page number (default 1)")
    @app_commands.default_permissions(administrator=True)
    async def automodrules_slash(self, interaction: discord.Interaction, page: int = 1) -> None:
        await self._execute_automodrules(UnifiedContext.from_interaction(interaction), page)

    # ══════════════════════════════════════════════════════════════════════════
    # 3. automodstats — violation statistics
    # ══════════════════════════════════════════════════════════════════════════

    async def _execute_automodstats(self, ctx: UnifiedContext) -> None:
        if not ctx.guild:
            await ctx.send_error("Server Only", "This command can only be used in a server.")
            return
        await ctx.defer(ephemeral=False)
        gid = ctx.guild.id
        now = datetime.now(timezone.utc)

        total_all = (await self.bot.db.fetchone(
            "SELECT COUNT(*) as cnt FROM automod_violations WHERE guild_id=?", (gid,)
        ) or {}).get("cnt", 0)

        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
        total_today = (await self.bot.db.fetchone(
            "SELECT COUNT(*) as cnt FROM automod_violations WHERE guild_id=? AND timestamp>=?",
            (gid, today_start)
        ) or {}).get("cnt", 0)

        week_start = (now - timedelta(days=7)).isoformat()
        total_week = (await self.bot.db.fetchone(
            "SELECT COUNT(*) as cnt FROM automod_violations WHERE guild_id=? AND timestamp>=?",
            (gid, week_start)
        ) or {}).get("cnt", 0)

        top_types = await self.bot.db.fetchall(
            "SELECT rule_type, COUNT(*) as cnt FROM automod_violations WHERE guild_id=? "
            "GROUP BY rule_type ORDER BY cnt DESC LIMIT 5", (gid,)
        )
        top_users = await self.bot.db.fetchall(
            "SELECT user_id, COUNT(*) as cnt FROM automod_violations WHERE guild_id=? "
            "GROUP BY user_id ORDER BY cnt DESC LIMIT 5", (gid,)
        )

        embed = EmbedBuilder.base(
            title="📊 AutoMod Violation Statistics",
            color=BRAND,
            footer_text="KROVEX • AutoMod Stats",
        )
        embed.add_field(
            name="Violations",
            value=f"Today: **{total_today}** | Week: **{total_week}** | All-time: **{total_all}**",
            inline=False,
        )
        if top_types:
            types_str = "\n".join(f"`{r['rule_type']}` — **{r['cnt']}**" for r in top_types)
            embed.add_field(name="Top Rule Types", value=types_str, inline=True)
        if top_users:
            users_str = "\n".join(f"<@{r['user_id']}> — **{r['cnt']}**" for r in top_users)
            embed.add_field(name="Top Offenders", value=users_str, inline=True)

        await ctx.reply(embed=embed)

    @commands.command(name="automodstats", help="Show automod violation statistics.")
    @commands.has_permissions(administrator=True)
    async def automodstats_prefix(self, ctx: commands.Context) -> None:
        await self._execute_automodstats(UnifiedContext.from_prefix(ctx))

    @settings_group.command(name="stats", description="Show AutoMod violation statistics.")
    @app_commands.default_permissions(administrator=True)
    async def automodstats_slash(self, interaction: discord.Interaction) -> None:
        await self._execute_automodstats(UnifiedContext.from_interaction(interaction))

    # ══════════════════════════════════════════════════════════════════════════
    # Generic filter toggle helper
    # ══════════════════════════════════════════════════════════════════════════

    async def _execute_toggle(self, ctx: UnifiedContext, command_name: str, state: str) -> None:
        if not ctx.guild:
            await ctx.send_error("Server Only", "This command can only be used in a server.")
            return
        state = state.lower()
        if state not in ("enable", "disable"):
            await ctx.send_error("Invalid Argument", "Use `enable` or `disable`.")
            return
        col = TOGGLE_MAP.get(command_name)
        if not col:
            await ctx.send_error("Internal Error", "Unknown toggle column.")
            return
        enabled = 1 if state == "enable" else 0
        label = FILTER_LABELS.get(col, col)
        icon = "🟢" if enabled else "🔴"
        await self._persist_settings(
            ctx,
            {col: enabled},
            f"{icon} Filter {'Enabled' if enabled else 'Disabled'}",
            f"**{label}** filter is now **{'enabled' if enabled else 'disabled'}**.",
        )

    # ══════════════════════════════════════════════════════════════════════════
    # 4. filterbadwords
    # ══════════════════════════════════════════════════════════════════════════

    @commands.command(name="filterbadwords", help="Toggle bad word filter.")
    @commands.has_permissions(administrator=True)
    async def filterbadwords_prefix(self, ctx: commands.Context, state: str) -> None:
        await self._execute_toggle(UnifiedContext.from_prefix(ctx), "filterbadwords", state)

    @app_commands.command(name="filterbadwords", description="Toggle bad word filter.")
    @app_commands.describe(state="enable or disable")
    @app_commands.default_permissions(administrator=True)
    async def filterbadwords_slash(self, interaction: discord.Interaction, state: str) -> None:
        await self._execute_toggle(UnifiedContext.from_interaction(interaction), "filterbadwords", state)

    # ══════════════════════════════════════════════════════════════════════════
    # 5. filterinvites
    # ══════════════════════════════════════════════════════════════════════════

    @commands.command(name="filterinvites", help="Toggle Discord invite link blocking.")
    @commands.has_permissions(administrator=True)
    async def filterinvites_prefix(self, ctx: commands.Context, state: str) -> None:
        await self._execute_toggle(UnifiedContext.from_prefix(ctx), "filterinvites", state)

    @app_commands.command(name="filterinvites", description="Toggle Discord invite link blocking.")
    @app_commands.describe(state="enable or disable")
    @app_commands.default_permissions(administrator=True)
    async def filterinvites_slash(self, interaction: discord.Interaction, state: str) -> None:
        await self._execute_toggle(UnifiedContext.from_interaction(interaction), "filterinvites", state)

    # ══════════════════════════════════════════════════════════════════════════
    # 6. filterlinks
    # ══════════════════════════════════════════════════════════════════════════

    @commands.command(name="filterlinks", help="Toggle external link blocking.")
    @commands.has_permissions(administrator=True)
    async def filterlinks_prefix(self, ctx: commands.Context, state: str) -> None:
        await self._execute_toggle(UnifiedContext.from_prefix(ctx), "filterlinks", state)

    @app_commands.command(name="filterlinks", description="Toggle external link blocking.")
    @app_commands.describe(state="enable or disable")
    @app_commands.default_permissions(administrator=True)
    async def filterlinks_slash(self, interaction: discord.Interaction, state: str) -> None:
        await self._execute_toggle(UnifiedContext.from_interaction(interaction), "filterlinks", state)

    # ══════════════════════════════════════════════════════════════════════════
    # 7. filtercaps
    # ══════════════════════════════════════════════════════════════════════════

    @commands.command(name="filtercaps", help="Toggle caps lock filter.")
    @commands.has_permissions(administrator=True)
    async def filtercaps_prefix(self, ctx: commands.Context, state: str) -> None:
        await self._execute_toggle(UnifiedContext.from_prefix(ctx), "filtercaps", state)

    @app_commands.command(name="filtercaps", description="Toggle caps lock filter.")
    @app_commands.describe(state="enable or disable")
    @app_commands.default_permissions(administrator=True)
    async def filtercaps_slash(self, interaction: discord.Interaction, state: str) -> None:
        await self._execute_toggle(UnifiedContext.from_interaction(interaction), "filtercaps", state)

    # ══════════════════════════════════════════════════════════════════════════
    # 8. filteremoji
    # ══════════════════════════════════════════════════════════════════════════

    @commands.command(name="filteremoji", help="Toggle emoji spam filter.")
    @commands.has_permissions(administrator=True)
    async def filteremoji_prefix(self, ctx: commands.Context, state: str) -> None:
        await self._execute_toggle(UnifiedContext.from_prefix(ctx), "filteremoji", state)

    @app_commands.command(name="filteremoji", description="Toggle emoji spam filter.")
    @app_commands.describe(state="enable or disable")
    @app_commands.default_permissions(administrator=True)
    async def filteremoji_slash(self, interaction: discord.Interaction, state: str) -> None:
        await self._execute_toggle(UnifiedContext.from_interaction(interaction), "filteremoji", state)

    # ══════════════════════════════════════════════════════════════════════════
    # 9. filtermentions
    # ══════════════════════════════════════════════════════════════════════════

    @commands.command(name="filtermentions", help="Toggle mass mention filter.")
    @commands.has_permissions(administrator=True)
    async def filtermentions_prefix(self, ctx: commands.Context, state: str) -> None:
        await self._execute_toggle(UnifiedContext.from_prefix(ctx), "filtermentions", state)

    @app_commands.command(name="filtermentions", description="Toggle mass mention filter.")
    @app_commands.describe(state="enable or disable")
    @app_commands.default_permissions(administrator=True)
    async def filtermentions_slash(self, interaction: discord.Interaction, state: str) -> None:
        await self._execute_toggle(UnifiedContext.from_interaction(interaction), "filtermentions", state)

    # ══════════════════════════════════════════════════════════════════════════
    # 10. filterflood
    # ══════════════════════════════════════════════════════════════════════════

    @commands.command(name="filterflood", help="Toggle message flood filter.")
    @commands.has_permissions(administrator=True)
    async def filterflood_prefix(self, ctx: commands.Context, state: str) -> None:
        await self._execute_toggle(UnifiedContext.from_prefix(ctx), "filterflood", state)

    @app_commands.command(name="filterflood", description="Toggle message flood filter.")
    @app_commands.describe(state="enable or disable")
    @app_commands.default_permissions(administrator=True)
    async def filterflood_slash(self, interaction: discord.Interaction, state: str) -> None:
        await self._execute_toggle(UnifiedContext.from_interaction(interaction), "filterflood", state)

    # ══════════════════════════════════════════════════════════════════════════
    # 10b. filterzalgo & invitewhitelist
    # ══════════════════════════════════════════════════════════════════════════

    @commands.command(name="filterzalgo", help="Toggle zalgo glitch text blocking.")
    @commands.has_permissions(administrator=True)
    async def filterzalgo_prefix(self, ctx: commands.Context, state: str) -> None:
        await self._execute_toggle(UnifiedContext.from_prefix(ctx), "filterzalgo", state)

    @app_commands.command(name="filterzalgo", description="Toggle zalgo glitch text blocking.")
    @app_commands.describe(state="enable or disable")
    @app_commands.default_permissions(administrator=True)
    async def filterzalgo_slash(self, interaction: discord.Interaction, state: str) -> None:
        await self._execute_toggle(UnifiedContext.from_interaction(interaction), "filterzalgo", state)

    async def _execute_invitewhitelist(self, ctx: UnifiedContext, action: str, invite_code: Optional[str] = None) -> None:
        if not ctx.guild:
            await ctx.send_error("Server Only", "This command can only be used in a server.")
            return

        act = action.lower().strip()
        s = await _ensure_settings(self.bot, ctx.guild.id)
        raw_list = s.get("invite_whitelist", "[]") or "[]"
        try:
            whitelist = [x.lower() for x in json.loads(raw_list)]
        except Exception:
            whitelist = []

        if act == "list":
            if not whitelist:
                embed = EmbedBuilder.base(
                    title="🛡️ Discord Invite Whitelist",
                    description="No partner or external invite codes are whitelisted. All non-server invites are blocked.",
                    color=BRAND,
                )
            else:
                formatted = "\n".join(f"• `discord.gg/{code}`" for code in whitelist)
                embed = EmbedBuilder.base(
                    title="🛡️ Whitelisted Discord Invites",
                    description=f"The following invites are allowed:\n\n{formatted}",
                    color=BRAND,
                )
            await ctx.reply(embed=embed)
            return

        if not invite_code:
            await ctx.send_error("Missing Invite Code", "Please provide a valid invite code to add or remove.")
            return

        clean_code = invite_code.lower().split("/")[-1].strip()

        if act in ("add", "+"):
            if clean_code in whitelist:
                await ctx.send_error("Already Whitelisted", f"`discord.gg/{clean_code}` is already in the whitelist.")
                return
            whitelist.append(clean_code)
            await self.bot.db.execute(
                "UPDATE automod_settings SET invite_whitelist = ? WHERE guild_id = ?",
                (json.dumps(whitelist), ctx.guild.id),
            )
            _invalidate_automod_cache(self.bot, ctx.guild.id)
            await ctx.send_success("Invite Whitelisted", f"Added `discord.gg/{clean_code}` to permitted invites.")
        elif act in ("remove", "delete", "-"):
            if clean_code not in whitelist:
                await ctx.send_error("Not Found", f"`discord.gg/{clean_code}` is not in the whitelist.")
                return
            whitelist.remove(clean_code)
            await self.bot.db.execute(
                "UPDATE automod_settings SET invite_whitelist = ? WHERE guild_id = ?",
                (json.dumps(whitelist), ctx.guild.id),
            )
            _invalidate_automod_cache(self.bot, ctx.guild.id)
            await ctx.send_success("Invite Removed", f"Removed `discord.gg/{clean_code}` from permitted invites.")
        else:
            await ctx.send_error("Invalid Action", "Action must be `add`, `remove`, or `list`.")

    @commands.command(name="invitewhitelist", help="Manage allowed Discord invite codes (add, remove, list).")
    @commands.has_permissions(administrator=True)
    async def invitewhitelist_prefix(self, ctx: commands.Context, action: str, invite_code: Optional[str] = None) -> None:
        await self._execute_invitewhitelist(UnifiedContext.from_prefix(ctx), action, invite_code)

    @app_commands.command(name="invitewhitelist", description="Manage allowed Discord invite codes (add, remove, list)")
    @app_commands.describe(action="add, remove, or list", invite_code="Invite code or URL (e.g. discord.gg/krovex)")
    @app_commands.choices(action=[
        app_commands.Choice(name="List Whitelisted Invites", value="list"),
        app_commands.Choice(name="Add Invite Code", value="add"),
        app_commands.Choice(name="Remove Invite Code", value="remove"),
    ])
    @app_commands.default_permissions(administrator=True)
    async def invitewhitelist_slash(self, interaction: discord.Interaction, action: str, invite_code: Optional[str] = None) -> None:
        await self._execute_invitewhitelist(UnifiedContext.from_interaction(interaction), action, invite_code)

    # ══════════════════════════════════════════════════════════════════════════
    # 11. badwordsadd
    # ══════════════════════════════════════════════════════════════════════════

    async def _execute_badwordsadd(self, ctx: UnifiedContext, word: str) -> None:
        if not ctx.guild:
            await ctx.send_error("Server Only", "This command can only be used in a server.")
            return
        word = word.lower().strip()
        if not word:
            await ctx.send_error("Invalid Word", "Word cannot be empty.")
            return
        s = await _ensure_settings(self.bot, ctx.guild.id)
        try:
            bad_words: list = json.loads(s.get("bad_words_list", "[]") or "[]")
        except Exception:
            bad_words = []
        if word in bad_words:
            await ctx.send_error("Already Exists", f"`{word}` is already in the bad words list.")
            return
        bad_words.append(word)
        await self.bot.db.execute(
            "UPDATE automod_settings SET bad_words_list=? WHERE guild_id=?",
            (json.dumps(bad_words), ctx.guild.id)
        )
        _invalidate_automod_cache(self.bot, ctx.guild.id)
        await ctx.send_success("Word Added", f"Added `{word}` to the bad words list. ({len(bad_words)} total)")

    @commands.command(name="badwordsadd", help="Add a word to the bad words filter.")
    @commands.has_permissions(administrator=True)
    async def badwordsadd_prefix(self, ctx: commands.Context, *, word: str) -> None:
        await self._execute_badwordsadd(UnifiedContext.from_prefix(ctx), word)

    @app_commands.command(name="badwordsadd", description="Add a word/phrase to the bad words filter.")
    @app_commands.describe(word="Word or phrase to block")
    @app_commands.default_permissions(administrator=True)
    async def badwordsadd_slash(self, interaction: discord.Interaction, word: str) -> None:
        await self._execute_badwordsadd(UnifiedContext.from_interaction(interaction), word)

    # ══════════════════════════════════════════════════════════════════════════
    # 12. badwordsremove
    # ══════════════════════════════════════════════════════════════════════════

    async def _execute_badwordsremove(self, ctx: UnifiedContext, word: str) -> None:
        if not ctx.guild:
            await ctx.send_error("Server Only", "This command can only be used in a server.")
            return
        word = word.lower().strip()
        s = await _ensure_settings(self.bot, ctx.guild.id)
        try:
            bad_words: list = json.loads(s.get("bad_words_list", "[]") or "[]")
        except Exception:
            bad_words = []
        if word not in bad_words:
            await ctx.send_error("Not Found", f"`{word}` is not in the bad words list.")
            return
        bad_words.remove(word)
        await self.bot.db.execute(
            "UPDATE automod_settings SET bad_words_list=? WHERE guild_id=?",
            (json.dumps(bad_words), ctx.guild.id)
        )
        _invalidate_automod_cache(self.bot, ctx.guild.id)
        await ctx.send_success("Word Removed", f"Removed `{word}` from the bad words list. ({len(bad_words)} remaining)")

    @commands.command(name="badwordsremove", help="Remove a word from the bad words filter.")
    @commands.has_permissions(administrator=True)
    async def badwordsremove_prefix(self, ctx: commands.Context, *, word: str) -> None:
        await self._execute_badwordsremove(UnifiedContext.from_prefix(ctx), word)

    @app_commands.command(name="badwordsremove", description="Remove a word/phrase from the bad words filter.")
    @app_commands.describe(word="Word or phrase to remove")
    @app_commands.default_permissions(administrator=True)
    async def badwordsremove_slash(self, interaction: discord.Interaction, word: str) -> None:
        await self._execute_badwordsremove(UnifiedContext.from_interaction(interaction), word)

    # ══════════════════════════════════════════════════════════════════════════
    # 13. badwordslist
    # ══════════════════════════════════════════════════════════════════════════

    async def _execute_badwordslist(self, ctx: UnifiedContext) -> None:
        if not ctx.guild:
            await ctx.send_error("Server Only", "This command can only be used in a server.")
            return
        await ctx.defer(ephemeral=True)
        s = await _ensure_settings(self.bot, ctx.guild.id)
        try:
            bad_words: list = json.loads(s.get("bad_words_list", "[]") or "[]")
        except Exception:
            bad_words = []
        if not bad_words:
            await ctx.send_info("Bad Words List", "No bad words configured yet.")
            return
        # Show words as spoilers to avoid triggering filters
        spoilered = " ".join(f"||{w}||" for w in bad_words)
        embed = EmbedBuilder.base(
            title="🚫 Bad Words List",
            description=f"**{len(bad_words)} word(s)** filtered:\n\n{spoilered[:3000]}",
            color=BRAND,
            footer_text="KROVEX • Words shown as spoilers",
        )
        await ctx.reply(embed=embed, ephemeral=True)

    @commands.command(name="badwordslist", help="Show all filtered words (admin only).")
    @commands.has_permissions(administrator=True)
    async def badwordslist_prefix(self, ctx: commands.Context) -> None:
        await self._execute_badwordslist(UnifiedContext.from_prefix(ctx))

    @app_commands.command(name="badwordslist", description="Show all filtered words/phrases.")
    @app_commands.default_permissions(administrator=True)
    async def badwordslist_slash(self, interaction: discord.Interaction) -> None:
        await self._execute_badwordslist(UnifiedContext.from_interaction(interaction))

    # ══════════════════════════════════════════════════════════════════════════
    # 14. capslimit
    # ══════════════════════════════════════════════════════════════════════════

    async def _execute_capslimit(self, ctx: UnifiedContext, percentage: int) -> None:
        if not ctx.guild:
            await ctx.send_error("Server Only", "This command can only be used in a server.")
            return
        if not (50 <= percentage <= 100):
            await ctx.send_error("Out of Range", "Percentage must be between 50 and 100.")
            return
        await _ensure_settings(self.bot, ctx.guild.id)
        await self.bot.db.execute(
            "UPDATE automod_settings SET caps_percentage=? WHERE guild_id=?",
            (percentage, ctx.guild.id)
        )
        _invalidate_automod_cache(self.bot, ctx.guild.id)
        await ctx.send_success("Caps Limit Updated", f"Caps filter threshold set to **{percentage}%**.")

    @commands.command(name="capslimit", help="Set caps filter percentage threshold (50-100).")
    @commands.has_permissions(administrator=True)
    async def capslimit_prefix(self, ctx: commands.Context, percentage: int) -> None:
        await self._execute_capslimit(UnifiedContext.from_prefix(ctx), percentage)

    @app_commands.command(name="capslimit", description="Set caps filter percentage threshold (50-100%).")
    @app_commands.describe(percentage="Caps percentage threshold (50-100)")
    @app_commands.default_permissions(administrator=True)
    async def capslimit_slash(self, interaction: discord.Interaction, percentage: int) -> None:
        await self._execute_capslimit(UnifiedContext.from_interaction(interaction), percentage)

    # ══════════════════════════════════════════════════════════════════════════
    # 15. emojilimit
    # ══════════════════════════════════════════════════════════════════════════

    async def _execute_emojilimit(self, ctx: UnifiedContext, count: int) -> None:
        if not ctx.guild:
            await ctx.send_error("Server Only", "This command can only be used in a server.")
            return
        if not (1 <= count <= 50):
            await ctx.send_error("Out of Range", "Emoji limit must be between 1 and 50.")
            return
        await _ensure_settings(self.bot, ctx.guild.id)
        await self.bot.db.execute(
            "UPDATE automod_settings SET emoji_limit=? WHERE guild_id=?",
            (count, ctx.guild.id)
        )
        _invalidate_automod_cache(self.bot, ctx.guild.id)
        await ctx.send_success("Emoji Limit Updated", f"Emoji spam filter limit set to **{count}** emojis per message.")

    @commands.command(name="emojilimit", help="Set emoji limit per message (1-50).")
    @commands.has_permissions(administrator=True)
    async def emojilimit_prefix(self, ctx: commands.Context, count: int) -> None:
        await self._execute_emojilimit(UnifiedContext.from_prefix(ctx), count)

    @app_commands.command(name="emojilimit", description="Set emoji limit per message (1-50).")
    @app_commands.describe(count="Max emojis per message (1-50)")
    @app_commands.default_permissions(administrator=True)
    async def emojilimit_slash(self, interaction: discord.Interaction, count: int) -> None:
        await self._execute_emojilimit(UnifiedContext.from_interaction(interaction), count)

    # ══════════════════════════════════════════════════════════════════════════
    # 16. mentionlimit
    # ══════════════════════════════════════════════════════════════════════════

    async def _execute_mentionlimit(self, ctx: UnifiedContext, count: int) -> None:
        if not ctx.guild:
            await ctx.send_error("Server Only", "This command can only be used in a server.")
            return
        if not (1 <= count <= 20):
            await ctx.send_error("Out of Range", "Mention limit must be between 1 and 20.")
            return
        await _ensure_settings(self.bot, ctx.guild.id)
        await self.bot.db.execute(
            "UPDATE automod_settings SET mention_limit=? WHERE guild_id=?",
            (count, ctx.guild.id)
        )
        _invalidate_automod_cache(self.bot, ctx.guild.id)
        await ctx.send_success(
            "Mention Limit Updated",
            f"Maximum allowed mention occurrences set to **{count}** per message; enforcement triggers above this limit.",
        )

    @commands.command(name="mentionlimit", help="Set max mentions per message (1-20).")
    @commands.has_permissions(administrator=True)
    async def mentionlimit_prefix(self, ctx: commands.Context, count: int) -> None:
        await self._execute_mentionlimit(UnifiedContext.from_prefix(ctx), count)

    @app_commands.command(name="mentionlimit", description="Set max mentions per message; triggers above the limit.")
    @app_commands.describe(count="Max mentions per message (1-20)")
    @app_commands.default_permissions(administrator=True)
    async def mentionlimit_slash(self, interaction: discord.Interaction, count: int) -> None:
        await self._execute_mentionlimit(UnifiedContext.from_interaction(interaction), count)

    # ══════════════════════════════════════════════════════════════════════════
    # 17. floodlimit
    # ══════════════════════════════════════════════════════════════════════════

    async def _execute_floodlimit(self, ctx: UnifiedContext, messages: int, seconds: int) -> None:
        if not ctx.guild:
            await ctx.send_error("Server Only", "This command can only be used in a server.")
            return
        if messages < 2 or messages > 30:
            await ctx.send_error("Out of Range", "Message count must be between 2 and 30.")
            return
        if seconds < 1 or seconds > 60:
            await ctx.send_error("Out of Range", "Seconds must be between 1 and 60.")
            return
        await _ensure_settings(self.bot, ctx.guild.id)
        await self.bot.db.execute(
            "UPDATE automod_settings SET repeat_threshold=?, flood_messages=?, flood_interval_seconds=? WHERE guild_id=?",
            (messages, messages, seconds, ctx.guild.id)
        )
        _invalidate_automod_cache(self.bot, ctx.guild.id)
        await ctx.send_success(
            "Flood Limit Updated",
            f"Flood filter set to **{messages} messages** per **{seconds} seconds**."
        )

    @commands.command(name="floodlimit", help="Set flood threshold: max N messages in X seconds.")
    @commands.has_permissions(administrator=True)
    async def floodlimit_prefix(self, ctx: commands.Context, messages: int, seconds: int) -> None:
        await self._execute_floodlimit(UnifiedContext.from_prefix(ctx), messages, seconds)

    @app_commands.command(name="floodlimit", description="Set flood threshold: max N messages in X seconds.")
    @app_commands.describe(messages="Max messages in the window", seconds="Time window in seconds")
    @app_commands.default_permissions(administrator=True)
    async def floodlimit_slash(self, interaction: discord.Interaction, messages: int, seconds: int) -> None:
        await self._execute_floodlimit(UnifiedContext.from_interaction(interaction), messages, seconds)

    # ══════════════════════════════════════════════════════════════════════════
    # 18. automodruleadd
    # ══════════════════════════════════════════════════════════════════════════

    async def _execute_automodruleadd(self, ctx: UnifiedContext, name: str, rule_type: str,
                                       pattern: str, action: str = "delete") -> None:
        if not ctx.guild:
            await ctx.send_error("Server Only", "This command can only be used in a server.")
            return
        rule_type = rule_type.lower()
        action = action.lower()
        if rule_type not in ("regex", "word", "domain"):
            await ctx.send_error("Invalid Type", "Rule type must be `regex`, `word`, or `domain`.")
            return
        if action not in ("delete", "warn", "timeout"):
            await ctx.send_error("Invalid Action", "Action must be `delete`, `warn`, or `timeout`.")
            return
        # Validate regex
        if rule_type == "regex":
            try:
                re.compile(pattern)
            except re.error as e:
                await ctx.send_error("Invalid Regex", f"Pattern is not valid regex: `{e}`")
                return
        await self.bot.db.execute(
            "INSERT INTO automod_rules (guild_id, name, rule_type, pattern, action, duration_seconds, enabled) VALUES (?,?,?,?,?,?,1)",
            (ctx.guild.id, name, rule_type.lower(), pattern, action.lower(), 300)
        )
        _invalidate_automod_cache(self.bot, ctx.guild.id)
        await ctx.send_success(
            "Rule Added",
            f"Created `{rule_type}` rule **{name}**\nPattern: `{pattern[:100]}`\nAction: `{action}`"
        )

    @commands.command(name="automodruleadd", help="Add a custom automod rule.")
    @commands.has_permissions(administrator=True)
    async def automodruleadd_prefix(self, ctx: commands.Context, name: str, rule_type: str,
                                     pattern: str, action: str = "delete") -> None:
        await self._execute_automodruleadd(UnifiedContext.from_prefix(ctx), name, rule_type, pattern, action)

    @app_commands.command(name="automodruleadd", description="Add a custom automod rule.")
    @app_commands.describe(
        name="Rule name", rule_type="Type: regex, word, domain",
        pattern="Pattern to match", action="Action: delete, warn, timeout"
    )
    @app_commands.default_permissions(administrator=True)
    async def automodruleadd_slash(self, interaction: discord.Interaction, name: str,
                                    rule_type: str, pattern: str, action: str = "delete") -> None:
        await self._execute_automodruleadd(UnifiedContext.from_interaction(interaction), name, rule_type, pattern, action)

    # ══════════════════════════════════════════════════════════════════════════
    # 19. automodruleremove
    # ══════════════════════════════════════════════════════════════════════════

    async def _execute_automodruleremove(self, ctx: UnifiedContext, rule_id: int) -> None:
        if not ctx.guild:
            await ctx.send_error("Server Only", "This command can only be used in a server.")
            return
        row = await self.bot.db.fetchone(
            "SELECT * FROM automod_rules WHERE rule_id=? AND guild_id=?", (rule_id, ctx.guild.id)
        )
        if not row:
            await ctx.send_error("Not Found", f"No rule found with ID `{rule_id}`.")
            return
        await self.bot.db.execute("DELETE FROM automod_rules WHERE rule_id=? AND guild_id=?", (rule_id, ctx.guild.id))
        _invalidate_automod_cache(self.bot, ctx.guild.id)
        await ctx.send_success("Rule Removed", f"Deleted rule **{row['name']}** (`#{rule_id}`).")

    @commands.command(name="automodruleremove", help="Remove a custom automod rule by ID.")
    @commands.has_permissions(administrator=True)
    async def automodruleremove_prefix(self, ctx: commands.Context, rule_id: int) -> None:
        await self._execute_automodruleremove(UnifiedContext.from_prefix(ctx), rule_id)

    @app_commands.command(name="automodruleremove", description="Remove a custom automod rule by ID.")
    @app_commands.describe(rule_id="Rule ID to remove")
    @app_commands.default_permissions(administrator=True)
    async def automodruleremove_slash(self, interaction: discord.Interaction, rule_id: int) -> None:
        await self._execute_automodruleremove(UnifiedContext.from_interaction(interaction), rule_id)

    # ══════════════════════════════════════════════════════════════════════════
    # 20. automodruleedit
    # ══════════════════════════════════════════════════════════════════════════

    async def _execute_automodruleedit(self, ctx: UnifiedContext, rule_id: int,
                                        field: str, value: str) -> None:
        if not ctx.guild:
            await ctx.send_error("Server Only", "This command can only be used in a server.")
            return
        field = field.lower()
        allowed = {"pattern", "action", "enabled"}
        if field not in allowed:
            await ctx.send_error("Invalid Field", f"Field must be one of: {', '.join(f'`{f}`' for f in allowed)}")
            return
        row = await self.bot.db.fetchone(
            "SELECT * FROM automod_rules WHERE rule_id=? AND guild_id=?", (rule_id, ctx.guild.id)
        )
        if not row:
            await ctx.send_error("Not Found", f"No rule found with ID `{rule_id}`.")
            return
        # Coerce
        if field == "enabled":
            db_val: object = 1 if value.lower() in ("1", "true", "yes", "enable") else 0
        elif field == "action":
            if value.lower() not in ("delete", "warn", "timeout"):
                await ctx.send_error("Invalid Action", "Action must be `delete`, `warn`, or `timeout`.")
                return
            db_val = value.lower()
        else:
            if row.get("rule_type") == "regex":
                try:
                    re.compile(value)
                except re.error as e:
                    await ctx.send_error("Invalid Regex", str(e))
                    return
            db_val = value

        await self.bot.db.execute(
            f"UPDATE automod_rules SET {field}=? WHERE rule_id=? AND guild_id=?", (db_val, rule_id, ctx.guild.id)
        )
        _invalidate_automod_cache(self.bot, ctx.guild.id)
        await ctx.send_success("Rule Updated", f"Rule `#{rule_id}` → `{field}` set to `{db_val}`.")

    @commands.command(name="automodruleedit", help="Edit a custom rule field (pattern, action, enabled).")
    @commands.has_permissions(administrator=True)
    async def automodruleedit_prefix(self, ctx: commands.Context, rule_id: int, field: str, *, value: str) -> None:
        await self._execute_automodruleedit(UnifiedContext.from_prefix(ctx), rule_id, field, value)

    @app_commands.command(name="automodruleedit", description="Edit a custom rule field.")
    @app_commands.describe(rule_id="Rule ID", field="Field: pattern, action, enabled", value="New value")
    @app_commands.default_permissions(administrator=True)
    async def automodruleedit_slash(self, interaction: discord.Interaction,
                                     rule_id: int, field: str, value: str) -> None:
        await self._execute_automodruleedit(UnifiedContext.from_interaction(interaction), rule_id, field, value)

    # ══════════════════════════════════════════════════════════════════════════
    # 21. automodexempt
    # ══════════════════════════════════════════════════════════════════════════

    async def _execute_automodexempt(self, ctx: UnifiedContext, operation: str,
                                      target: str) -> None:
        if not ctx.guild:
            await ctx.send_error("Server Only", "This command can only be used in a server.")
            return
        operation = operation.lower()
        if operation not in ("add", "remove"):
            await ctx.send_error("Invalid Operation", "Use `add` or `remove`.")
            return
        s = await _ensure_settings(self.bot, ctx.guild.id)
        try:
            exempt_roles: list    = json.loads(s.get("exempt_roles", "[]") or "[]")
            exempt_channels: list = json.loads(s.get("exempt_channels", "[]") or "[]")
        except Exception:
            exempt_roles, exempt_channels = [], []

        # Resolve the target
        target_id: Optional[int] = None
        kind: Optional[str] = None
        # Try to parse as ID or mention
        raw_id = target.strip("<>#@&!")
        if raw_id.isdigit():
            tid = int(raw_id)
            # Check role
            role = ctx.guild.get_role(tid)
            if role:
                target_id = tid
                kind = "role"
            else:
                # Check channel
                chan = ctx.guild.get_channel(tid)
                if chan:
                    target_id = tid
                    kind = "channel"
        if target_id is None:
            # Try name match
            name_lower = target.lower().lstrip("#@")
            for r in ctx.guild.roles:
                if r.name.lower() == name_lower:
                    target_id = r.id
                    kind = "role"
                    break
            if target_id is None:
                for ch in ctx.guild.text_channels:
                    if ch.name.lower() == name_lower:
                        target_id = ch.id
                        kind = "channel"
                        break

        if target_id is None:
            await ctx.send_error("Not Found", f"Could not resolve `{target}` to a role or channel.")
            return

        if kind == "role":
            if operation == "add":
                if target_id in exempt_roles:
                    await ctx.send_info("Already Exempt", f"{target_id} is already an AutoMod-exempt role.")
                    return
                exempt_roles.append(target_id)
            else:
                if target_id not in exempt_roles:
                    await ctx.send_error("Not Exempt", f"{target_id} is not an AutoMod-exempt role.")
                    return
                exempt_roles = [r for r in exempt_roles if r != target_id]
            await self.bot.db.execute(
                "UPDATE automod_settings SET exempt_roles=? WHERE guild_id=?",
                (json.dumps(exempt_roles), ctx.guild.id)
            )
            _invalidate_automod_cache(self.bot, ctx.guild.id)
            label = f"<@&{target_id}>"
        else:
            if operation == "add":
                if target_id in exempt_channels:
                    await ctx.send_info("Already Exempt", f"{target_id} is already an AutoMod-exempt channel.")
                    return
                exempt_channels.append(target_id)
            else:
                if target_id not in exempt_channels:
                    await ctx.send_error("Not Exempt", f"{target_id} is not an AutoMod-exempt channel.")
                    return
                exempt_channels = [c for c in exempt_channels if c != target_id]
            await self.bot.db.execute(
                "UPDATE automod_settings SET exempt_channels=? WHERE guild_id=?",
                (json.dumps(exempt_channels), ctx.guild.id)
            )
            _invalidate_automod_cache(self.bot, ctx.guild.id)
            label = f"<#{target_id}>"

        verb = "Added" if operation == "add" else "Removed"
        await ctx.send_success(
            f"Exemption {verb}",
            f"{label} has been {'added to' if operation == 'add' else 'removed from'} AutoMod exemptions."
        )

    @commands.command(name="automodexempt", help="Add/remove a role or channel from automod exemptions.")
    @commands.has_permissions(administrator=True)
    async def automodexempt_prefix(self, ctx: commands.Context, operation: str, *, target: str) -> None:
        await self._execute_automodexempt(UnifiedContext.from_prefix(ctx), operation, target)

    @app_commands.command(name="automodexempt", description="Add/remove a role or channel from automod exemptions.")
    @app_commands.describe(operation="add or remove", target="Role or channel (name, ID, or mention)")
    @app_commands.default_permissions(administrator=True)
    async def automodexempt_slash(self, interaction: discord.Interaction,
                                   operation: str, target: str) -> None:
        await self._execute_automodexempt(UnifiedContext.from_interaction(interaction), operation, target)

    # ══════════════════════════════════════════════════════════════════════════
    # 22. automodlogs
    # ══════════════════════════════════════════════════════════════════════════

    async def _execute_automodlogs(self, ctx: UnifiedContext, limit: int = 10) -> None:
        if not ctx.guild:
            await ctx.send_error("Server Only", "This command can only be used in a server.")
            return
        await ctx.defer(ephemeral=False)
        limit = max(1, min(limit, 25))
        rows = await self.bot.db.fetchall(
            "SELECT * FROM automod_violations WHERE guild_id=? ORDER BY timestamp DESC LIMIT ?",
            (ctx.guild.id, limit)
        )
        if not rows:
            await ctx.send_info("No Violations", "No automod violations logged yet.")
            return
        embed = EmbedBuilder.base(
            title=f"📜 AutoMod Violation Log (last {len(rows)})",
            color=BRAND,
            footer_text="KROVEX • AutoMod Logs",
        )
        for row in rows:
            ts = row.get("timestamp", "")
            user_mention = f"<@{row['user_id']}>"
            embed.add_field(
                name=f"`#{row.get('id', row.get('rule_id', '?'))}` {row['rule_type']} - {row['action_taken']}",
                value=f"**User:** {user_mention}\n**Matched:** `{str(row.get('matched_content',''))[:60]}`\n**When:** {ts}",
                inline=False,
            )
        await ctx.reply(embed=embed)

    @commands.command(name="automodlogs", help="Show last N automod violations (default 10, max 25).")
    @commands.has_permissions(administrator=True)
    async def automodlogs_prefix(self, ctx: commands.Context, limit: int = 10) -> None:
        await self._execute_automodlogs(UnifiedContext.from_prefix(ctx), limit)

    @app_commands.command(name="automodlogs", description="Show last N automod violations (default 10, max 25).")
    @app_commands.describe(limit="Number of recent violations to show (1-25)")
    @app_commands.default_permissions(administrator=True)
    async def automodlogs_slash(self, interaction: discord.Interaction, limit: int = 10) -> None:
        await self._execute_automodlogs(UnifiedContext.from_interaction(interaction), limit)

    async def _execute_domainallowlist(
        self, ctx: UnifiedContext, action: str, domain: Optional[str] = None
    ) -> None:
        if not ctx.guild:
            return
        is_admin = (
            getattr(getattr(ctx.author, "guild_permissions", None), "administrator", False)
            or ctx.author.id == getattr(ctx.guild, "owner_id", None)
        )
        if not is_admin:
            await ctx.send_error("Permission Denied", "Administrator permission required.")
            return
        s = await _ensure_settings(self.bot, ctx.guild.id)
        try:
            allowlist = json.loads(s.get("phishing_allowlist", "[]") or "[]")
        except Exception:
            allowlist = []

        act = action.lower().strip()
        if act == "list":
            text = ", ".join(f"`{d}`" for d in allowlist) if allowlist else "No allowlisted domains configured."
            await ctx.send_info("Phishing Domain Allowlist", text)
            return
        if not domain:
            await ctx.send_error("Missing Domain", "Provide a domain (e.g. `example.com`).")
            return
        clean = domain.lower().strip().lstrip("https://").lstrip("http://").split("/")[0]
        if act == "add":
            if clean in allowlist:
                await ctx.send_info("Already Allowlisted", f"`{clean}` is already in this server's phishing allowlist.")
                return
            allowlist.append(clean)
            await self.bot.db.execute(
                "UPDATE automod_settings SET phishing_allowlist=? WHERE guild_id=?",
                (json.dumps(allowlist), ctx.guild.id),
            )
            _invalidate_automod_cache(self.bot, ctx.guild.id)
            await ctx.send_success("Domain Allowlisted", f"`{clean}` added to this server's phishing allowlist.")
            return
        if act == "remove":
            if clean in allowlist:
                allowlist.remove(clean)
                await self.bot.db.execute(
                    "UPDATE automod_settings SET phishing_allowlist=? WHERE guild_id=?",
                    (json.dumps(allowlist), ctx.guild.id),
                )
                _invalidate_automod_cache(self.bot, ctx.guild.id)
                await ctx.send_success("Domain Removed", f"`{clean}` removed from this server's phishing allowlist.")
            else:
                await ctx.send_error("Not Found", f"`{clean}` is not in this server's allowlist.")
            return
        await ctx.send_error("Invalid Action", "Use `add`, `remove`, or `list`.")

    async def _execute_config(self, ctx: UnifiedContext) -> None:
        service = await self._require_runtime(ctx)
        if service is None or ctx.guild is None:
            return
        try:
            settings = await _ensure_settings(self.bot, ctx.guild.id)
            actions = json.loads(settings.get("actions_json", "{}") or "{}")
            words = json.loads(settings.get("bad_words_list", "[]") or "[]")
            domains = json.loads(settings.get("blocked_domains", "[]") or "[]")
            escalation = json.loads(settings.get("punishment_escalation", "[]") or "[]")
        except Exception as exc:
            logger.exception("Could not read AutoMod settings for guild %s.", ctx.guild.id)
            await ctx.send_error("AutoMod Config Unavailable", f"Could not load saved configuration ({type(exc).__name__}).")
            return
        if not isinstance(actions, dict) or not isinstance(words, list) or not isinstance(domains, list) or not isinstance(escalation, list):
            await ctx.send_error("AutoMod Config Invalid", "Saved AutoMod configuration contains an invalid data shape.")
            return

        embed = EmbedBuilder.base(
            title="🛡️ KROVEX AutoMod Configuration",
            description=f"**Enforcement engine:** Active\n**Guild AutoMod:** {'Enabled' if settings.get('enabled') else 'Disabled'}",
            color=BRAND,
        )
        embed.add_field(
            name="Detection thresholds",
            value=(
                f"Spam: {settings.get('flood_messages', 5)} messages / {settings.get('flood_interval_seconds', 1)}s\n"
                f"Mentions: {settings.get('mention_limit', 5)} / message; "
                f"{settings.get('mention_window_limit', 10)} / {settings.get('mention_window_seconds', 5)}s\n"
                f"Caps: {settings.get('caps_percentage', 70)}% from {settings.get('caps_min_chars', 10)} letters\n"
                f"Emoji: {settings.get('emoji_limit', 8)} / message\n"
                f"Message length: {settings.get('max_message_length', 2000)} characters"
            ),
            inline=False,
        )
        embed.add_field(
            name="Configured content",
            value=f"Blocked words: {len(words)} · Blocked domains: {len(domains)} · Escalation steps: {len(escalation)}",
            inline=False,
        )
        if actions:
            embed.add_field(
                name="Punishment actions",
                value="\n".join(f"`{rule}` → `{action}`" for rule, action in sorted(actions.items())[:12]),
                inline=False,
            )
        await ctx.reply(embed=embed)

    async def _execute_module_config(self, ctx: UnifiedContext, module: str, enabled: bool, **options) -> None:
        if not ctx.guild:
            await ctx.send_error("Server Only", "This command can only be used in a server.")
            return
        field_maps = {
            "spam": ("flood_enabled", "repeat_enabled"),
            "mentions": ("mentions_enabled",),
            "links": ("links_blocked",),
            "words": ("bad_words_enabled",),
            "caps": ("caps_enabled",),
            "emoji": ("emojis_enabled",),
            "flood": ("flood_enabled",),
        }
        fields = field_maps.get(module)
        if fields is None:
            await ctx.send_error("Invalid Module", "Unknown AutoMod module.")
            return
        updates = {column: int(enabled) for column in fields}
        if module in {"spam", "flood"}:
            messages = int(options.get("messages", 5))
            seconds = int(options.get("seconds", 5 if module == "spam" else 1))
            if not 2 <= messages <= 30 or not 1 <= seconds <= 60:
                await ctx.send_error("Invalid Threshold", "Message count must be 2–30 and the window 1–60 seconds.")
                return
            updates.update({"flood_messages": messages, "repeat_threshold": messages, "flood_interval_seconds": seconds})
        elif module == "mentions":
            limit = int(options.get("limit", 5))
            window = int(options.get("window", 5))
            window_limit = int(options.get("window_limit", 10))
            if not 1 <= limit <= 20 or not 1 <= window <= 300 or not 1 <= window_limit <= 100:
                await ctx.send_error("Invalid Threshold", "Mention limit must be 1–20; window 1–300s; window count 1–100.")
                return
            updates.update({"mention_limit": limit, "mention_window_seconds": window, "mention_window_limit": window_limit})
        elif module == "caps":
            percentage = int(options.get("percentage", 70))
            min_chars = int(options.get("min_chars", 10))
            if not 50 <= percentage <= 100 or not 3 <= min_chars <= 500:
                await ctx.send_error("Invalid Threshold", "Caps percentage must be 50–100 and minimum letters 3–500.")
                return
            updates.update({"caps_percentage": percentage, "caps_min_chars": min_chars})
        elif module == "emoji":
            limit = int(options.get("limit", 8))
            if not 1 <= limit <= 50:
                await ctx.send_error("Invalid Threshold", "Emoji limit must be between 1 and 50.")
                return
            updates["emoji_limit"] = limit
        elif module == "words":
            word = (options.get("word") or "").strip().casefold()
            operation = options.get("operation")
            if bool(word) != bool(operation) or operation not in (None, "add", "remove"):
                await ctx.send_error("Invalid Word Operation", "Provide both a word and add/remove operation, or neither.")
                return
            if word:
                try:
                    settings = await _ensure_settings(self.bot, ctx.guild.id)
                    words = json.loads(settings.get("bad_words_list", "[]") or "[]")
                except Exception as exc:
                    await ctx.send_error("AutoMod Read Failed", f"Could not load blocked words ({type(exc).__name__}).")
                    return
                if operation == "add" and word not in words:
                    words.append(word)
                elif operation == "remove" and word in words:
                    words.remove(word)
                elif operation == "remove":
                    await ctx.send_error("Word Not Found", f"`{word}` is not in the blocked-word list.")
                    return
                updates["bad_words_list"] = json.dumps(words)
        await self._persist_settings(
            ctx,
            updates,
            f"{module.title()} protection saved",
            f"{module.title()} detection is {'enabled' if enabled else 'disabled'}; saved settings were reloaded by the active engine.",
        )

    async def _execute_action(self, ctx: UnifiedContext, rule: str, action: str) -> None:
        if not ctx.guild:
            await ctx.send_error("Server Only", "This command can only be used in a server.")
            return
        if action not in {"delete", "warn", "timeout", "kick", "ban", "quarantine", "dm"}:
            await ctx.send_error("Invalid Action", "Choose delete, warn, timeout, kick, ban, quarantine, or dm.")
            return
        try:
            settings = await _ensure_settings(self.bot, ctx.guild.id)
            actions = json.loads(settings.get("actions_json", "{}") or "{}")
            if not isinstance(actions, dict):
                raise ValueError("actions_json must be an object")
            if action == "quarantine" and not settings.get("quarantine_role_id"):
                await ctx.send_error("Quarantine Not Configured", "Set an AutoMod quarantine role before selecting this action.")
                return
            actions[rule] = action
            updates = {"actions_json": json.dumps(actions, sort_keys=True)}
        except Exception as exc:
            await ctx.send_error("AutoMod Read Failed", f"Could not update action policy ({type(exc).__name__}).")
            return
        await self._persist_settings(ctx, updates, "Punishment Saved", f"`{rule}` violations will use `{action}` when enforcement succeeds.")

    async def _execute_limit(self, ctx: UnifiedContext, rule: str, limit: int, seconds: Optional[int] = None) -> None:
        if not ctx.guild:
            await ctx.send_error("Server Only", "This command can only be used in a server.")
            return
        column_limits = {
            "spam": ("flood_messages", 2, 30),
            "flood": ("flood_messages", 2, 30),
            "repeat": ("repeat_threshold", 2, 30),
            "mentions": ("mention_limit", 1, 20),
            "emoji": ("emoji_limit", 1, 50),
            "caps": ("caps_percentage", 50, 100),
            "length": ("max_message_length", 0, 4000),
        }
        config = column_limits.get(rule)
        if config is None:
            await ctx.send_error("Invalid Rule", "Unknown threshold rule.")
            return
        column, minimum, maximum = config
        if not minimum <= limit <= maximum:
            await ctx.send_error(
                "Invalid Threshold",
                f"`{rule}` must be between {minimum} and {maximum}."
                + (" (0 disables the length limit)." if rule == "length" else ""),
            )
            return
        updates = {column: limit}
        if rule == "spam":
            updates["repeat_threshold"] = limit
        if seconds is not None:
            if not 1 <= seconds <= 300:
                await ctx.send_error("Invalid Window", "The time window must be between 1 and 300 seconds.")
                return
            if rule in {"spam", "flood"}:
                updates["flood_interval_seconds"] = seconds
            elif rule == "mentions":
                updates["mention_window_seconds"] = seconds
                updates["mention_window_limit"] = limit
        await self._persist_settings(ctx, updates, "AutoMod Limit Saved", f"`{rule}` threshold is now `{limit}`.")

    async def _execute_blocked_domain(self, ctx: UnifiedContext, operation: str, domain: Optional[str]) -> None:
        if not ctx.guild:
            await ctx.send_error("Server Only", "This command can only be used in a server.")
            return
        if operation not in {"add", "remove", "list"}:
            await ctx.send_error("Invalid Operation", "Use add, remove, or list.")
            return
        try:
            settings = await _ensure_settings(self.bot, ctx.guild.id)
            domains = json.loads(settings.get("blocked_domains", "[]") or "[]")
            if operation == "list":
                await ctx.send_info("Blocked Domains", ", ".join(f"`{item}`" for item in domains) or "No blocked domains.")
                return
            normalized = (domain or "").lower().strip().rstrip(".")
            normalized = normalized.removeprefix("https://").removeprefix("http://").split("/", 1)[0]
            if not normalized or " " in normalized or "." not in normalized:
                await ctx.send_error("Invalid Domain", "Provide a hostname such as `example.com`.")
                return
            if operation == "add" and normalized not in domains:
                domains.append(normalized)
            elif operation == "remove" and normalized not in domains:
                await ctx.send_error("Domain Not Found", f"`{normalized}` is not blocked.")
                return
            elif operation == "remove":
                domains.remove(normalized)
            updates = {"blocked_domains": json.dumps(domains)}
        except Exception as exc:
            await ctx.send_error("AutoMod Read Failed", f"Could not update blocked domains ({type(exc).__name__}).")
            return
        await self._persist_settings(ctx, updates, "Blocked Domains Saved", f"`{normalized}` was {operation}ed.")

    async def _execute_raid(self, ctx: UnifiedContext, enabled: bool, joins: int, seconds: int) -> None:
        if not ctx.guild:
            await ctx.send_error("Server Only", "This command can only be used in a server.")
            return
        security_service = self.bot.get_cog("SecurityService") if hasattr(self.bot, "get_cog") else None
        if security_service is None or not hasattr(security_service, "on_member_join"):
            await ctx.send_error("Raid Protection Unavailable", "SecurityService is not loaded; no settings were changed.")
            return
        if not 2 <= joins <= 100 or not 1 <= seconds <= 300:
            await ctx.send_error("Invalid Threshold", "Join threshold must be 2–100 and window 1–300 seconds.")
            return
        try:
            await self.bot.db.execute("INSERT OR IGNORE INTO security_settings (guild_id) VALUES (?)", (ctx.guild.id,))
            await self.bot.db.execute(
                "UPDATE security_settings SET anti_raid=?, join_rate_max=?, join_rate_seconds=? WHERE guild_id=?",
                (int(enabled), joins, seconds, ctx.guild.id),
            )
            saved = await self.bot.db.fetchone(
                "SELECT anti_raid, join_rate_max, join_rate_seconds FROM security_settings WHERE guild_id=?",
                (ctx.guild.id,),
            )
            if not saved or int(saved["anti_raid"]) != int(enabled) or int(saved["join_rate_max"]) != joins or int(saved["join_rate_seconds"]) != seconds:
                raise RuntimeError("saved raid settings did not match requested values")
        except Exception as exc:
            logger.exception("AutoMod raid configuration failed for guild %s.", ctx.guild.id)
            await ctx.send_error("Raid Settings Failed", f"Could not persist raid settings ({type(exc).__name__}).")
            return
        await ctx.send_success(
            "Raid Protection Saved",
            f"SecurityService raid detection is {'enabled' if enabled else 'disabled'} "
            f"at {joins} joins per {seconds}s. No raid punishment is claimed unless its configured policy succeeds.",
        )

    @commands.command(name="domainallowlist", help="Manage per-guild phishing domain allowlist (add/remove/list).")
    @commands.has_permissions(administrator=True)
    async def domainallowlist_prefix(self, ctx: commands.Context, action: str, domain: Optional[str] = None) -> None:
        await self._execute_domainallowlist(UnifiedContext.from_prefix(ctx), action, domain)

    @commands.command(name="automodsync", help="Sync KROVEX bad-words rules to Discord's native AutoMod.")
    @commands.has_permissions(administrator=True)
    async def automodsync_prefix(self, ctx: commands.Context) -> None:
        uctx = UnifiedContext.from_prefix(ctx)
        is_admin = bool(
            uctx.guild
            and (
                getattr(getattr(uctx.author, "guild_permissions", None), "administrator", False)
                or uctx.author.id == getattr(uctx.guild, "owner_id", None)
            )
        )
        if not is_admin:
            await uctx.send_error("Permission Denied", "Administrator permission required.")
            return
        am_svc = self.bot.get_cog("AutoModService")
        if not am_svc or not hasattr(am_svc, "sync_native_automod"):
            await uctx.send_error("Unavailable", "AutoModService is not loaded.")
            return
        ok, msg = await am_svc.sync_native_automod(uctx.guild)
        if ok:
            await uctx.send_success("Native AutoMod Synced", msg)
        else:
            await uctx.send_error("Native AutoMod Sync", msg)

    @app_commands.command(name="config", description="Show the persisted AutoMod configuration and runtime status.")
    @app_commands.default_permissions(administrator=True)
    async def automod_config_slash(self, interaction: discord.Interaction) -> None:
        await self._execute_config(UnifiedContext.from_interaction(interaction))

    @settings_group.command(name="status", description="Show AutoMod runtime status.")
    @app_commands.default_permissions(administrator=True)
    async def automod_status_slash(self, interaction: discord.Interaction) -> None:
        await self._execute_automod(UnifiedContext.from_interaction(interaction))

    @commands.command(name="automodconfig", help="Show the live AutoMod configuration.")
    @commands.has_permissions(administrator=True)
    async def automod_config_prefix(self, ctx: commands.Context) -> None:
        await self._execute_config(UnifiedContext.from_prefix(ctx))

    @settings_group.command(name="enable", description="Enable live AutoMod for this server.")
    @app_commands.default_permissions(administrator=True)
    async def automod_enable_slash(self, interaction: discord.Interaction) -> None:
        await self._execute_global_toggle(UnifiedContext.from_interaction(interaction), "enable")

    @settings_group.command(name="disable", description="Disable live AutoMod and preserve its configuration.")
    @app_commands.default_permissions(administrator=True)
    async def automod_disable_slash(self, interaction: discord.Interaction) -> None:
        await self._execute_global_toggle(UnifiedContext.from_interaction(interaction), "disable")

    @settings_group.command(name="reset", description="Disable AutoMod and reset settings; preserve rules and incident history.")
    @app_commands.describe(confirm="Confirm resetting AutoMod settings (custom rules and logs are preserved).")
    @app_commands.default_permissions(administrator=True)
    async def automod_reset_slash(self, interaction: discord.Interaction, confirm: bool = False) -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        if not confirm:
            await ctx.send_info(
                "Confirmation Required",
                "No changes made. Run `/automod settings reset` with `confirm` enabled. This disables AutoMod and resets thresholds, exemptions, word/domain lists, action overrides, and escalation settings; custom rules and incident history remain.",
            )
            return
        await self._reset_settings(ctx)

    @commands.command(name="automodreset", help="Reset AutoMod settings; add 'confirm' to apply.")
    @commands.has_permissions(administrator=True)
    async def automod_reset_prefix(self, ctx: commands.Context, confirm: Optional[str] = None) -> None:
        if (confirm or "").casefold() != "confirm":
            await ctx.send_info("Confirmation Required", "No changes made. Run `automodreset confirm` to reset settings.")
            return
        await self._reset_settings(UnifiedContext.from_prefix(ctx))

    async def _reset_settings(self, ctx: UnifiedContext) -> None:
        if not ctx.guild:
            await ctx.send_error("Server Only", "This command can only be used in a server.")
            return
        defaults = {
            "enabled": 0, "bad_words_enabled": 1, "bad_words_list": "[]",
            "invites_blocked": 1, "links_blocked": 0, "caps_enabled": 1,
            "caps_min_chars": 10, "caps_percentage": 70, "emojis_enabled": 1,
            "emoji_limit": 8, "mention_limit": 5, "mentions_enabled": 1,
            "repeat_enabled": 1, "repeat_threshold": 3, "flood_enabled": 1,
            "flood_messages": 5, "flood_interval_seconds": 1.0,
            "exempt_roles": "[]", "exempt_channels": "[]", "blocked_domains": "[]",
            "max_message_length": 2000, "mention_window_seconds": 5,
            "mention_window_limit": 10, "actions_json": "{}",
            "punishment_escalation": "[]", "quarantine_role_id": None,
        }
        await self._persist_settings(
            ctx, defaults, "AutoMod Settings Reset",
            "AutoMod is disabled; thresholds, exemptions, lists, and action overrides were reset. Custom rules and incident history were preserved.",
        )

    @settings_group.command(name="test", description="Safely simulate AutoMod detection against sample content.")
    @app_commands.describe(message="Text to test. No messages will be deleted and nobody will be punished.")
    @app_commands.default_permissions(administrator=True)
    async def automod_test_slash(self, interaction: discord.Interaction, message: str) -> None:
        await self._execute_test(UnifiedContext.from_interaction(interaction), message)

    @commands.command(name="automodtest", help="Safely test sample text against AutoMod rules.")
    @commands.has_permissions(administrator=True)
    async def automod_test_prefix(self, ctx: commands.Context, *, message: str) -> None:
        await self._execute_test(UnifiedContext.from_prefix(ctx), message)

    async def _execute_test(self, ctx: UnifiedContext, message: str) -> None:
        service = await self._require_runtime(ctx)
        if service is None or ctx.guild is None:
            return
        try:
            hits = await service.evaluate_message(ctx.guild.id, message)
        except Exception as exc:
            logger.exception("AutoMod dry-run failed for guild %s.", ctx.guild.id)
            await ctx.send_error("AutoMod Test Failed", f"Could not evaluate sample content ({type(exc).__name__}).")
            return
        if not hits:
            await ctx.send_info("AutoMod Test", "No content-based rules matched. Rate-window rules require real message history.")
            return
        details = "\n".join(f"• `{hit['rule']}` → `{hit['action']}` ({hit['reason']})" for hit in hits[:10])
        await ctx.send_info("AutoMod Safe Simulation", details + "\n\nNo Discord action was attempted.")

    @settings_group.command(name="action", description="Set the enforcement action for a detector.")
    @app_commands.describe(rule="Detection module", action="Action to execute after a match.")
    @app_commands.default_permissions(administrator=True)
    async def automod_action_slash(
        self,
        interaction: discord.Interaction,
        rule: Literal["bad_words", "invites", "links", "blocked_domain", "caps", "emoji", "mentions", "flood", "repeat", "phishing", "attachment", "sticker", "zalgo", "message_length"],
        action: Literal["delete", "warn", "timeout", "kick", "ban", "quarantine", "dm"],
    ) -> None:
        await self._execute_action(UnifiedContext.from_interaction(interaction), rule, action)

    @settings_group.command(name="limit", description="Set a detector threshold and optional time window.")
    @app_commands.default_permissions(administrator=True)
    async def automod_limit_slash(
        self,
        interaction: discord.Interaction,
        rule: Literal["spam", "flood", "repeat", "mentions", "emoji", "caps", "length"],
        limit: app_commands.Range[int, 0, 4000],
        seconds: Optional[app_commands.Range[int, 1, 300]] = None,
    ) -> None:
        await self._execute_limit(UnifiedContext.from_interaction(interaction), rule, limit, seconds)

    @settings_group.command(name="cooldown", description="Set the per-user flood window in seconds.")
    @app_commands.default_permissions(administrator=True)
    async def automod_cooldown_slash(self, interaction: discord.Interaction, seconds: app_commands.Range[int, 1, 60]) -> None:
        await self._persist_settings(
            UnifiedContext.from_interaction(interaction),
            {"flood_interval_seconds": seconds},
            "AutoMod Cooldown Saved",
            f"Message flood window set to {seconds} second(s).",
        )

    @settings_group.command(name="spam", description="Configure repeated and rapid-message protection.")
    @app_commands.default_permissions(administrator=True)
    async def automod_spam_slash(
        self, interaction: discord.Interaction, enabled: bool,
        messages: app_commands.Range[int, 2, 30] = 5,
        seconds: app_commands.Range[int, 1, 60] = 5,
    ) -> None:
        await self._execute_module_config(UnifiedContext.from_interaction(interaction), "spam", enabled, messages=messages, seconds=seconds)

    @settings_group.command(name="mentions", description="Configure per-message and rolling mention protection.")
    @app_commands.default_permissions(administrator=True)
    async def automod_mentions_slash(
        self, interaction: discord.Interaction, enabled: bool,
        limit: app_commands.Range[int, 1, 20] = 5,
        window: app_commands.Range[int, 1, 300] = 5,
        window_limit: app_commands.Range[int, 1, 100] = 10,
    ) -> None:
        await self._execute_module_config(
            UnifiedContext.from_interaction(interaction), "mentions", enabled,
            limit=limit, window=window, window_limit=window_limit,
        )

    @settings_group.command(name="links", description="Configure external-link filtering.")
    @app_commands.default_permissions(administrator=True)
    async def automod_links_slash(self, interaction: discord.Interaction, enabled: bool) -> None:
        await self._execute_module_config(UnifiedContext.from_interaction(interaction), "links", enabled)

    @settings_group.command(name="words", description="Toggle blocked-word filtering or add/remove a blocked phrase.")
    @app_commands.default_permissions(administrator=True)
    async def automod_words_slash(
        self, interaction: discord.Interaction, enabled: bool,
        operation: Optional[Literal["add", "remove"]] = None, word: Optional[str] = None,
    ) -> None:
        await self._execute_module_config(
            UnifiedContext.from_interaction(interaction), "words", enabled, operation=operation, word=word,
        )

    @settings_group.command(name="caps", description="Configure excessive-caps protection.")
    @app_commands.default_permissions(administrator=True)
    async def automod_caps_slash(
        self, interaction: discord.Interaction, enabled: bool,
        percentage: app_commands.Range[int, 50, 100] = 70,
        min_chars: app_commands.Range[int, 3, 500] = 10,
    ) -> None:
        await self._execute_module_config(
            UnifiedContext.from_interaction(interaction), "caps", enabled,
            percentage=percentage, min_chars=min_chars,
        )

    @settings_group.command(name="emoji", description="Configure emoji-spam protection.")
    @app_commands.default_permissions(administrator=True)
    async def automod_emoji_slash(
        self, interaction: discord.Interaction, enabled: bool,
        limit: app_commands.Range[int, 1, 50] = 8,
    ) -> None:
        await self._execute_module_config(UnifiedContext.from_interaction(interaction), "emoji", enabled, limit=limit)

    @settings_group.command(name="flood", description="Configure rapid-message flood protection.")
    @app_commands.default_permissions(administrator=True)
    async def automod_flood_slash(
        self, interaction: discord.Interaction, enabled: bool,
        messages: app_commands.Range[int, 2, 30] = 5,
        seconds: app_commands.Range[int, 1, 60] = 1,
    ) -> None:
        await self._execute_module_config(UnifiedContext.from_interaction(interaction), "flood", enabled, messages=messages, seconds=seconds)

    @settings_group.command(name="domain", description="Add, remove, or list blocked URL domains.")
    @app_commands.default_permissions(administrator=True)
    async def automod_domain_slash(
        self, interaction: discord.Interaction,
        operation: Literal["add", "remove", "list"], domain: Optional[str] = None,
    ) -> None:
        await self._execute_blocked_domain(UnifiedContext.from_interaction(interaction), operation, domain)

    @settings_group.command(name="raid", description="Configure the existing SecurityService join-rate detector.")
    @app_commands.default_permissions(administrator=True)
    async def automod_raid_slash(
        self, interaction: discord.Interaction, enabled: bool,
        joins: app_commands.Range[int, 2, 100] = 5,
        seconds: app_commands.Range[int, 1, 300] = 10,
    ) -> None:
        await self._execute_raid(UnifiedContext.from_interaction(interaction), enabled, joins, seconds)

    @settings_group.command(name="quarantine-role", description="Set the role used by AutoMod quarantine actions.")
    @app_commands.default_permissions(administrator=True)
    async def automod_quarantine_role_slash(self, interaction: discord.Interaction, role: discord.Role) -> None:
        await self._persist_settings(
            UnifiedContext.from_interaction(interaction),
            {"quarantine_role_id": role.id},
            "Quarantine Role Saved",
            f"{role.mention} will be assigned for configured quarantine actions.",
        )

    @settings_group.command(name="escalation", description="Add a timeout escalation step after a violation count.")
    @app_commands.default_permissions(administrator=True)
    async def automod_escalation_slash(
        self, interaction: discord.Interaction,
        threshold: app_commands.Range[int, 2, 50],
        duration_minutes: app_commands.Range[int, 1, 40320],
    ) -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        if not ctx.guild:
            await ctx.send_error("Server Only", "This command can only be used in a server.")
            return
        try:
            settings = await _ensure_settings(self.bot, ctx.guild.id)
            policy = json.loads(settings.get("punishment_escalation", "[]") or "[]")
            if not isinstance(policy, list):
                raise ValueError("punishment_escalation must be a list")
            policy = [step for step in policy if int(step.get("threshold", 0)) != threshold]
            policy.append({"threshold": threshold, "action": "timeout", "duration_seconds": duration_minutes * 60})
            policy.sort(key=lambda step: int(step["threshold"]))
        except Exception as exc:
            await ctx.send_error("Escalation Read Failed", f"Could not update escalation policy ({type(exc).__name__}).")
            return
        await self._persist_settings(
            ctx, {"punishment_escalation": json.dumps(policy)},
            "Escalation Saved", f"Violation #{threshold} and later matching steps will timeout for {duration_minutes} minute(s).",
        )

    @settings_group.command(name="exempt", description="Add or remove an exempt role or channel.")
    @app_commands.default_permissions(administrator=True)
    async def automod_exempt_slash(
        self, interaction: discord.Interaction,
        operation: Literal["add", "remove"],
        role: Optional[discord.Role] = None,
        channel: Optional[discord.TextChannel] = None,
    ) -> None:
        if (role is None) == (channel is None):
            await UnifiedContext.from_interaction(interaction).send_error(
                "Choose One Target", "Provide exactly one role or channel."
            )
            return
        target = f"<@&{role.id}>" if role is not None else f"<#{channel.id}>"
        await self._execute_automodexempt(UnifiedContext.from_interaction(interaction), operation, target)

    @settings_group.command(name="whitelist", description="Manage AutoMod exemptions for a role or channel.")
    @app_commands.default_permissions(administrator=True)
    async def automod_whitelist_slash(
        self, interaction: discord.Interaction,
        operation: Literal["add", "remove"],
        role: Optional[discord.Role] = None,
        channel: Optional[discord.TextChannel] = None,
    ) -> None:
        if (role is None) == (channel is None):
            await UnifiedContext.from_interaction(interaction).send_error(
                "Choose One Target", "Provide exactly one role or channel."
            )
            return
        target = f"<@&{role.id}>" if role is not None else f"<#{channel.id}>"
        await self._execute_automodexempt(UnifiedContext.from_interaction(interaction), operation, target)

    @settings_group.command(name="incidents", description="Show stored AutoMod action results.")
    @app_commands.default_permissions(administrator=True)
    async def automod_incidents_slash(self, interaction: discord.Interaction, limit: app_commands.Range[int, 1, 25] = 10) -> None:
        await self._execute_incidents(UnifiedContext.from_interaction(interaction), limit)

    @settings_group.command(name="clear", description="Clear AutoMod violation history after confirmation.")
    @app_commands.default_permissions(administrator=True)
    async def automod_clear_slash(self, interaction: discord.Interaction, confirm: bool = False) -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        if not confirm:
            await ctx.send_info("Confirmation Required", "No changes made. Set `confirm` to true to delete this server's AutoMod incident history.")
            return
        if not ctx.guild:
            await ctx.send_error("Server Only", "This command can only be used in a server.")
            return
        try:
            await self.bot.db.execute("DELETE FROM automod_violations WHERE guild_id=?", (ctx.guild.id,))
        except Exception as exc:
            await ctx.send_error("AutoMod Clear Failed", f"Could not clear incident history ({type(exc).__name__}).")
            return
        await ctx.send_success("AutoMod History Cleared", "Stored AutoMod incidents for this server were deleted.")

    async def _execute_incidents(self, ctx: UnifiedContext, limit: int) -> None:
        if not ctx.guild:
            await ctx.send_error("Server Only", "This command can only be used in a server.")
            return
        try:
            rows = await self.bot.db.fetchall(
                "SELECT user_id, rule_type, action_taken, action_success, action_error, timestamp "
                "FROM automod_violations WHERE guild_id=? ORDER BY timestamp DESC LIMIT ?",
                (ctx.guild.id, limit),
            )
        except Exception as exc:
            await ctx.send_error("AutoMod Incidents Unavailable", f"Could not read incident history ({type(exc).__name__}).")
            return
        if not rows:
            await ctx.send_info("AutoMod Incidents", "No stored incidents for this server.")
            return
        details = "\n".join(
            f"• <@{row['user_id']}> `{row['rule_type']}` → `{row['action_taken']}` "
            f"({'success' if row['action_success'] else 'failed'}{': ' + row['action_error'] if row['action_error'] else ''})"
            for row in rows
        )
        await ctx.send_info("AutoMod Incident Results", details)

# ── setup ─────────────────────────────────────────────────────────────────────


async def setup(bot: "DeathBot") -> None:
    await bot.add_cog(AutoMod(bot))
