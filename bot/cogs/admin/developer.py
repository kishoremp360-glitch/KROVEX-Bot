"""Phase 7 Developer Platform & Owner Module Controls (/dev and /owner)."""
from __future__ import annotations

from typing import TYPE_CHECKING, Optional

import discord
from discord import app_commands
from discord.ext import commands

from bot.core.checks import is_bot_owner
from bot.core.context import UnifiedContext
from bot.utils.embeds import EmbedBuilder

if TYPE_CHECKING:
    from bot.core.bot import DeathBot

BRAND_PURPLE = 0x8B5CF6
CYAN_COLOR = 0x22D3EE
SUCCESS_COLOR = 0x22C55E
WARNING_COLOR = 0xF59E0B


class DevPlatformCog(commands.GroupCog, group_name="dev", group_description="Built-in module registry, integrations, and API diagnostics"):
    """Read-only developer diagnostics and allowlisted module registry inspection."""

    def __init__(self, bot: "DeathBot") -> None:
        super().__init__()
        self.bot = bot

    @app_commands.command(name="modules", description="List all allowlisted built-in KROVEX modules.")
    async def dev_modules(self, interaction: discord.Interaction) -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        await ctx.defer(ephemeral=True)
        registry = getattr(self.bot, "module_registry", None)
        if not registry:
            await ctx.send_error("Unavailable", "Module registry is unavailable.")
            return
        lines = [
            f"{'🟢' if m.enabled else '🔴'} **{m.name}** (`v{m.version}`) — {m.description}"
            for m in registry.list_modules()
        ]
        await ctx.reply(
            embed=EmbedBuilder.base(
                title="🧩 KROVEX Built-In Module Registry",
                description="\n".join(lines)[:3800],
                color=BRAND_PURPLE,
            )
        )

    @app_commands.command(name="module-info", description="Inspect dependencies and permissions for a built-in module.")
    @app_commands.describe(name="Module name (e.g. logging, security, soul_ai)")
    async def dev_module_info(self, interaction: discord.Interaction, name: str) -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        await ctx.defer(ephemeral=True)
        registry = getattr(self.bot, "module_registry", None)
        mod = registry.get(name.strip().lower()) if registry else None
        if not mod:
            await ctx.send_error("Not Found", f"Unknown built-in module `{name}`.")
            return
        ok_deps, dep_err = registry.validate_dependencies(mod.name)
        await ctx.reply(
            embed=EmbedBuilder.base(
                title=f"📦 Module • {mod.name} (v{mod.version})",
                description=(
                    f"**Description:** {mod.description}\n"
                    f"**Enabled:** `{mod.enabled}` | **Health:** `{mod.health_status}`\n"
                    f"**Dependencies:** {', '.join(f'`{d}`' for d in mod.dependencies) or 'None'}\n"
                    f"**Dependency Check:** {'🟢 OK' if ok_deps else f'🔴 {dep_err}'}\n"
                    f"**Required Permissions:** {', '.join(f'`{p}`' for p in mod.required_permissions) or 'None'}"
                ),
                color=CYAN_COLOR,
            )
        )

    @app_commands.command(name="module-health", description="Validate module dependencies, EventBus, and background tasks.")
    async def dev_module_health(self, interaction: discord.Interaction) -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        await ctx.defer(ephemeral=True)
        registry = getattr(self.bot, "module_registry", None)
        issues = []
        total = 0
        if registry:
            for mod in registry.list_modules():
                total += 1
                ok, err = registry.validate_dependencies(mod.name)
                if not ok:
                    issues.append(f"• `{mod.name}`: {err}")
        bus = getattr(self.bot, "event_bus", None)
        bus_metrics = bus.get_metrics() if bus and hasattr(bus, "get_metrics") else {}
        tasks = getattr(self.bot, "task_registry", None)
        task_count = len(tasks.list_tasks()) if tasks and hasattr(tasks, "list_tasks") else 0
        await ctx.reply(
            embed=EmbedBuilder.base(
                title="🩺 Module & Runtime Health",
                description=(
                    f"**Registered Modules:** `{total}` | **Dependency Issues:** `{len(issues)}`\n"
                    f"**EventBus:** emitted=`{bus_metrics.get('emitted', 0)}`, errors=`{bus_metrics.get('errors', 0)}`\n"
                    f"**Tracked Tasks:** `{task_count}`\n\n"
                    + ("\n".join(issues[:10]) if issues else "All module dependency checks passed ✅")
                ),
                color=SUCCESS_COLOR if not issues else WARNING_COLOR,
            )
        )

    @app_commands.command(name="integrations", description="Inspect connected KROVEX subsystems and providers.")
    async def dev_integrations(self, interaction: discord.Interaction) -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        await ctx.defer(ephemeral=True)
        db = getattr(self.bot, "db_manager", None)
        db_ok = bool(db and getattr(db, "is_connected", False))
        soul_ok = getattr(self.bot, "soul_provider", None) is not None
        music_ok = getattr(self.bot, "music_service", None) is not None
        wf_ok = getattr(self.bot, "workflow_engine", None) is not None
        await ctx.reply(
            embed=EmbedBuilder.base(
                title="🔌 KROVEX Platform Integrations",
                description=(
                    f"• **SQLite WAL Database:** {'🟢 Connected' if db_ok else '🔴 Disconnected'}\n"
                    f"• **SOUL Gemini Provider:** {'🟢 Active' if soul_ok else '🟡 Offline/Fallback'}\n"
                    f"• **Music V2 Service:** {'🟢 Active' if music_ok else '🟡 Standby'}\n"
                    f"• **Workflow Engine:** {'🟢 Active' if wf_ok else '🔴 Inactive'}"
                ),
                color=CYAN_COLOR,
            )
        )

    @app_commands.command(name="api-status", description="View Discord gateway latency and platform API status.")
    async def dev_api_status(self, interaction: discord.Interaction) -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        await ctx.defer(ephemeral=True)
        latency_ms = round(float(getattr(self.bot, "latency", 0.0) or 0.0) * 1000, 1)
        guilds = len(getattr(self.bot, "guilds", []) or [])
        await ctx.reply(
            embed=EmbedBuilder.base(
                title="📡 KROVEX API & Gateway Status",
                description=(
                    f"**Gateway Latency:** `{latency_ms} ms`\n"
                    f"**Connected Guilds:** `{guilds}`\n"
                    f"**Security Mode:** `Allowlisted Modules Only (No Dynamic Code Execution)`"
                ),
                color=SUCCESS_COLOR if latency_ms < 250 else WARNING_COLOR,
            )
        )


class OwnerModuleCog(commands.GroupCog, group_name="owner", group_description="Bot owner allowlisted module lifecycle controls"):
    """Owner-only controls for enabling/disabling allowlisted modules."""

    def __init__(self, bot: "DeathBot") -> None:
        super().__init__()
        self.bot = bot

    @app_commands.command(name="module", description="Enable or disable an allowlisted KROVEX module (Bot Owner only).")
    @app_commands.describe(action="enable or disable", module_name="Built-in module name")
    @app_commands.choices(
        action=[
            app_commands.Choice(name="enable", value="enable"),
            app_commands.Choice(name="disable", value="disable"),
        ]
    )
    async def owner_module(
        self,
        interaction: discord.Interaction,
        action: str,
        module_name: str,
    ) -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        await ctx.defer(ephemeral=True)
        if not is_bot_owner(ctx.author.id):
            await ctx.send_error("Owner Only", "Only the KROVEX bot owner can modify module states.")
            return
        registry = getattr(self.bot, "module_registry", None)
        if not registry:
            await ctx.send_error("Unavailable", "Module registry is unavailable.")
            return
        target = module_name.strip().lower()
        if target == "core" and action == "disable":
            await ctx.send_error("Protected Module", "The `core` module cannot be disabled.")
            return
        ok, msg = await registry.set_enabled(target, action == "enable")
        if ok:
            await ctx.send_success("Module Updated", msg)
        else:
            await ctx.send_error("Module Update Failed", msg)


async def setup(bot: "DeathBot") -> None:
    await bot.add_cog(DevPlatformCog(bot))
    await bot.add_cog(OwnerModuleCog(bot))
