"""KROVEX UNO — Interactive 2-6 Player Card Game Cog."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import discord
from discord.ext import commands

from bot.services.uno_engine import UnoEngineService, UnoError

if TYPE_CHECKING:
    from bot.core.bot import DeathBot


class UnoCog(commands.Cog, name="uno"):
    """KROVEX UNO multiplayer card game commands."""

    def __init__(self, bot: "DeathBot") -> None:
        self.bot = bot
        self.engine = UnoEngineService(Path("db/uno.sqlite"))

    @commands.hybrid_group(name="uno", invoke_without_command=True)
    async def uno_group(self, ctx: commands.Context) -> None:
        await ctx.send("🃏 Use `/uno create`, `/uno join <session_id>`, `/uno hand <session_id>`, or `/uno rules`.")

    @uno_group.command(name="create", description="Create a new KROVEX UNO lobby (2-6 players).")
    async def uno_create(self, ctx: commands.Context) -> None:
        gid = str(ctx.guild.id) if ctx.guild else "dm"
        st = self.engine.create_lobby(gid, ctx.author.id)
        embed = discord.Embed(
            title="🃏 KROVEX UNO — GAME LOBBY",
            description=f"**Host:** {ctx.author.mention}\n**Session ID:** `{st['session_id']}`\n**Players:** `1/6` (Min 2 to start)",
            color=discord.Color.purple(),
        )
        await ctx.send(embed=embed)

    @uno_group.command(name="join", description="Join an open KROVEX UNO lobby.")
    async def uno_join(self, ctx: commands.Context, session_id: str) -> None:
        gid = str(ctx.guild.id) if ctx.guild else "dm"
        try:
            st = self.engine.join_lobby(gid, session_id, ctx.author.id)
            await ctx.send(f"✅ {ctx.author.mention} joined `{session_id}` (`{len(st['players'])}/6`).")
        except UnoError as exc:
            await ctx.send(f"❌ {exc}", ephemeral=True)

    @uno_group.command(name="hand", description="View your private UNO hand.")
    async def uno_hand(self, ctx: commands.Context, session_id: str) -> None:
        gid = str(ctx.guild.id) if ctx.guild else "dm"
        try:
            st = self.engine.get_session(gid, session_id)
            hand = st["hands"].get(str(ctx.author.id), [])
            cards_str = ", ".join(f"`{c['color']} {c['value']}`" for c in hand) or "No cards"
            await ctx.send(f"🃏 **Your Private Hand ({len(hand)}):**\n{cards_str}", ephemeral=True)
        except UnoError as exc:
            await ctx.send(f"❌ {exc}", ephemeral=True)

    @uno_group.command(name="rules", description="Display KROVEX UNO rules.")
    async def uno_rules(self, ctx: commands.Context) -> None:
        await ctx.send("🃏 **KROVEX UNO Rules:** 2–6 players, 7 cards each. Match color or value, declare UNO at 1 card, first to 0 cards wins!")


async def setup(bot: "DeathBot") -> None:
    await bot.add_cog(UnoCog(bot))
