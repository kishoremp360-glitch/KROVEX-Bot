"""Server Intelligence & Governance Cog (/server) for KROVEX Phase 2."""
from __future__ import annotations

import json
from typing import TYPE_CHECKING, Optional

import discord
from discord import app_commands
from discord.ext import commands

from bot.core.context import UnifiedContext
from bot.services.server_intelligence import (
    audit_guild_permissions,
    capture_guild_structure_snapshot,
    compute_server_health,
    diff_guild_structure,
    validate_blueprint_payload,
)
from bot.utils.embeds import EmbedBuilder

if TYPE_CHECKING:
    from bot.core.bot import DeathBot

BRAND_COLOR = 0x8B5CF6


class ServerIntelligenceCog(commands.GroupCog, group_name="server", group_description="Server blueprints, permission audit, diff, and health"):
    """Server intelligence, blueprint snapshots, permission auditing, and diagnostics."""

    def __init__(self, bot: "DeathBot") -> None:
        super().__init__()
        self.bot = bot

    @app_commands.command(name="overview", description="View server intelligence, modules, and protection overview.")
    @app_commands.default_permissions(administrator=True)
    async def server_overview(self, interaction: discord.Interaction) -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        await ctx.defer(ephemeral=True)
        if not ctx.guild:
            return
        health = await compute_server_health(self.bot, ctx.guild)
        embed = EmbedBuilder.base(
            title=f"🧠 Server Intelligence • {ctx.guild.name}",
            description=(
                f"**Members:** {ctx.guild.member_count or 0}\n"
                f"**Roles:** {len(ctx.guild.roles)} | **Channels:** {len(ctx.guild.channels)}\n"
                f"**Permission Security Score:** `{health['permission_score']}/100`\n"
                f"**Logging Destinations:** `{health['logging_destinations']}/{health['logging_total']}`\n"
                f"**Anti-Nuke:** {'🟢 ON' if health['anti_nuke'] else '🔴 OFF'} | **Anti-Raid:** {'🟢 ON' if health['anti_raid'] else '🔴 OFF'}"
            ),
            color=BRAND_COLOR,
        )
        await ctx.reply(embed=embed)

    @app_commands.command(name="blueprint", description="Create, view, export, validate, or diff server blueprints.")
    @app_commands.describe(
        action="Choose create, view, export, validate, or diff",
        blueprint_json="Optional blueprint JSON (for validate)",
    )
    @app_commands.choices(
        action=[
            app_commands.Choice(name="create — Save new blueprint snapshot", value="create"),
            app_commands.Choice(name="view — View latest blueprint summary", value="view"),
            app_commands.Choice(name="export — Export blueprint as JSON file", value="export"),
            app_commands.Choice(name="validate — Validate a blueprint JSON", value="validate"),
            app_commands.Choice(name="diff — Diff live server vs latest blueprint", value="diff"),
        ]
    )
    @app_commands.default_permissions(administrator=True)
    async def server_blueprint(
        self,
        interaction: discord.Interaction,
        action: str = "view",
        blueprint_json: Optional[str] = None,
    ) -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        await ctx.defer(ephemeral=True)
        if not ctx.guild:
            return
        db = getattr(self.bot, "db_manager", None) or getattr(self.bot, "db", None)
        mode = action.lower()

        if mode == "validate":
            if not blueprint_json:
                await ctx.send_error("Missing JSON", "Provide `blueprint_json` to validate.")
                return
            ok, msg, _ = validate_blueprint_payload(blueprint_json)
            if ok:
                await ctx.send_success("Blueprint Valid", msg)
            else:
                await ctx.send_error("Blueprint Invalid", msg)
            return

        if mode == "create":
            snap = capture_guild_structure_snapshot(ctx.guild)
            if db is not None:
                await db.execute(
                    "INSERT INTO guild_structure_snapshots (guild_id, created_by, snapshot_json, sha256) VALUES (?, ?, ?, ?)",
                    (ctx.guild.id, ctx.author.id, json.dumps(snap), snap["sha256"]),
                )
            await ctx.send_success(
                "Blueprint Created",
                f"Captured **{len(snap['roles'])}** roles and **{len(snap['channels'])}** channels.\nSHA-256: `{snap['sha256'][:16]}...`",
            )
            return

        if db is None:
            await ctx.send_error("Database Unavailable", "SQLite manager is unavailable.")
            return
        row = await db.fetchone(
            "SELECT id, sha256, created_at, snapshot_json FROM guild_structure_snapshots WHERE guild_id = ? ORDER BY id DESC LIMIT 1",
            (ctx.guild.id,),
        )
        if not row:
            await ctx.send_error("No Blueprint", "Run `/server blueprint create` first.")
            return

        snap_data = json.loads(row["snapshot_json"])
        if mode == "export":
            import io
            payload = json.dumps(
                {
                    "format": "krovex-server-template-v1",
                    "guild_id": str(ctx.guild.id),
                    "sha256": row["sha256"],
                    "structure": snap_data,
                },
                indent=2,
            )
            file = discord.File(io.BytesIO(payload.encode("utf-8")), filename=f"krovex-blueprint-{ctx.guild.id}.json")
            await interaction.followup.send("📦 Exported server blueprint:", file=file, ephemeral=True)
            return

        if mode == "diff":
            diff = diff_guild_structure(ctx.guild, snap_data)
            await ctx.reply(
                embed=EmbedBuilder.base(
                    title="🔍 Blueprint Configuration Diff",
                    description=f"```json\n{json.dumps(diff, indent=2)[:3500]}\n```",
                    color=0x22D3EE,
                )
            )
            return

        await ctx.reply(
            embed=EmbedBuilder.base(
                title=f"📘 Latest Blueprint #{row['id']}",
                description=(
                    f"**SHA-256:** `{row['sha256']}`\n"
                    f"**Created:** `{row['created_at']}`\n"
                    f"**Roles:** {len(snap_data.get('roles', []))} | **Channels:** {len(snap_data.get('channels', []))}"
                ),
                color=BRAND_COLOR,
            )
        )

    @app_commands.command(name="audit", description="Run a server permission and sensitive-channel security audit.")
    @app_commands.default_permissions(administrator=True)
    async def server_audit(self, interaction: discord.Interaction) -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        await ctx.defer(ephemeral=True)
        if not ctx.guild:
            return
        report = audit_guild_permissions(ctx.guild)
        embed = EmbedBuilder.base(
            title=f"🛡️ Permission Audit • {ctx.guild.name}",
            description=f"**Security Score:** `{report['score']}/100`",
            color=0x22C55E if report["score"] >= 80 else 0xF59E0B,
        )
        embed.add_field(
            name="@everyone Dangerous Permissions",
            value=", ".join(report["everyone_risks"]) or "None ✅",
            inline=False,
        )
        embed.add_field(
            name=f"Privileged Roles ({len(report['risky_roles'])})",
            value="\n".join(f"• **{r['name']}**: {', '.join(r['permissions'][:4])}" for r in report["risky_roles"][:10]) or "None",
            inline=False,
        )
        embed.add_field(
            name="Public Sensitive Log Channels",
            value=", ".join(f"#{c}" for c in report["public_sensitive_channels"]) or "None ✅",
            inline=False,
        )
        await ctx.reply(embed=embed)

    @app_commands.command(name="permissions", description="Inspect role and channel permission risks.")
    @app_commands.default_permissions(administrator=True)
    async def server_permissions(self, interaction: discord.Interaction) -> None:
        await self.server_audit.callback(self, interaction)

    @app_commands.command(name="health", description="Inspect logging, security, and outbox health.")
    @app_commands.default_permissions(administrator=True)
    async def server_health(self, interaction: discord.Interaction) -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        await ctx.defer(ephemeral=True)
        if not ctx.guild:
            return
        h = await compute_server_health(self.bot, ctx.guild)
        await ctx.reply(
            embed=EmbedBuilder.base(
                title=f"💓 Server Health • {ctx.guild.name}",
                description=(
                    f"**Logging Destinations:** `{h['logging_destinations']}/{h['logging_total']}`\n"
                    f"**Outbox Pending:** `{h['outbox_pending']}` | **Dead-Lettered:** `{h['outbox_dead']}`\n"
                    f"**Permission Audit Score:** `{h['permission_score']}/100`\n"
                    f"**Anti-Nuke:** {'🟢 ON' if h['anti_nuke'] else '🔴 OFF'} | **Anti-Raid:** {'🟢 ON' if h['anti_raid'] else '🔴 OFF'}"
                ),
                color=0x22C55E if h["outbox_dead"] == 0 else 0xF59E0B,
            )
        )

    @app_commands.command(name="settings", description="View current guild configuration and setup shortcuts.")
    @app_commands.default_permissions(administrator=True)
    async def server_settings(self, interaction: discord.Interaction) -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        await ctx.defer(ephemeral=True)
        if not ctx.guild:
            return
        g_repo = getattr(self.bot, "guild_repo", None)
        l_repo = getattr(self.bot, "logging_repo", None)
        g_cfg = await g_repo.get_or_create(ctx.guild.id, ctx.guild.name) if g_repo else None
        l_cfg = await l_repo.get_settings(ctx.guild.id) if l_repo else {}
        prefix = getattr(g_cfg, "prefix", "!") if g_cfg else "!"
        await ctx.reply(
            embed=EmbedBuilder.base(
                title=f"⚙️ Server Settings • {ctx.guild.name}",
                description=(
                    f"**Prefix:** `{prefix}`\n"
                    f"**Logging Enabled:** `{bool(l_cfg.get('logging_enabled', 1))}`\n"
                    f"**Silent Log Notifications:** `{bool(l_cfg.get('silent_notifications', 0))}`\n\n"
                    "Use `/setup auto` (or `,autosetup`) to configure roles, security, welcome, and blueprints."
                ),
                color=BRAND_COLOR,
            )
        )


async def setup(bot: "DeathBot") -> None:
    await bot.add_cog(ServerIntelligenceCog(bot))
