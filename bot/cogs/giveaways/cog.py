"""KROVEX Scheduled Interactive Giveaway Subsystem.

Provides high-reliability giveaway hosting, interactive Discord UI entry buttons,
automatic background timer resolution, and SQLite database persistence.
"""

from __future__ import annotations

import asyncio
import random
import re
from datetime import datetime, timezone, timedelta
from typing import TYPE_CHECKING, List, Optional, Union

import discord
from discord import app_commands
from discord.ext import commands, tasks

from bot.core.context import UnifiedContext
from bot.database.models import GiveawayRecord
from bot.utils.embeds import EmbedBuilder
from bot.utils.logger import get_logger

if TYPE_CHECKING:
    from bot.core.bot import DeathBot

logger = get_logger("death_bot.giveaways")


def parse_duration_string(duration_str: str) -> Optional[int]:
    """Parse string like '10m', '2h', '1d', '30s' or combined '1h30m' into total seconds."""
    pattern = re.compile(r"(\d+)\s*([smhd])", re.IGNORECASE)
    matches = pattern.findall(duration_str.strip())
    if not matches:
        if duration_str.strip().isdigit():
            return int(duration_str.strip()) * 60
        return None

    unit_mult = {
        "s": 1,
        "m": 60,
        "h": 3600,
        "d": 86400,
    }
    total_seconds = 0
    for value, unit in matches:
        total_seconds += int(value) * unit_mult[unit.lower()]

    return total_seconds if total_seconds > 0 else None


class GiveawayEnterView(discord.ui.View):
    """Persistent interactive view allowing server members to enter or leave a giveaway."""

    def __init__(self, bot: "DeathBot", giveaway_id: int, entry_count: int = 0) -> None:
        super().__init__(timeout=None)
        self.bot = bot
        self.giveaway_id = giveaway_id
        self.entry_button.label = f"🎉 Enter ({entry_count})"
        self.entry_button.custom_id = f"krovex:gw:enter:{giveaway_id}"

    @discord.ui.button(
        label="🎉 Enter (0)",
        style=discord.ButtonStyle.primary,
        custom_id="krovex:gw:enter:0",
    )
    async def entry_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not self.bot.giveaway_repo:
            await interaction.response.send_message("❌ Giveaway subsystem is currently unavailable.", ephemeral=True)
            return

        gw_id = self.giveaway_id
        if gw_id == 0 and button.custom_id and button.custom_id.startswith("krovex:gw:enter:"):
            try:
                gw_id = int(button.custom_id.split(":")[-1])
            except ValueError:
                pass

        gw = await self.bot.giveaway_repo.get_giveaway(gw_id)
        if not gw or gw.ended:
            await interaction.response.send_message("❌ This giveaway has already ended!", ephemeral=True)
            return

        user_id = interaction.user.id
        added = await self.bot.giveaway_repo.add_entry(gw_id, user_id)
        if added:
            count = await self.bot.giveaway_repo.get_entry_count(gw_id)
            button.label = f"🎉 Enter ({count})"
            try:
                await interaction.response.edit_message(view=self)
            except Exception:
                pass
            await interaction.followup.send(f"✅ You have entered the giveaway for **{gw.prize}**!", ephemeral=True)
        else:
            await self.bot.giveaway_repo.remove_entry(gw_id, user_id)
            count = await self.bot.giveaway_repo.get_entry_count(gw_id)
            button.label = f"🎉 Enter ({count})"
            try:
                await interaction.response.edit_message(view=self)
            except Exception:
                pass
            await interaction.followup.send(f"❌ You have left the giveaway for **{gw.prize}**.", ephemeral=True)


class Giveaways(commands.GroupCog, group_name="giveaway", group_description="Manage community giveaways and prize draws"):
    """Comprehensive giveaway management with interactive buttons, timer scheduler, and SQLite persistence."""

    def __init__(self, bot: "DeathBot") -> None:
        self.bot = bot
        self._scheduler_task = None

    async def cog_load(self) -> None:
        """Register persistent views for all currently active giveaways on bot startup."""
        self.check_giveaways_loop.start()
        if self.bot.giveaway_repo:
            try:
                active_gws = await self.bot.giveaway_repo.get_active_giveaways()
                for gw in active_gws:
                    count = await self.bot.giveaway_repo.get_entry_count(gw.giveaway_id)
                    view = GiveawayEnterView(self.bot, gw.giveaway_id, count)
                    self.bot.add_view(view)
                logger.info("Registered %d active giveaway persistent view(s).", len(active_gws))
            except Exception as err:
                logger.warning("Could not pre-register active giveaway views: %s", err)

    def cog_unload(self) -> None:
        self.check_giveaways_loop.cancel()

    def _is_authorized(self, user: Union[discord.User, discord.Member], guild: Optional[discord.Guild]) -> bool:
        """Authorize Server Owner, Administrators, or KROVEX Bot Owners."""
        if hasattr(self.bot, "is_bot_owner") and callable(self.bot.is_bot_owner):
            res = self.bot.is_bot_owner(user)
            if asyncio.iscoroutine(res):
                pass
            elif bool(res):
                return True
        if hasattr(self.bot, "config") and user.id in getattr(self.bot.config, "owner_ids", []):
            return True
        if isinstance(user, discord.Member):
            if guild and user.id == guild.owner_id:
                return True
            if user.guild_permissions.manage_guild or user.guild_permissions.administrator:
                return True
        return False

    # ── Background Resolution Loop ───────────────────────────────────────────

    @tasks.loop(seconds=15)
    async def check_giveaways_loop(self) -> None:
        """Background worker that resolves expired giveaways and announces winners."""
        if not self.bot.giveaway_repo:
            return

        try:
            active_gws = await self.bot.giveaway_repo.get_active_giveaways()
            now = datetime.now(timezone.utc)

            for gw in active_gws:
                # Parse ends_at
                ends_dt = None
                if isinstance(gw.ends_at, datetime):
                    ends_dt = gw.ends_at if gw.ends_at.tzinfo else gw.ends_at.replace(tzinfo=timezone.utc)
                elif isinstance(gw.ends_at, str):
                    try:
                        ends_dt = datetime.fromisoformat(gw.ends_at.replace("Z", "+00:00"))
                        if not ends_dt.tzinfo:
                            ends_dt = ends_dt.replace(tzinfo=timezone.utc)
                    except Exception:
                        pass

                if ends_dt and ends_dt <= now:
                    await self._resolve_giveaway(gw)
        except Exception as err:
            logger.error("Error in giveaway check loop: %s", err, exc_info=True)

    @check_giveaways_loop.before_loop
    async def before_check_giveaways(self) -> None:
        await self.bot.wait_until_ready()

    async def _resolve_giveaway(self, gw: GiveawayRecord) -> None:
        """Pick winners, mark giveaway ended in database, update embed, and notify winners."""
        if not self.bot.giveaway_repo:
            return

        await self.bot.giveaway_repo.mark_ended(gw.giveaway_id)
        guild = self.bot.get_guild(gw.guild_id) if hasattr(self.bot, "get_guild") else None
        if guild:
            self.bot.dispatch("krovex_audit_event", guild, "giveaway", "Giveaway Ended", f"Prize: {gw.prize}\\nGiveaway ID: {gw.giveaway_id}", None, None, 0xF59E0B)
        entries = await self.bot.giveaway_repo.get_entries(gw.giveaway_id)
        channel = self.bot.get_channel(gw.channel_id)
        if not channel:
            try:
                channel = await self.bot.fetch_channel(gw.channel_id)
            except Exception:
                channel = None

        winners: List[int] = []
        if entries:
            num_winners = min(gw.winners_count, len(entries))
            winners = random.sample(entries, num_winners)

        # Update Discord message
        if channel and hasattr(channel, "fetch_message"):
            try:
                msg = await channel.fetch_message(gw.message_id)
                if winners:
                    winner_mentions = ", ".join(f"<@{w}>" for w in winners)
                    desc = (
                        f"🏆 **Prize:** **{gw.prize}**\n"
                        f"👑 **Hosted By:** <@{gw.host_id}>\n"
                        f"🎉 **Winner(s):** {winner_mentions}\n"
                        f"📊 **Total Entries:** {len(entries)}"
                    )
                    end_embed = discord.Embed(
                        title="🎁 Giveaway Ended!",
                        description=desc,
                        color=discord.Color.gold(),
                    )
                    end_embed.set_footer(text="KROVEX Giveaway System • Concluded")
                    await msg.edit(embed=end_embed, view=None)
                    await channel.send(
                        f"🎉 Congratulations {winner_mentions}! You won **{gw.prize}**! "
                        f"(Giveaway ID: `{gw.giveaway_id}`)"
                    )
                else:
                    end_embed = discord.Embed(
                        title="🎁 Giveaway Ended (No Entries)",
                        description=(
                            f"🏆 **Prize:** **{gw.prize}**\n"
                            f"👑 **Hosted By:** <@{gw.host_id}>\n"
                            f"ℹ️ **Result:** No entries were submitted."
                        ),
                        color=discord.Color.dark_grey(),
                    )
                    end_embed.set_footer(text="KROVEX Giveaway System • Concluded")
                    await msg.edit(embed=end_embed, view=None)
            except Exception as e:
                logger.warning("Could not update concluded giveaway message %s: %s", gw.message_id, e)

    # ── Command Implementations ──────────────────────────────────────────────

    async def _execute_start(
        self,
        ctx: UnifiedContext,
        prize: str,
        duration: str,
        winners: int = 1,
        channel: Optional[discord.TextChannel] = None,
    ) -> None:
        if not ctx.guild:
            await ctx.send_error("Unavailable", "Giveaways can only be started inside a Discord server.")
            return

        if not self._is_authorized(ctx.author, ctx.guild):
            await ctx.send_error("Access Denied", "You need Manage Server or Administrator permissions to start giveaways.")
            return

        target_channel = channel or ctx.channel
        if not target_channel or not hasattr(target_channel, "send"):
            await ctx.send_error("Invalid Channel", "Could not resolve a valid text channel for the giveaway.")
            return

        duration_sec = parse_duration_string(duration)
        if not duration_sec or duration_sec < 10:
            await ctx.send_error(
                "Invalid Duration",
                "Please specify a valid duration of at least 10 seconds (e.g. `10m`, `1h`, `2d`, `30s`).",
            )
            return

        if duration_sec > 30 * 86400:
            await ctx.send_error("Duration Too Long", "Giveaways cannot run longer than 30 days.")
            return

        if not (1 <= winners <= 20):
            await ctx.send_error("Invalid Winner Count", "Winner count must be between 1 and 20.")
            return

        end_time = datetime.now(timezone.utc) + timedelta(seconds=duration_sec)
        end_timestamp = int(end_time.timestamp())

        embed = discord.Embed(
            title=f"🎉 GIVEAWAY: {prize}",
            description=(
                f"React below to enter for a chance to win!\n\n"
                f"🏆 **Prize:** **{prize}**\n"
                f"👑 **Hosted By:** {ctx.author.mention}\n"
                f"👥 **Winners:** `{winners}`\n"
                f"⏰ **Ends:** <t:{end_timestamp}:R> (<t:{end_timestamp}:f>)"
            ),
            color=discord.Color.purple(),
        )
        embed.set_footer(text="Click the button below to enter or leave!")

        # Create temporary placeholder view
        temp_view = GiveawayEnterView(self.bot, 0, entry_count=0)
        msg = await target_channel.send(embed=embed, view=temp_view)

        # Store in SQLite database
        gw_id = 0
        if self.bot.giveaway_repo:
            gw_id = await self.bot.giveaway_repo.create_giveaway(
                guild_id=ctx.guild.id,
                channel_id=target_channel.id,
                message_id=msg.id,
                prize=prize,
                winners_count=winners,
                ends_at=end_time.isoformat(),
                host_id=ctx.author.id,
            )

        # Bind true giveaway_id to view
        true_view = GiveawayEnterView(self.bot, gw_id, entry_count=0)
        await msg.edit(view=true_view)
        self.bot.add_view(true_view)
        self.bot.dispatch("krovex_audit_event", ctx.guild, "giveaway", "Giveaway Started", f"Prize: {prize}\\nWinners: {winners}\\nDuration: {duration}\\nHost ID: {ctx.author.id}", ctx.author.id, None, 0x22C55E)

        await ctx.send_success(
            "Giveaway Launched",
            f"✅ Giveaway for **{prize}** started in {target_channel.mention}!\nID: `{gw_id}` | Message: `{msg.id}`",
        )

    async def _execute_end(self, ctx: UnifiedContext, message_id_str: str) -> None:
        if not ctx.guild:
            await ctx.send_error("Unavailable", "This command can only be used inside a Discord server.")
            return

        if not self._is_authorized(ctx.author, ctx.guild):
            await ctx.send_error("Access Denied", "You need Manage Server or Administrator permissions to end giveaways.")
            return

        clean_id = message_id_str.strip()
        if not clean_id.isdigit():
            await ctx.send_error("Invalid ID", "Please provide a valid message ID snowflake.")
            return

        message_id = int(clean_id)
        if not self.bot.giveaway_repo:
            await ctx.send_error("Unavailable", "Giveaway database is not initialized.")
            return

        gw = await self.bot.giveaway_repo.get_giveaway_by_message(message_id)
        if not gw or gw.guild_id != ctx.guild.id:
            await ctx.send_error("Not Found", f"No active giveaway found with message ID `{message_id}` in this server.")
            return

        if gw.ended:
            await ctx.send_error("Already Ended", "This giveaway has already concluded.")
            return

        await self._resolve_giveaway(gw)
        await ctx.send_success("Giveaway Concluded", f"✅ Giveaway for **{gw.prize}** has been immediately concluded.")

    async def _execute_reroll(self, ctx: UnifiedContext, message_id_str: str, winners: int = 1) -> None:
        if not ctx.guild:
            await ctx.send_error("Unavailable", "This command can only be used inside a Discord server.")
            return

        if not self._is_authorized(ctx.author, ctx.guild):
            await ctx.send_error("Access Denied", "You need Manage Server or Administrator permissions to reroll giveaways.")
            return

        clean_id = message_id_str.strip()
        if not clean_id.isdigit():
            await ctx.send_error("Invalid ID", "Please provide a valid message ID snowflake.")
            return

        message_id = int(clean_id)
        if not self.bot.giveaway_repo:
            await ctx.send_error("Unavailable", "Giveaway database is not initialized.")
            return

        gw = await self.bot.giveaway_repo.get_giveaway_by_message(message_id)
        if not gw or gw.guild_id != ctx.guild.id:
            await ctx.send_error("Not Found", f"No giveaway found with message ID `{message_id}`.")
            return

        entries = await self.bot.giveaway_repo.get_entries(gw.giveaway_id)
        if not entries:
            await ctx.send_error("No Entries", "Cannot reroll: no entries were submitted for this giveaway.")
            return

        num_winners = min(winners, len(entries))
        new_winners = random.sample(entries, num_winners)
        winner_mentions = ", ".join(f"<@{w}>" for w in new_winners)

        channel = self.bot.get_channel(gw.channel_id)
        if channel and hasattr(channel, "send"):
            await channel.send(
                f"🎲 **Giveaway Reroll!**\nCongratulations {winner_mentions}! You are the new winner(s) of **{gw.prize}**!"
            )
        await ctx.send_success("Reroll Complete", f"✅ Picked new winner(s): {winner_mentions}")

    async def _execute_list(self, ctx: UnifiedContext) -> None:
        if not ctx.guild:
            await ctx.send_error("Unavailable", "This command can only be used inside a Discord server.")
            return

        if not self.bot.giveaway_repo:
            await ctx.send_error("Unavailable", "Giveaway database is not initialized.")
            return

        active_gws = await self.bot.giveaway_repo.get_active_giveaways(guild_id=ctx.guild.id)
        if not active_gws:
            await ctx.reply(embed=EmbedBuilder.info(
                title="🎁 Active Giveaways",
                description="There are currently no active giveaways running in this server.",
            ))
            return

        lines = []
        for gw in active_gws:
            count = await self.bot.giveaway_repo.get_entry_count(gw.giveaway_id)
            lines.append(
                f"• **{gw.prize}** — Channel: <#{gw.channel_id}> | Winners: `{gw.winners_count}` | Entries: `{count}` | Message: `{gw.message_id}`"
            )

        embed = EmbedBuilder.success(
            title=f"🎁 Active Giveaways ({len(active_gws)})",
            description="\n".join(lines),
        )
        await ctx.reply(embed=embed)

    # ── Slash Commands (/giveaway) ───────────────────────────────────────────

    @app_commands.command(name="start", description="Start an interactive scheduled giveaway")
    @app_commands.describe(
        prize="The prize being given away (e.g. Discord Nitro)",
        duration="Duration of the giveaway (e.g. 10m, 1h, 24h, 3d)",
        winners="Number of winners to draw (default: 1)",
        channel="Channel to post the giveaway in (default: current channel)",
    )
    async def giveaway_slash_start(
        self,
        interaction: discord.Interaction,
        prize: str,
        duration: str,
        winners: int = 1,
        channel: Optional[discord.TextChannel] = None,
    ) -> None:
        if not interaction.response.is_done():
            try:
                await interaction.response.defer(ephemeral=False)
            except Exception:
                pass
        ctx = UnifiedContext.from_interaction(interaction)
        ctx._deferred = True
        try:
            await self._execute_start(ctx, prize=prize, duration=duration, winners=winners, channel=channel)
        except Exception as exc:
            logger.error("Error executing /giveaway start: %s", exc, exc_info=True)
            await ctx.send_error("Command Error", f"Failed to start giveaway: {exc}")

    @app_commands.command(name="end", description="Prematurely end an active giveaway and pick winners")
    @app_commands.describe(message_id="The message ID of the giveaway to end")
    async def giveaway_slash_end(self, interaction: discord.Interaction, message_id: str) -> None:
        if not interaction.response.is_done():
            try:
                await interaction.response.defer(ephemeral=False)
            except Exception:
                pass
        ctx = UnifiedContext.from_interaction(interaction)
        ctx._deferred = True
        try:
            await self._execute_end(ctx, message_id_str=message_id)
        except Exception as exc:
            logger.error("Error executing /giveaway end: %s", exc, exc_info=True)
            await ctx.send_error("Command Error", f"Failed to end giveaway: {exc}")

    @app_commands.command(name="reroll", description="Reroll new winners from an ended giveaway's entries")
    @app_commands.describe(
        message_id="The message ID of the concluded giveaway",
        winners="Number of new winners to draw (default: 1)",
    )
    async def giveaway_slash_reroll(
        self,
        interaction: discord.Interaction,
        message_id: str,
        winners: int = 1,
    ) -> None:
        if not interaction.response.is_done():
            try:
                await interaction.response.defer(ephemeral=False)
            except Exception:
                pass
        ctx = UnifiedContext.from_interaction(interaction)
        ctx._deferred = True
        try:
            await self._execute_reroll(ctx, message_id_str=message_id, winners=winners)
        except Exception as exc:
            logger.error("Error executing /giveaway reroll: %s", exc, exc_info=True)
            await ctx.send_error("Command Error", f"Failed to reroll giveaway: {exc}")

    @app_commands.command(name="list", description="List all currently active giveaways in this server")
    async def giveaway_slash_list(self, interaction: discord.Interaction) -> None:
        if not interaction.response.is_done():
            try:
                await interaction.response.defer(ephemeral=False)
            except Exception:
                pass
        ctx = UnifiedContext.from_interaction(interaction)
        ctx._deferred = True
        try:
            await self._execute_list(ctx)
        except Exception as exc:
            logger.error("Error executing /giveaway list: %s", exc, exc_info=True)
            await ctx.send_error("Command Error", f"Failed to list giveaways: {exc}")

    # ── Prefix Commands (.giveaway) ──────────────────────────────────────────

    @commands.group(name="giveaway", aliases=["gaway", "gw"], invoke_without_command=True, help="Manage community giveaways.")
    async def giveaway_prefix_group(self, ctx: commands.Context) -> None:
        await self._execute_list(UnifiedContext.from_prefix(ctx))

    @giveaway_prefix_group.command(name="start", help="Start a giveaway: .giveaway start <duration> <winners> <prize>")
    async def giveaway_prefix_start(self, ctx: commands.Context, duration: str, winners: int, *, prize: str) -> None:
        await self._execute_start(UnifiedContext.from_prefix(ctx), prize=prize, duration=duration, winners=winners)

    @giveaway_prefix_group.command(name="end", help="End a giveaway: .giveaway end <message_id>")
    async def giveaway_prefix_end(self, ctx: commands.Context, message_id: str) -> None:
        await self._execute_end(UnifiedContext.from_prefix(ctx), message_id_str=message_id)

    @giveaway_prefix_group.command(name="reroll", help="Reroll winners: .giveaway reroll <message_id> [winners]")
    async def giveaway_prefix_reroll(self, ctx: commands.Context, message_id: str, winners: int = 1) -> None:
        await self._execute_reroll(UnifiedContext.from_prefix(ctx), message_id_str=message_id, winners=winners)

    @giveaway_prefix_group.command(name="list", help="List active giveaways: .giveaway list")
    async def giveaway_prefix_list(self, ctx: commands.Context) -> None:
        await self._execute_list(UnifiedContext.from_prefix(ctx))


async def setup(bot: "DeathBot") -> None:
    await bot.add_cog(Giveaways(bot))
