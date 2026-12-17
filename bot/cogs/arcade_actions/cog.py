"""KROVEX 50 Action Commands Expansion — Unified Discord Arcade & Action Platform."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import discord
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
    """Hosts all 50 KROVEX Action Commands backed by ActionEngineService."""

    def __init__(self, bot: "DeathBot") -> None:
        self.bot = bot
        self.engine = ActionEngineService(Path("db/action_engine.sqlite"))
        self._register_all_50_commands()

    def _register_all_50_commands(self) -> None:
        for action_name, meta in ACTION_CATALOG.items():
            def _make_cb(_name: str, _meta: dict):
                async def _cmd_callback(ctx: commands.Context) -> None:
                    gid = str(ctx.guild.id) if ctx.guild else "dm"
                    try:
                        sess = self.engine.create_session(gid, _name, ctx.author.id)
                    except ActionCooldownError as exc:
                        await ctx.send(f"⏳ {exc}", ephemeral=True)
                        return
                    embed = discord.Embed(
                        title=f"🎮 /{_name} — {_meta['category']}",
                        description=f"{_meta['desc']}\n\n**Session:** `{sess['session_id']}`\n**Host:** {ctx.author.mention}",
                        color=discord.Color.purple(),
                    )
                    view = ActionSessionView(self.engine, gid, sess["session_id"], ctx.author.id)
                    await ctx.send(embed=embed, view=view)
                return _cmd_callback

            cmd = commands.hybrid_command(name=action_name, description=meta["desc"])(_make_cb(action_name, meta))
            cmd.cog = self
            self.__cog_commands__ = (*self.__cog_commands__, cmd)


async def setup(bot: "DeathBot") -> None:
    await bot.add_cog(ArcadeActionsCog(bot))
