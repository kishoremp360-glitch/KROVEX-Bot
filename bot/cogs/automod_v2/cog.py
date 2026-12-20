"""KROVEX AutoMod V2 — Clean 5-Subcommand Hybrid Cog."""

from __future__ import annotations

import asyncio
from pathlib import Path
import time
from collections import OrderedDict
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
        self._seen_mention_messages: OrderedDict[tuple[int, int], float] = OrderedDict()
        self._mention_event_lock = asyncio.Lock()

    async def _claim_mention_message(self, message: discord.Message) -> bool:
        key = (message.guild.id, message.id)
        now = time.monotonic()
        async with self._mention_event_lock:
            while self._seen_mention_messages:
                first_key, timestamp = next(iter(self._seen_mention_messages.items()))
                if now - timestamp <= 300 and len(self._seen_mention_messages) <= 10_000:
                    break
                self._seen_mention_messages.pop(first_key)
            if key in self._seen_mention_messages:
                return False
            self._seen_mention_messages[key] = now
            return True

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

    @automod_group.command(name="config", description="Set rule limit and action; anti_mentions triggers above its limit.")
    @commands.has_permissions(manage_guild=True)
    async def automod_config(
        self,
        ctx: commands.Context,
        rule: Literal["all", "anti_spam", "anti_links", "anti_invites", "anti_mentions", "bad_words", "anti_caps"],
        threshold: int,
        action: Literal["delete", "warn", "timeout", "kick", "ban", "quarantine"],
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
            await ctx.send(
                "✅ **Dry-Run:** No rules matched the supplied sample. "
                "Mention tests need at least the configured number of Discord mention tokens. "
                "Live enforcement exempts the server owner, administrators, and whitelisted roles/channels."
            )
            return
        desc = "\n".join(f"• **{h['rule']}** -> `{h['action']}`" for h in hits)
        desc += (
            "\n\n*Simulation only. Live enforcement exempts the server owner, administrators, "
            "and whitelisted roles/channels.*"
        )
        await ctx.send(embed=discord.Embed(title="🧪 AutoMod Dry-Run", description=desc, color=discord.Color.gold()))

    @automod_group.command(name="enable", description="Enable AutoMod for this server.")
    @commands.has_permissions(manage_guild=True)
    async def automod_enable(self, ctx: commands.Context) -> None:
        if not ctx.guild:
            return
        self.service.set_guild_enabled(str(ctx.guild.id), True)
        await ctx.send("✅ **AutoMod** is now **ENABLED** for this server.")

    @automod_group.command(name="disable", description="Disable AutoMod for this server.")
    @commands.has_permissions(manage_guild=True)
    async def automod_disable(self, ctx: commands.Context) -> None:
        if not ctx.guild:
            return
        self.service.set_guild_enabled(str(ctx.guild.id), False)
        await ctx.send("🛑 **AutoMod** is now **DISABLED** (settings preserved).")

    @automod_group.command(name="logs", description="View recent AutoMod enforcement incidents.")
    @commands.has_permissions(manage_guild=True)
    async def automod_logs(self, ctx: commands.Context) -> None:
        if not ctx.guild:
            return
        incidents = self.service.list_incidents(str(ctx.guild.id), limit=10)
        desc = "\n".join(f"• <@{i['user_id']}> `{i['rule']}` -> `{i['action']}` (**{i['outcome']}**)" for i in incidents) or "No AutoMod incidents recorded."
        await ctx.send(embed=discord.Embed(title="📜 AutoMod Incident Logs", description=desc, color=discord.Color.purple()))

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot or not message.guild:
            return
        cfg = self.service.get_config(str(message.guild.id))
        if not cfg.get("enabled", True):
            return
        if str(message.channel.id) in cfg["whitelist_channels"]:
            return
        if isinstance(message.author, discord.Member):
            if message.author.id == message.guild.owner_id or message.author.guild_permissions.administrator:
                return
            if any(str(r.id) in cfg["whitelist_roles"] for r in message.author.roles):
                return

        rules = cfg["rules"]
        triggered_action = None
        triggered_rule = None
        content_l = (message.content or "").lower()

        if rules["anti_invites"]["enabled"] and ("discord.gg/" in content_l or "discord.com/invite/" in content_l):
            triggered_rule, triggered_action = "anti_invites", rules["anti_invites"]["action"]
        elif rules["anti_links"]["enabled"] and ("http://" in content_l or "https://" in content_l):
            triggered_rule, triggered_action = "anti_links", rules["anti_links"]["action"]
        elif rules["anti_mentions"]["enabled"]:
            mention_count = self.service.count_mentions(message.content or "")
            if mention_count > int(rules["anti_mentions"]["threshold"]):
                triggered_rule, triggered_action = "anti_mentions", rules["anti_mentions"]["action"]
        if not triggered_rule and rules["bad_words"]["enabled"]:
            bad_list = ("fuck", "shit", "bitch", "asshole", "slur")
            if any(w in content_l for w in bad_list):
                triggered_rule, triggered_action = "bad_words", rules["bad_words"]["action"]
        if not triggered_rule and rules["anti_caps"]["enabled"]:
            letters = [c for c in (message.content or "") if c.isalpha()]
            if len(letters) >= 6:
                pct = (sum(1 for c in letters if c.isupper()) / len(letters)) * 100
                if pct >= int(rules["anti_caps"]["threshold"]):
                    triggered_rule, triggered_action = "anti_caps", rules["anti_caps"]["action"]
        if not triggered_rule and rules["anti_spam"]["enabled"]:
            import time
            now_ts = time.monotonic()
            key = (message.guild.id, message.author.id)
            buf = getattr(self, "_spam_buf", {})
            if not hasattr(self, "_spam_buf"):
                self._spam_buf = buf
            times = [t for t in buf.get(key, []) if now_ts - t <= 5.0]
            times.append(now_ts)
            buf[key] = times
            if len(times) >= int(rules["anti_spam"]["threshold"]):
                triggered_rule, triggered_action = "anti_spam", rules["anti_spam"]["action"]

        if not triggered_rule:
            return
        if triggered_rule == "anti_mentions" and not await self._claim_mention_message(message):
            return

        try:
            await message.delete()
        except Exception:
            pass

        outcome = "executed"
        err_msg = ""
        if triggered_action in {"timeout", "kick", "ban"} and isinstance(message.author, discord.Member):
            if message.guild.me and message.guild.me.top_role <= message.author.top_role:
                outcome, err_msg = "failed", "Role hierarchy: bot role is not above target."
            else:
                try:
                    if triggered_action == "timeout":
                        from datetime import timedelta
                        await message.author.timeout(timedelta(minutes=5), reason=f"KROVEX AutoMod: {triggered_rule}")
                    elif triggered_action == "kick":
                        await message.author.kick(reason=f"KROVEX AutoMod: {triggered_rule}")
                    elif triggered_action == "ban":
                        await message.author.ban(reason=f"KROVEX AutoMod: {triggered_rule}", delete_message_seconds=0)
                except Exception as exc:
                    outcome, err_msg = "failed", str(exc)

        self.service.record_incident(str(message.guild.id), message.author.id, triggered_rule, triggered_action, outcome, err_msg)
        await message.channel.send(
            f"🛡️ {message.author.mention} triggered **{triggered_rule}** (`{triggered_action}`: **{outcome}**).",
            delete_after=6,
        )


async def setup(bot: "DeathBot") -> None:
    await bot.add_cog(AutoModV2Cog(bot))
