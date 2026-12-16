from __future__ import annotations

import discord
from discord.ext import commands

from bot.services.ai.memory_brain import MemoryBrain


class MemoryKnowledgeCog(commands.Cog, name="MemoryKnowledge"):
    """KROVEX AI Memory & Knowledge Base commands."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    def _brain(self) -> MemoryBrain:
        b = getattr(self.bot, "_memory_brain", None)
        if b is None:
            b = MemoryBrain(getattr(self.bot, "db", None))
            self.bot._memory_brain = b  # type: ignore[attr-defined]
        return b

    @commands.hybrid_group(name="memory", description="Search, view, or clear your KROVEX AI memories.")
    async def memory(self, ctx: commands.Context) -> None:
        if ctx.invoked_subcommand is None:
            await ctx.send("Use `/memory search <query>`, `/memory view`, or `/memory clear`.", ephemeral=True)

    @memory.command(name="search", description="Search permitted AI memories for this server.")
    async def memory_search(self, ctx: commands.Context, query: str) -> None:
        if ctx.guild is None:
            return
        rows = await self._brain().search_memories(str(ctx.guild.id), query, user_id=str(ctx.author.id))
        if not rows:
            await ctx.send("No matching memories found.", ephemeral=True)
            return
        lines = [f"• `[{r['category']}]` {r['content'][:120]}" for r in rows[:8]]
        await ctx.send("**Memories:**\n" + "\n".join(lines), ephemeral=True)

    @memory.command(name="view", description="View your recent AI memories in this server.")
    async def memory_view(self, ctx: commands.Context) -> None:
        if ctx.guild is None:
            return
        rows = await self._brain().search_memories(str(ctx.guild.id), "", user_id=str(ctx.author.id))
        if not rows:
            await ctx.send("No memories stored for you in this server.", ephemeral=True)
            return
        lines = [f"• `{r['id']}` `[{r['category']}]` {r['content'][:100]}" for r in rows[:8]]
        await ctx.send("**Your Stored Memories:**\n" + "\n".join(lines), ephemeral=True)

    @memory.command(name="clear", description="Clear your personal AI memories in this server.")
    async def memory_clear(self, ctx: commands.Context) -> None:
        if ctx.guild is None:
            return
        await self._brain().clear_user_memories(str(ctx.guild.id), str(ctx.author.id))
        await ctx.send("✅ Your personal AI memories in this server have been cleared.", ephemeral=True)

    @commands.hybrid_group(name="knowledge", description="Search or manage trusted server documentation.")
    async def knowledge(self, ctx: commands.Context) -> None:
        if ctx.invoked_subcommand is None:
            await ctx.send("Use `/knowledge search <query>`, `/knowledge add <title> <content>`, or `/knowledge delete <id>`.", ephemeral=True)

    @knowledge.command(name="search", description="Search approved server knowledge entries.")
    async def knowledge_search(self, ctx: commands.Context, query: str) -> None:
        if ctx.guild is None:
            return
        rows = await self._brain().search_knowledge(str(ctx.guild.id), query)
        if not rows:
            await ctx.send("No matching knowledge entries found.", ephemeral=True)
            return
        lines = [f"• `{r['id']}` **{r['title']}** — {r['content'][:120]}" for r in rows[:8]]
        await ctx.send("**Server Knowledge Base:**\n" + "\n".join(lines), ephemeral=True)

    @knowledge.command(name="add", description="Add a trusted server knowledge entry (Manage Server required).")
    @commands.has_permissions(manage_guild=True)
    async def knowledge_add(self, ctx: commands.Context, title: str, content: str) -> None:
        if ctx.guild is None:
            return
        kid = await self._brain().add_knowledge(str(ctx.guild.id), title, content, str(ctx.author.id))
        await ctx.send(f"✅ Added knowledge entry `{kid}` (**{title}**).", ephemeral=True)

    @knowledge.command(name="delete", description="Delete a server knowledge entry (Manage Server required).")
    @commands.has_permissions(manage_guild=True)
    async def knowledge_delete(self, ctx: commands.Context, entry_id: str) -> None:
        if ctx.guild is None:
            return
        await self._brain().delete_knowledge(str(ctx.guild.id), entry_id.strip())
        await ctx.send(f"✅ Deleted knowledge entry `{entry_id}` (if it existed).", ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    if bot.get_cog("MemoryKnowledge") is None:
        await bot.add_cog(MemoryKnowledgeCog(bot))
