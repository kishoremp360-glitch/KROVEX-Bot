from __future__ import annotations

import logging
from typing import Optional

import discord
from discord.ext import commands

logger = logging.getLogger("death_bot.cogs.mention_notify")


class MentionReplyModal(discord.ui.Modal, title="Reply to Mention"):
    reply_text = discord.ui.TextInput(
        label="Your Reply",
        style=discord.TextStyle.paragraph,
        placeholder="Type your reply to send back to the channel...",
        max_length=1500,
        required=True,
    )

    def __init__(self, bot: commands.Bot, guild_id: int, channel_id: int, message_id: int) -> None:
        super().__init__()
        self.bot = bot
        self.guild_id = guild_id
        self.channel_id = channel_id
        self.message_id = message_id

    async def on_submit(self, interaction: discord.Interaction) -> None:
        guild = self.bot.get_guild(self.guild_id)
        if guild is None:
            await interaction.response.send_message("That server is no longer accessible.", ephemeral=True)
            return

        channel = guild.get_channel(self.channel_id)
        if channel is None or not isinstance(channel, discord.abc.Messageable):
            await interaction.response.send_message("That channel is no longer accessible.", ephemeral=True)
            return

        member = guild.get_member(interaction.user.id)
        if member is None:
            await interaction.response.send_message("You are no longer a member of that server.", ephemeral=True)
            return

        perms = channel.permissions_for(member)  # type: ignore[arg-type]
        if not perms.view_channel or not perms.send_messages:
            await interaction.response.send_message("You do not have permission to send messages in that channel.", ephemeral=True)
            return

        content = f"**{member.display_name}** (via KROVEX Secure DM): {self.reply_text.value}"
        try:
            ref = discord.MessageReference(message_id=self.message_id, channel_id=self.channel_id, fail_if_not_exists=False)
            await channel.send(content=content, reference=ref, allowed_mentions=discord.AllowedMentions.none())
            await interaction.response.send_message(f"Reply sent to {channel.mention}.", ephemeral=True)  # type: ignore[attr-defined]
        except discord.HTTPException as exc:
            await interaction.response.send_message(f"Failed to send reply: {exc}", ephemeral=True)


class MentionNotifyView(discord.ui.LayoutView):
    def __init__(
        self,
        guild_name: str,
        guild_icon_url: Optional[str],
        author_mention: str,
        channel_path: str,
        snippet: str,
        jump_url: str,
        guild_id: int,
        channel_id: int,
        message_id: int,
    ) -> None:
        super().__init__(timeout=None)

        header_text = discord.ui.TextDisplay(f"## KROVEX Notification : {guild_name}")
        if guild_icon_url:
            header: discord.ui.Item = discord.ui.Section(
                header_text,
                accessory=discord.ui.Thumbnail(media=guild_icon_url),
            )
        else:
            header = header_text

        body = discord.ui.TextDisplay(
            f"## Tagged By: {author_mention}\n"
            f"**Channel:** {channel_path}\n"
            f"**Message:** {snippet}"
        )

        actions = discord.ui.ActionRow(
            discord.ui.Button(
                label="Go to channel",
                style=discord.ButtonStyle.link,
                url=jump_url,
            ),
            discord.ui.Button(
                label="Reply",
                style=discord.ButtonStyle.secondary,
                custom_id=f"krovex_mn_reply:{guild_id}:{channel_id}:{message_id}",
            ),
            discord.ui.Button(
                label="Block Server Messages",
                style=discord.ButtonStyle.secondary,
                custom_id=f"krovex_mn_block:{guild_id}",
            ),
        )

        footer = discord.ui.TextDisplay("-# KROVEX Secure DM")

        container = discord.ui.Container(
            header,
            discord.ui.Separator(),
            body,
            actions,
            footer,
            accent_color=discord.Color(0x8B5CF6),
        )
        self.add_item(container)


class MentionNotifyCog(commands.Cog, name="MentionNotify"):
    """Sends KROVEX Mention Alert DMs when a user is mentioned in a server."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self._table_ready = False
        self._sent_cache: set[tuple[int, int]] = set()

    async def _ensure_table(self) -> None:
        if self._table_ready:
            return
        db = getattr(self.bot, "db", None)
        if db is None:
            return
        try:
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS mention_notify_blocked (
                    user_id INTEGER NOT NULL,
                    guild_id INTEGER NOT NULL,
                    PRIMARY KEY (user_id, guild_id)
                )
                """
            )
            self._table_ready = True
        except Exception as exc:
            logger.debug("Failed to ensure mention_notify_blocked table: %s", exc)

    async def _is_blocked(self, user_id: int, guild_id: int) -> bool:
        await self._ensure_table()
        db = getattr(self.bot, "db", None)
        if db is None:
            return False
        try:
            row = await db.fetchone(
                "SELECT 1 FROM mention_notify_blocked WHERE user_id = ? AND guild_id = ?",
                (user_id, guild_id),
            )
            return row is not None
        except Exception:
            return False

    async def _set_blocked(self, user_id: int, guild_id: int, blocked: bool) -> None:
        await self._ensure_table()
        db = getattr(self.bot, "db", None)
        if db is None:
            return
        if blocked:
            await db.execute(
                "INSERT OR IGNORE INTO mention_notify_blocked (user_id, guild_id) VALUES (?, ?)",
                (user_id, guild_id),
            )
        else:
            await db.execute(
                "DELETE FROM mention_notify_blocked WHERE user_id = ? AND guild_id = ?",
                (user_id, guild_id),
            )

    @commands.Cog.listener()
    async def on_guild_join(self, guild: discord.Guild) -> None:
        """Send a KROVEX Components v2 welcome card when added to a server."""
        target_channel: Optional[discord.TextChannel] = None
        if guild.system_channel and guild.system_channel.permissions_for(guild.me).send_messages:
            target_channel = guild.system_channel
        else:
            for ch in guild.text_channels:
                if ch.permissions_for(guild.me).send_messages:
                    target_channel = ch
                    break
        if target_channel is None:
            return

        bot_mention = self.bot.user.mention if self.bot.user else "@KROVEX"
        icon_url = str(guild.icon.url) if guild.icon else None

        header_text = discord.ui.TextDisplay(
            f"**Thank you for choosing KROVEX!**\n"
            f"✅ {bot_mention} has been successfully added to `{guild.name}`\n\n"
            f"You are a valued member! Thank you for your support. You can report any "
            f"issues at our Support Server or configure your server from the Dashboard."
        )
        header: discord.ui.Item = (
            discord.ui.Section(header_text, accessory=discord.ui.Thumbnail(media=icon_url))
            if icon_url
            else header_text
        )

        actions = discord.ui.ActionRow(
            discord.ui.Button(
                label="Support Server",
                style=discord.ButtonStyle.link,
                url="https://krovex-web.onrender.com/support",
            ),
            discord.ui.Button(
                label="Dashboard",
                style=discord.ButtonStyle.link,
                url="https://krovex-web.onrender.com/dashboard",
            ),
        )

        container = discord.ui.Container(
            header,
            actions,
            discord.ui.Separator(),
            discord.ui.TextDisplay("-# KROVEX is Unbeatable"),
            accent_color=discord.Color(0x8B5CF6),
        )
        view = discord.ui.LayoutView(timeout=None)
        view.add_item(container)
        try:
            await target_channel.send(view=view)
        except Exception:
            pass

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot or message.guild is None or not message.mentions:
            return

        seen: set[int] = set()
        targets: list[discord.Member] = []
        for m in message.mentions:
            if isinstance(m, discord.Member) and not m.bot and m.id != message.author.id and m.id not in seen:
                seen.add(m.id)
                targets.append(m)

        if not targets:
            return

        category_name = getattr(getattr(message.channel, "category", None), "name", None)
        channel_mention = getattr(message.channel, "mention", f"#{message.channel}")
        channel_path = f"{category_name} › {message.guild.name} › {channel_mention}" if category_name else f"{message.guild.name} › {channel_mention}"

        raw_content = (message.content or "").strip()
        if not raw_content and message.attachments:
            raw_content = f"[{len(message.attachments)} attachment(s)]"
        exact_msg = (raw_content[:1000] + "…") if len(raw_content) > 1000 else (raw_content or "[Embed / Media]")
        icon_url = str(message.guild.icon.url) if message.guild.icon else None
        author_avatar = str(message.author.display_avatar.url) if getattr(message.author, "display_avatar", None) else None

        for member in targets:
            try:
                if (message.id, member.id) in self._sent_cache:
                    continue
                if not message.channel.permissions_for(member).view_channel:  # type: ignore[arg-type]
                    continue
                if await self._is_blocked(member.id, message.guild.id):
                    continue

                if len(self._sent_cache) > 5000:
                    self._sent_cache.clear()
                self._sent_cache.add((message.id, member.id))

                embed = discord.Embed(
                    title="⚡ NEW MENTION",
                    color=discord.Color(0x8B5CF6),
                    timestamp=message.created_at,
                )
                embed.set_author(
                    name=f"{message.author.display_name} (@{message.author.name})",
                    icon_url=author_avatar,
                )
                if icon_url:
                    embed.set_thumbnail(url=icon_url)
                embed.add_field(
                    name="Mentioned User",
                    value=f"{member.display_name} (`@{member.name}`) {member.mention}",
                    inline=False,
                )
                embed.add_field(name="Server", value=message.guild.name[:256], inline=True)
                embed.add_field(
                    name="Channel",
                    value=f"#{getattr(message.channel, 'name', 'channel')} ({message.channel.mention})",
                    inline=True,
                )
                embed.add_field(name="Original Message", value=exact_msg, inline=False)
                if message.attachments:
                    att_lines = "\n".join(f"[{a.filename}]({a.url})" for a in message.attachments[:5])
                    embed.add_field(name="Attachments", value=att_lines[:1024], inline=False)
                embed.add_field(name="Direct Link", value=f"[Jump to Message]({message.jump_url})", inline=False)
                embed.set_footer(text="KROVEX • MENTION ALERT")

                view = discord.ui.View(timeout=None)
                view.add_item(discord.ui.Button(label="Go to channel", style=discord.ButtonStyle.link, url=message.jump_url))
                view.add_item(discord.ui.Button(label="Reply", style=discord.ButtonStyle.secondary, custom_id=f"krovex_mn_reply:{message.guild.id}:{message.channel.id}:{message.id}"))
                view.add_item(discord.ui.Button(label="Block Server Messages", style=discord.ButtonStyle.secondary, custom_id=f"krovex_mn_block:{message.guild.id}"))

                await member.send(embed=embed, view=view)
            except (discord.Forbidden, discord.HTTPException):
                continue

    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction) -> None:
        if interaction.type != discord.InteractionType.component or not interaction.data:
            return
        custom_id = str(interaction.data.get("custom_id", ""))
        if custom_id.startswith("krovex_mn_reply:"):
            parts = custom_id.split(":")
            if len(parts) == 4:
                try:
                    guild_id, channel_id, message_id = int(parts[1]), int(parts[2]), int(parts[3])
                    await interaction.response.send_modal(MentionReplyModal(self.bot, guild_id, channel_id, message_id))
                except ValueError:
                    await interaction.response.send_message("Invalid reply target.", ephemeral=True)
        elif custom_id.startswith("krovex_mn_block:"):
            parts = custom_id.split(":")
            if len(parts) == 2:
                try:
                    guild_id = int(parts[1])
                    await self._set_blocked(interaction.user.id, guild_id, True)
                    await interaction.response.send_message(
                        "Blocked mention DM notifications from this server. Use `/mentionnotify unblock` in that server to re-enable.",
                        ephemeral=True,
                    )
                except ValueError:
                    await interaction.response.send_message("Invalid server target.", ephemeral=True)

    @commands.hybrid_group(name="mentionalert", description="Manage KROVEX Mention Alert DM notifications.")
    async def mentionalert(self, ctx: commands.Context) -> None:
        if ctx.invoked_subcommand is None:
            blocked = await self._is_blocked(ctx.author.id, ctx.guild.id) if ctx.guild else False
            state = "blocked" if blocked else "enabled"
            await ctx.send(f"KROVEX Mention Alert DMs for this server are currently **{state}**.", ephemeral=True)

    @mentionalert.command(name="unblock", description="Re-enable KROVEX Mention Alert DMs for this server.")
    async def mentionalert_unblock(self, ctx: commands.Context) -> None:
        if ctx.guild is None:
            await ctx.send("Run this command inside the server you want to unblock.", ephemeral=True)
            return
        await self._set_blocked(ctx.author.id, ctx.guild.id, False)
        await ctx.send("KROVEX Secure DM mention notifications are now **enabled** for this server.", ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    if bot.get_cog("MentionNotify") is None:
        await bot.add_cog(MentionNotifyCog(bot))
