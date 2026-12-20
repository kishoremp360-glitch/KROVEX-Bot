"""KROVEX 50 Action Commands Expansion — Unified Discord Arcade & Action Platform.
Commands organized into subgroups by category (Interactive, Arcade, ServerEvent, Chaos, VirtualWorld, Party, Event).
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING
import asyncio

import discord
from discord import app_commands
from discord.ext import commands

from bot.services.action_engine import ACTION_CATALOG, ActionCooldownError, ActionEngineService
from bot.utils.ui_reliability import safe_respond

if TYPE_CHECKING:
    from bot.core.bot import DeathBot


class ActionSessionView(discord.ui.View):
    """Interactive Play / Complete / Cancel view for an Action Engine session."""

    def __init__(self, engine: ActionEngineService, guild_id: str, session_id: str, host_id: int) -> None:
        super().__init__(timeout=120)
        self.engine = engine
        self.guild_id = guild_id
        self.session_id = session_id
        self.host_id = host_id

    @discord.ui.button(label="Play / Complete", style=discord.ButtonStyle.success, emoji="🎮")
    async def play_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        res = self.engine.complete_session(self.guild_id, self.session_id, winner_id=interaction.user.id, points=15)
        await safe_respond(interaction, f"✅ Session `{self.session_id}` completed! Reward granted: `{res['reward_granted']}`", ephemeral=True)

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.danger, emoji="✖️")
    async def cancel_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if interaction.user.id != self.host_id:
            await safe_respond(interaction, "❌ Only the session host can cancel.", ephemeral=True)
            return
        self.stop()
        await safe_respond(interaction, f"🛑 Session `{self.session_id}` cancelled.", ephemeral=True)


class ArcadeActionsCog(commands.Cog, name="arcade_actions"):
    """Hosts all 50 KROVEX Action Commands backed by ActionEngineService, organized by category."""

    def __init__(self, bot: "DeathBot") -> None:
        self.bot = bot
        self.engine = ActionEngineService(Path("db/action_engine.sqlite"))
        self._subgroups: dict[str, app_commands.Group] = {}
        self._register_prefix_commands()

    def _register_prefix_commands(self) -> None:
        """Backward-compat: keep prefix commands registered (PR8 moved to /game subgroups)."""
        for action_name, meta in ACTION_CATALOG.items():
            async def _prefix_cb(self, ctx: commands.Context, _name=action_name, _meta=meta):
                gid = str(ctx.guild.id) if ctx.guild else "dm"
                try:
                    sess = self.engine.create_session(gid, _name, ctx.author.id)
                except ActionCooldownError as exc:
                    await ctx.send(f"Cooldown: {exc}")
                    return
                embed = discord.Embed(
                    title=f"Action: {_name}",
                    description=f"{_meta['desc']}\nSession: {sess['session_id']}",
                    color=discord.Color.purple(),
                )
                await ctx.send(embed=embed)
            _prefix_cb.__name__ = f"prefix_{action_name}"
            cmd = commands.command(name=action_name, help=meta.get("desc", action_name))(_prefix_cb)
            cmd.cog = self
            self.__cog_commands__ = self.__cog_commands__ + (cmd,)

    async def cog_load(self) -> None:
        """Register subgroups to the existing /game group from minigames cog."""
        # Defer registration until minigames cog is loaded
        async def _deferred_register() -> None:
            # Wait a bit for minigames cog to load
            await asyncio.sleep(0.5)
            
            # Find the existing /game group from the minigames cog
            game_group = self.bot.tree.get_command("game")
            if not game_group:
                logger.warning("/game group from minigames cog not found, retrying...")
                await asyncio.sleep(1.0)
                game_group = self.bot.tree.get_command("game")
                if not game_group:
                    logger.error("Expected /game group from minigames cog not found after retry")
                    return

            # Create subgroups
            self._subgroups = {
                "interactive": app_commands.Group(name="interactive", description="Interactive member actions"),
                "arcade": app_commands.Group(name="arcade", description="Arcade & competitive games"),
                "serverevent": app_commands.Group(name="serverevent", description="Server-wide action events"),
                "chaos": app_commands.Group(name="chaos", description="Chaos & random interactions"),
                "virtualworld": app_commands.Group(name="virtualworld", description="Virtual world & pet actions"),
                "party": app_commands.Group(name="party", description="Social & party actions"),
                "event": app_commands.Group(name="event", description="Event management & launcher"),
            }

            # Add subgroups to the existing /game group
            for subgroup in self._subgroups.values():
                game_group.add_command(subgroup)

            # Now register all commands
            self._register_all_commands()

        # Schedule deferred registration
        asyncio.create_task(_deferred_register())

    def _register_all_commands(self) -> None:
        # Map category to subgroup
        category_to_group = {
            "Interactive": "interactive",
            "Arcade": "arcade",
            "ServerEvent": "serverevent",
            "Chaos": "chaos",
            "VirtualWorld": "virtualworld",
            "Party": "party",
            "Event": "event",
        }

        for action_name, meta in ACTION_CATALOG.items():
            category = meta.get("category", "Other")
            group_attr = category_to_group.get(category, "interactive")
            group = self._subgroups[group_attr]

            def _make_cb(_name: str, _meta: dict):
                async def _cmd_callback(interaction: discord.Interaction) -> None:
                    gid = str(interaction.guild.id) if interaction.guild else "dm"
                    try:
                        sess = self.engine.create_session(gid, _name, interaction.user.id)
                    except ActionCooldownError as exc:
                        await interaction.response.send_message(f"⏳ {exc}", ephemeral=True)
                        return
                    embed = discord.Embed(
                        title=f"🎮 /game {group_attr} {_name} — {_meta['category']}",
                        description=f"{_meta['desc']}\n\n**Session:** `{sess['session_id']}`\n**Host:** {interaction.user.mention}",
                        color=discord.Color.purple(),
                    )
                    view = ActionSessionView(self.engine, gid, sess["session_id"], interaction.user.id)
                    await interaction.response.send_message(embed=embed, view=view, ephemeral=False)
                return _cmd_callback

            # Register as slash subcommand under the appropriate group
            cmd = app_commands.Command(
                name=action_name,
                description=meta["desc"],
                callback=_make_cb(action_name, meta),
            )
            group.add_command(cmd)


async def setup(bot: "DeathBot") -> None:
    await bot.add_cog(ArcadeActionsCog(bot))
