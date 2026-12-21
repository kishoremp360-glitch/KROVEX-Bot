"""KROVEX ECHO — Server Memory Engine Cog."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

import discord
from discord.ext import commands

from bot.services.echo_memory import EchoMemoryError, EchoMemoryService

if TYPE_CHECKING:
    from bot.core.bot import DeathBot


class EchoCog(commands.Cog, name="echo"):
    """KROVEX ECHO Server Memory Engine commands."""

    def __init__(self, bot: "DeathBot") -> None:
        self.bot = bot
        self.service = EchoMemoryService(Path("db/echo_memory.sqlite"))

    @commands.hybrid_group(name="echo", invoke_without_command=True)
    async def echo_group(self, ctx: commands.Context) -> None:
        await ctx.send("🧠 Use `/echo remember|recall|timeline|compare|pattern|predict|forget|status|export`.")

    @echo_group.command(name="remember", description="Save a server memory event.")
    async def echo_remember(self, ctx: commands.Context, title: str, *, description: str) -> None:
        gid = str(ctx.guild.id) if ctx.guild else f"dm:{ctx.author.id}"
        res = self.service.remember(gid, title=title, description=description, actor_id=ctx.author.id)
        await ctx.send(f"🧠 **Memory Saved:** `{res['event_id']}` — {res['title']}")

    @echo_group.command(name="recall", description="Search server memories by keyword.")
    async def echo_recall(self, ctx: commands.Context, *, keyword: str) -> None:
        gid = str(ctx.guild.id) if ctx.guild else f"dm:{ctx.author.id}"
        hits = self.service.recall(gid, keyword=keyword, limit=5)
        if not hits:
            await ctx.send("🧠 No matching server memories found.")
            return
        lines = [f"• `{h['event_id']}` **{h['title']}** ({h['category']})" for h in hits]
        await ctx.send(embed=discord.Embed(title="🧠 ECHO Recall", description="\n".join(lines), color=discord.Color.purple()))

    @echo_group.command(name="timeline", description="View chronological server memory timeline.")
    async def echo_timeline(self, ctx: commands.Context, page: int = 1) -> None:
        gid = str(ctx.guild.id) if ctx.guild else f"dm:{ctx.author.id}"
        items = self.service.timeline(gid, page=max(1, page), page_size=10)
        desc = "\n".join(f"• `{i['created_at'][:19]}` **{i['title']}**" for i in items) or "No memories recorded."
        await ctx.send(embed=discord.Embed(title=f"📜 ECHO Timeline (Page {page})", description=desc, color=discord.Color.teal()))

    @echo_group.command(name="pattern", description="Detect recurring patterns in server memories.")
    async def echo_pattern(self, ctx: commands.Context) -> None:
        gid = str(ctx.guild.id) if ctx.guild else f"dm:{ctx.author.id}"
        findings = self.service.detect_patterns(gid)
        desc = "\n".join(f"• {f['finding']} (confidence: `{f['confidence']}`)" for f in findings) or "No recurring patterns detected yet."
        await ctx.send(embed=discord.Embed(title="🔍 ECHO Pattern Analysis", description=desc, color=discord.Color.purple()))

    @echo_group.command(name="status", description="View ECHO Server Memory status.")
    async def echo_status(self, ctx: commands.Context) -> None:
        gid = str(ctx.guild.id) if ctx.guild else f"dm:{ctx.author.id}"
        st = self.service.get_status(gid)
        await ctx.send(f"🧠 **ECHO Status:** `{st['status']}` | Stored memories: `{st['total_memories']}`")

    @echo_group.command(name="forget", description="Delete an eligible server memory (Admin only).")
    @commands.has_permissions(administrator=True)
    async def echo_forget(self, ctx: commands.Context, event_id: str) -> None:
        gid = str(ctx.guild.id) if ctx.guild else f"dm:{ctx.author.id}"
        try:
            ok = self.service.forget(gid, event_id)
            await ctx.send(f"🗑️ Deleted `{event_id}`." if ok else f"❌ Memory `{event_id}` not found.", ephemeral=True)
        except EchoMemoryError as exc:
            await ctx.send(f"❌ {exc}", ephemeral=True)

    @echo_group.command(name="export", description="Export server memories (Admin only).")
    @commands.has_permissions(administrator=True)
    async def echo_export(self, ctx: commands.Context) -> None:
        gid = str(ctx.guild.id) if ctx.guild else f"dm:{ctx.author.id}"
        items = self.service.recall(gid, keyword="", limit=50)
        await ctx.send(f"📦 Exported `{len(items)}` memory records for this server.", ephemeral=True)


async def setup(bot: "DeathBot") -> None:
    await bot.add_cog(EchoCog(bot))
