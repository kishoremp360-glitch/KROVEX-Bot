"""Starboard Subsystem for Death Bot (Carl-bot Parity).

Pins highlighted and community-voted messages to a dedicated starboard channel
with rich embeds, jump URLs, attachment previews, and reaction thresholds.
"""
from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Optional

import discord
from discord import app_commands
from discord.ext import commands

from bot.database.models import StarboardEntry, StarboardSettings
from bot.utils.embeds import EmbedBuilder
from bot.utils.logger import get_logger

if TYPE_CHECKING:
    from bot.core.bot import DeathBot

logger = get_logger("death_bot.cogs.starboard")
DEFAULT_STARBOARD_COLOR = 0xFFD700  # Gold


class Starboard(commands.GroupCog, group_name="starboard", group_description="Community Starboard pinboard system"):
    """Community voting pinboard capturing standout server moments."""

    def __init__(self, bot: "DeathBot") -> None:
        super().__init__()
        self.bot = bot

    # ══════════════════════════════════════════════════════════════════════════
    # Helpers
    # ══════════════════════════════════════════════════════════════════════════

    def _build_starboard_embed(self, message: discord.Message, settings: StarboardSettings) -> discord.Embed:
        """Construct rich starboard embed with jump link and media attachments."""
        ts = message.created_at if isinstance(message.created_at, datetime) else None
        embed = discord.Embed(
            description=message.content[:2048] if message.content else "*[No text content]*",
            color=settings.color or DEFAULT_STARBOARD_COLOR,
            timestamp=ts,
        )

        author = message.author
        embed.set_author(
            name=author.display_name,
            icon_url=author.display_avatar.url if author.display_avatar else None,
        )

        # Jump link field
        embed.add_field(
            name="Source",
            value=f"[Jump to Message]({message.jump_url})",
            inline=False,
        )

        # Image attachments
        image_attachments = [
            att for att in message.attachments
            if att.content_type and att.content_type.startswith("image/")
        ]
        if image_attachments:
            embed.set_image(url=image_attachments[0].url)

        embed.set_footer(text=f"ID: {message.id} • #{message.channel.name if hasattr(message.channel, 'name') else 'channel'}")
        return embed

    # ══════════════════════════════════════════════════════════════════════════
    # Event Listeners
    # ══════════════════════════════════════════════════════════════════════════

    @commands.Cog.listener()
    async def on_raw_reaction_add(self, payload: discord.RawReactionActionEvent) -> None:
        if not payload.guild_id:
            return
        if not hasattr(self.bot, "starboard_repo") or not self.bot.starboard_repo:
            return

        settings = await self.bot.starboard_repo.get_settings(payload.guild_id)
        if not settings or not settings.enabled or not settings.channel_id:
            return

        # Check emoji match
        payload_emoji_str = str(payload.emoji)
        if payload_emoji_str != settings.emoji and payload.emoji.name != settings.emoji:
            return

        # Never star messages in the starboard channel itself
        if payload.channel_id == settings.channel_id:
            return

        try:
            channel = self.bot.get_channel(payload.channel_id)
            if not channel:
                channel = await self.bot.fetch_channel(payload.channel_id)
            if not isinstance(channel, discord.TextChannel):
                return

            message = await channel.fetch_message(payload.message_id)
        except (discord.NotFound, discord.Forbidden, discord.HTTPException):
            return

        # Count reactions matching the starboard emoji
        matching_reaction = next(
            (r for r in message.reactions if str(r.emoji) == settings.emoji or r.emoji == settings.emoji),
            None,
        )
        if not matching_reaction:
            return

        count = matching_reaction.count

        # Self-star rule check
        if not settings.self_star and payload.user_id == message.author.id:
            count = max(0, count - 1)

        if count < settings.threshold:
            return

        starboard_channel = self.bot.get_channel(settings.channel_id)
        if not starboard_channel:
            try:
                starboard_channel = await self.bot.fetch_channel(settings.channel_id)
            except Exception:
                return

        if not isinstance(starboard_channel, discord.TextChannel):
            return

        header = f"{settings.emoji} **{count}** | {message.channel.mention}"
        embed = self._build_starboard_embed(message, settings)

        existing_entry = await self.bot.starboard_repo.get_entry(payload.guild_id, payload.message_id)

        try:
            if existing_entry:
                # Update existing message
                try:
                    sb_msg = await starboard_channel.fetch_message(existing_entry.starboard_message_id)
                    await sb_msg.edit(content=header, embed=embed)
                    existing_entry.star_count = count
                    await self.bot.starboard_repo.save_entry(existing_entry)
                except discord.NotFound:
                    # Message was deleted from starboard; re-post
                    new_sb_msg = await starboard_channel.send(content=header, embed=embed)
                    existing_entry.starboard_message_id = new_sb_msg.id
                    existing_entry.star_count = count
                    await self.bot.starboard_repo.save_entry(existing_entry)
            else:
                # Post new starboard entry
                new_sb_msg = await starboard_channel.send(content=header, embed=embed)
                new_entry = StarboardEntry(
                    guild_id=payload.guild_id,
                    orig_channel_id=payload.channel_id,
                    orig_message_id=payload.message_id,
                    starboard_message_id=new_sb_msg.id,
                    star_count=count,
                )
                await self.bot.starboard_repo.save_entry(new_entry)
                logger.info("Starboard: Message %s pinned to starboard in guild %s with %d stars", payload.message_id, payload.guild_id, count)
        except Exception as err:
            logger.error("Error managing starboard entry for msg %s: %s", payload.message_id, err)

    @commands.Cog.listener()
    async def on_raw_reaction_remove(self, payload: discord.RawReactionActionEvent) -> None:
        if not payload.guild_id:
            return
        if not hasattr(self.bot, "starboard_repo") or not self.bot.starboard_repo:
            return

        settings = await self.bot.starboard_repo.get_settings(payload.guild_id)
        if not settings or not settings.enabled or not settings.channel_id:
            return

        payload_emoji_str = str(payload.emoji)
        if payload_emoji_str != settings.emoji and payload.emoji.name != settings.emoji:
            return

        if payload.channel_id == settings.channel_id:
            return

        existing_entry = await self.bot.starboard_repo.get_entry(payload.guild_id, payload.message_id)
        if not existing_entry:
            return

        try:
            channel = self.bot.get_channel(payload.channel_id) or await self.bot.fetch_channel(payload.channel_id)
            if not isinstance(channel, discord.TextChannel):
                return
            message = await channel.fetch_message(payload.message_id)
            matching_reaction = next(
                (r for r in message.reactions if str(r.emoji) == settings.emoji or r.emoji == settings.emoji),
                None,
            )
            count = matching_reaction.count if matching_reaction else 0
        except (discord.NotFound, discord.Forbidden):
            count = 0

        starboard_channel = self.bot.get_channel(settings.channel_id)
        if not starboard_channel:
            try:
                starboard_channel = await self.bot.fetch_channel(settings.channel_id)
            except Exception:
                return

        if not isinstance(starboard_channel, discord.TextChannel):
            return

        try:
            if count < settings.threshold:
                # Remove from starboard when stars drop below threshold
                try:
                    sb_msg = await starboard_channel.fetch_message(existing_entry.starboard_message_id)
                    await sb_msg.delete()
                except discord.NotFound:
                    pass
                await self.bot.starboard_repo.delete_entry(payload.guild_id, payload.message_id)
            else:
                # Update with lowered count
                header = f"{settings.emoji} **{count}** | {channel.mention}"
                embed = self._build_starboard_embed(message, settings)
                sb_msg = await starboard_channel.fetch_message(existing_entry.starboard_message_id)
                await sb_msg.edit(content=header, embed=embed)
                existing_entry.star_count = count
                await self.bot.starboard_repo.save_entry(existing_entry)
        except Exception as err:
            logger.debug("Starboard reaction remove sync error: %s", err)

    @commands.Cog.listener()
    async def on_raw_message_delete(self, payload: discord.RawMessageDeleteEvent) -> None:
        if not payload.guild_id or not hasattr(self.bot, "starboard_repo") or not self.bot.starboard_repo:
            return

        existing_entry = await self.bot.starboard_repo.get_entry(payload.guild_id, payload.message_id)
        if not existing_entry:
            return

        settings = await self.bot.starboard_repo.get_settings(payload.guild_id)
        if not settings or not settings.channel_id:
            return

        try:
            sb_channel = self.bot.get_channel(settings.channel_id) or await self.bot.fetch_channel(settings.channel_id)
            if isinstance(sb_channel, discord.TextChannel):
                sb_msg = await sb_channel.fetch_message(existing_entry.starboard_message_id)
                await sb_msg.delete()
        except Exception:
            pass
        finally:
            await self.bot.starboard_repo.delete_entry(payload.guild_id, payload.message_id)

    # ══════════════════════════════════════════════════════════════════════════
    # Commands
    # ══════════════════════════════════════════════════════════════════════════

    @app_commands.command(name="setup", description="Configure server Starboard channel and reaction threshold.")
    @app_commands.describe(
        channel="Channel where starred messages will be showcased",
        threshold="Minimum star reactions required before pinning (default: 3)",
        emoji="Reaction emoji to watch (default: ⭐)",
        self_star="Allow authors to star their own messages (default: False)",
    )
    @app_commands.default_permissions(administrator=True)
    async def starboard_setup(
        self,
        interaction: discord.Interaction,
        channel: discord.TextChannel,
        threshold: int = 3,
        emoji: str = "⭐",
        self_star: bool = False,
    ) -> None:
        if not interaction.guild:
            await interaction.response.send_message("This command can only be used in a server.", ephemeral=True)
            return
        if not interaction.user.guild_permissions.administrator and interaction.user.id != interaction.guild.owner_id:
            await interaction.response.send_message("Administrator permission required.", ephemeral=True)
            return

        if threshold < 1:
            await interaction.response.send_message("Threshold must be at least 1.", ephemeral=True)
            return

        settings = StarboardSettings(
            guild_id=interaction.guild.id,
            enabled=True,
            channel_id=channel.id,
            threshold=threshold,
            emoji=emoji,
            self_star=self_star,
        )
        if hasattr(self.bot, "starboard_repo") and self.bot.starboard_repo:
            await self.bot.starboard_repo.upsert_settings(settings)

        embed = EmbedBuilder.success(
            title="⭐ Starboard Configured",
            description=(
                f"**Channel:** {channel.mention}\n"
                f"**Threshold:** `{threshold}` reactions\n"
                f"**Emoji:** {emoji}\n"
                f"**Self-Starring:** `{'Allowed' if self_star else 'Ignored'}`\n"
                f"**Status:** `Active`"
            ),
        )
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="toggle", description="Enable or disable the Starboard pinboard system.")
    @app_commands.describe(enabled="Whether Starboard is active")
    @app_commands.default_permissions(administrator=True)
    async def starboard_toggle(self, interaction: discord.Interaction, enabled: bool) -> None:
        if not interaction.guild:
            await interaction.response.send_message("This command can only be used in a server.", ephemeral=True)
            return
        if not interaction.user.guild_permissions.administrator and interaction.user.id != interaction.guild.owner_id:
            await interaction.response.send_message("Administrator permission required.", ephemeral=True)
            return

        if not hasattr(self.bot, "starboard_repo") or not self.bot.starboard_repo:
            await interaction.response.send_message("Starboard repository unavailable.", ephemeral=True)
            return

        current = await self.bot.starboard_repo.get_settings(interaction.guild.id)
        if not current:
            await interaction.response.send_message("Starboard is not configured yet. Run `/starboard setup` first.", ephemeral=True)
            return

        current.enabled = enabled
        await self.bot.starboard_repo.upsert_settings(current)
        status_text = "**ENABLED**" if enabled else "**DISABLED**"
        await interaction.response.send_message(f"⭐ Starboard is now {status_text}.", ephemeral=True)

    @app_commands.command(name="status", description="View current Starboard configuration.")
    @app_commands.default_permissions(administrator=True)
    async def starboard_status(self, interaction: discord.Interaction) -> None:
        if not interaction.guild:
            await interaction.response.send_message("This command can only be used in a server.", ephemeral=True)
            return

        if not hasattr(self.bot, "starboard_repo") or not self.bot.starboard_repo:
            await interaction.response.send_message("Starboard repository unavailable.", ephemeral=True)
            return

        settings = await self.bot.starboard_repo.get_settings(interaction.guild.id)
        if not settings:
            await interaction.response.send_message("ℹ️ Starboard is not configured for this server. Use `/starboard setup`.", ephemeral=True)
            return

        chan = interaction.guild.get_channel(settings.channel_id)
        embed = EmbedBuilder.info(
            title="⭐ Starboard Configuration",
            description=(
                f"**Status:** {'🟢 Active' if settings.enabled else '🔴 Disabled'}\n"
                f"**Showcase Channel:** {chan.mention if chan else f'`ID: {settings.channel_id}`'}\n"
                f"**Reaction Threshold:** `{settings.threshold}` {settings.emoji}\n"
                f"**Watched Emoji:** {settings.emoji}\n"
                f"**Allow Self-Star:** `{'Yes' if settings.self_star else 'No'}`\n"
            ),
        )
        await interaction.response.send_message(embed=embed)

    @commands.group(name="starboard", invoke_without_command=True)
    @commands.has_permissions(administrator=True)
    async def starboard_prefix(self, ctx: commands.Context) -> None:
        """Starboard prefix command group."""
        await ctx.send("Usage: `!starboard <setup|toggle|status>` or use slash `/starboard`.")

    @starboard_prefix.command(name="status")
    @commands.has_permissions(administrator=True)
    async def starboard_prefix_status(self, ctx: commands.Context) -> None:
        if not hasattr(self.bot, "starboard_repo") or not self.bot.starboard_repo:
            await ctx.send("Starboard repository unavailable.")
            return
        settings = await self.bot.starboard_repo.get_settings(ctx.guild.id)
        if not settings:
            await ctx.send("Starboard is not configured. Use `/starboard setup`.")
            return
        await ctx.send(f"⭐ Starboard: {'Active' if settings.enabled else 'Disabled'}, Channel: <#{settings.channel_id}>, Threshold: {settings.threshold} {settings.emoji}")


async def setup(bot: "DeathBot") -> None:
    """Setup hook to register the Starboard cog."""
    await bot.add_cog(Starboard(bot))
