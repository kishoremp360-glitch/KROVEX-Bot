"""KROVEX AutoMod V2 — Clean 5-Subcommand Hybrid Cog."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Literal

import discord
from discord.ext import commands

from bot.services.automod_v2 import AutoModV2Service

if TYPE_CHECKING:
    from bot.core.bot import DeathBot


class AutoModV2Cog(commands.Cog, name="automod_v2"):
    """Clean, dashboard-connected AutoMod V2 commands."""

    def __init__(self, bot: "DeathBot") -> None:
        self.bot = bot
        self.service = AutoModV2Service(Path("db/automod_v2.sqlite"))

    @commands.hybrid_group(name="automod", invoke_without_command=True)
    @commands.has_permissions(manage_guild=True)
    async def automod_group(self, ctx: commands.Context) -> None:
        await ctx.send("🛡️ Use `/automod status`, `/automod toggle`, `/automod config`, `/automod whitelist`, or `/automod test`.")

    @automod_group.command(name="status", description="View active AutoMod rules and whitelists.")
    @commands.has_permissions(manage_guild=True)
    async def automod_status(self, ctx: commands.Context) -> None:
        if not ctx.guild:
            return
        cfg = self.service.get_config(str(ctx.guild.id))
        lines = [
            f"{'🟢' if r['enabled'] else '🔴'} **{name}** — limit: `{r['threshold']}`, action: `{r['action']}`"
            for name, r in cfg["rules"].items()
        ]
        embed = discord.Embed(title="🛡️ KROVEX AutoMod Status", description="\n".join(lines), color=discord.Color.purple())
        await ctx.send(embed=embed)

    @automod_group.command(name="toggle", description="Enable or disable an AutoMod rule.")
    @commands.has_permissions(manage_guild=True)
    async def automod_toggle(
        self,
        ctx: commands.Context,
        rule: Literal["all", "anti_spam", "anti_links", "anti_invites", "anti_mentions", "bad_words", "anti_caps"],
        state: Literal["on", "off"],
    ) -> None:
        if not ctx.guild:
            return
        res = self.service.toggle_rule(str(ctx.guild.id), rule, state == "on")
        await ctx.send(f"✅ **{rule}** is now `{'ON' if res['enabled'] else 'OFF'}`.")

    @automod_group.command(name="config", description="Configure rule threshold and punishment.")
    @commands.has_permissions(manage_guild=True)
    async def automod_config(
        self,
        ctx: commands.Context,
        rule: Literal["all", "anti_spam", "anti_links", "anti_invites", "anti_mentions", "bad_words", "anti_caps"],
        threshold: int,
        action: Literal["delete", "warn", "timeout"],
    ) -> None:
        if not ctx.guild:
            return
        res = self.service.configure_rule(str(ctx.guild.id), rule, threshold, action)
        await ctx.send(f"✅ Updated **{rule}** — limit: `{res['threshold']}`, action: `{res['action']}`.")

    @automod_group.command(name="whitelist", description="Add or remove a role/channel from AutoMod whitelist.")
    @commands.has_permissions(manage_guild=True)
    async def automod_whitelist(
        self,
        ctx: commands.Context,
        mode: Literal["add", "remove"],
        kind: Literal["role", "channel"],
        target_id: str,
    ) -> None:
        if not ctx.guild:
            return
        items = self.service.update_whitelist(str(ctx.guild.id), kind, target_id, add=(mode == "add"))
        await ctx.send(f"✅ Updated `{kind}` whitelist ({len(items)} total).")

    @automod_group.command(name="test", description="Dry-run test a sample message against AutoMod rules.")
    @commands.has_permissions(manage_guild=True)
    async def automod_test(self, ctx: commands.Context, *, message: str) -> None:
        if not ctx.guild:
            return
        hits = self.service.dry_run_test(str(ctx.guild.id), message)
        if not hits:
            await ctx.send("✅ **Dry-Run:** No AutoMod rules triggered.")
            return
        desc = "\n".join(f"• **{h['rule']}** -> `{h['action']}`" for h in hits)
        await ctx.send(embed=discord.Embed(title="🧪 AutoMod Dry-Run", description=desc, color=discord.Color.gold()))


async def setup(bot: "DeathBot") -> None:
    await bot.add_cog(AutoModV2Cog(bot))
