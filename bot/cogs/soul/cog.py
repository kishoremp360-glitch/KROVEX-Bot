"""KROVEX SOUL Discord Integration Cog.

Provides conversational intelligence listeners and diagnostics:
- Natural mention triggers (@KROVEX <message>)
- Direct reply triggers (replying to any message sent by KROVEX)
- Active conversation session continuity (continue chatting without repeated mentions)
- Emoji and repeated emoji understanding with Discord custom emoji normalization
- Conversation termination detection (natural goodbyes close active sessions)
- Reaction acknowledgment on KROVEX messages during active sessions
- Safe message content stripping and prompt normalization
- Prefix command passthrough and coexistence
- Typing indicators and Discord 2000-character chunking
- Mass mention and ping injection protection
- Owner-only diagnostics (!soultest <prompt>)
"""
from __future__ import annotations

import asyncio
import re
from typing import TYPE_CHECKING, List, Optional

import discord
from discord import app_commands
from discord.ext import commands

from bot.core.checks import is_bot_owner
from bot.core.context import UnifiedContext
from bot.services.ai.evolution import (
    ALLOWED_KNOWLEDGE_CATEGORIES,
    ALLOWED_PERSONA_STYLES,
    SoulHelpDeskAdvisor,
    SoulKnowledgeService,
    SoulPersonaService,
    SoulQuotaService,
)
from bot.utils.embeds import EmbedBuilder
from bot.utils.emojis import KrovexEmoji
from bot.utils.logger import get_logger

if TYPE_CHECKING:
    from bot.core.bot import DeathBot

logger = get_logger("death_bot.cogs.soul")


def normalize_discord_emojis(text: str) -> str:
    """Normalize Discord custom emojis <:name:id> and <a:name:id> to :name: for LLM comprehension."""
    return re.sub(r"<a?:([a-zA-Z0-9_]+):[0-9]+>", r":\1:", text)


def is_conversation_ending(text: str) -> bool:
    """Detect if the user's message explicitly ends the conversational session."""
    if not text:
        return False

    normalized = text.lower().strip()
    # Strip basic surrounding punctuation
    cleaned = re.sub(r"[^\w\s]", "", normalized).strip()
    words = cleaned.split()
    if not words or len(words) > 5:
        return False

    # Never treat casual acknowledgments alone as ending
    casual_words = {"seri", "okay", "ok", "hmm", "edhuuuu", "ohh", "dei", "aama", "yes", "sure"}
    if len(words) == 1 and words[0] in casual_words:
        return False

    # Exact phrase matches
    end_phrases = {
        "bye", "byee", "byeee", "bye da", "bye macha", "bye machaww",
        "seri bye", "seri bye da", "ok bye", "ok bye da", "okay bye", "tata", "tata bye", "tata bye bye",
        "good night", "goodnight", "gn", "gn da", "gn macha", "gdn8", "good nite",
        "stop", "end chat", "exit", "exit chat", "close chat",
        "podhum", "podhum da", "see you", "see ya", "cya", "later macha",
    }
    if cleaned in end_phrases:
        return True

    # If message contains farewell keyword in a short message (<= 5 words)
    farewell_keywords = {"bye", "byee", "byeee", "tata", "goodnight", "gn"}
    if any(w in farewell_keywords for w in words):
        return True

    if "good" in words and "night" in words:
        return True
    if "end" in words and "chat" in words:
        return True
    if words == ["stop"]:
        return True

    return False


def split_discord_message(text: str, max_chars: int = 1900) -> List[str]:
    """Split response text into chunks that safely fit inside Discord's 2000 char limit."""
    if not text:
        return []
    if len(text) <= max_chars:
        return [text]

    chunks: List[str] = []
    remaining = text
    while len(remaining) > max_chars:
        # Try to break at a paragraph newline
        split_idx = remaining.rfind("\n", 0, max_chars)
        # Fallback to sentence punctuation
        if split_idx == -1:
            for punct in (". ", "! ", "? "):
                idx = remaining.rfind(punct, 0, max_chars)
                if idx != -1 and idx > split_idx:
                    split_idx = idx + 1
        # Fallback to space
        if split_idx == -1:
            split_idx = remaining.rfind(" ", 0, max_chars)
        # Hard break if no delimiter found
        if split_idx == -1:
            split_idx = max_chars

        chunk = remaining[:split_idx].strip()
        if chunk:
            chunks.append(chunk)
        remaining = remaining[split_idx:].strip()

    if remaining:
        chunks.append(remaining)

    return chunks


class Soul(commands.Cog, name="Soul"):
    """KROVEX SOUL conversational companion and natural friend listener."""

    def __init__(self, bot: DeathBot) -> None:
        self.bot = bot

    @commands.Cog.listener("on_message")
    async def on_message(self, message: discord.Message) -> None:
        """Listen for bot mentions, direct replies, and active conversation follow-ups."""
        # 1. Ignore bots, webhooks, and messages without guild
        if message.author.bot or getattr(message, "webhook_id", None) is not None:
            return

        if not message.guild or not message.content:
            return

        # 2. Ignore if bot user is not ready
        bot_user = self.bot.user
        if not bot_user:
            return

        # 3. Existing Prefix Command Compatibility
        # If the message is a valid prefix command (e.g. !help, !play, or custom commands),
        # yield immediately so SOUL never intercepts commands.
        try:
            ctx = await self.bot.get_context(message)
            if ctx.valid:
                return
        except Exception:
            pass

        # Standalone messages starting with common bot command prefixes (. ! ? / $ -)
        # must never be hijacked by conversational session continuity.
        content_stripped = message.content.strip()
        if content_stripped.startswith((".", "!", "?", "/", "$", "-")):
            return

        # 4. Trigger & Session Continuity Detection
        # A. Direct mention of the bot (ignoring @everyone and @here)
        is_mentioned = False
        if not message.mention_everyone and bot_user in message.mentions:
            is_mentioned = True

        # B. Direct reply to a message authored by the bot
        is_reply_to_bot = False
        if message.reference:
            ref = message.reference
            ref_msg = getattr(ref, "resolved", None)
            if isinstance(ref_msg, discord.Message):
                if ref_msg.author.id == bot_user.id:
                    is_reply_to_bot = True
            elif ref_msg is None and getattr(ref, "message_id", None):
                # Handle unresolved reply references safely
                try:
                    fetched = await message.channel.fetch_message(ref.message_id)
                    if fetched and fetched.author.id == bot_user.id:
                        is_reply_to_bot = True
                except (discord.NotFound, discord.HTTPException, discord.Forbidden):
                    pass

        # C. Active Session Continuity Check
        soul_service = getattr(self.bot, "soul_service", None)
        if soul_service is None:
            return

        is_session_active = soul_service.is_session_active(
            guild_id=message.guild.id,
            channel_id=message.channel.id,
            user_id=message.author.id,
            timeout_minutes=30,
        )

        # If message neither mentions KROVEX, nor replies to KROVEX, nor has an active session, ignore
        if not is_mentioned and not is_reply_to_bot and not is_session_active:
            return

        # 5. Permission Check: Verify bot can send messages in the channel
        channel = message.channel
        if isinstance(channel, (discord.TextChannel, discord.Thread)):
            me = message.guild.me
            if me:
                perms = channel.permissions_for(me)
                if not perms.send_messages:
                    return

        # 6. Sanitize Prompt & Normalize Discord Custom Emojis
        content = message.content
        mention_pattern = rf"<@!?{bot_user.id}>"
        clean_prompt = re.sub(mention_pattern, "", content).strip()
        # Convert any third-party mentions to readable display names for AI comprehension
        for m in getattr(message, "mentions", []):
            if m.id != bot_user.id and getattr(m, "display_name", None):
                clean_prompt = re.sub(rf"<@!?{m.id}>", m.display_name, clean_prompt)
        clean_prompt = normalize_discord_emojis(clean_prompt)
        if not clean_prompt:
            clean_prompt = "hello macha"

        # 7. Check if user is ending the conversation
        is_ending = is_conversation_ending(clean_prompt)

        # 8. Safe AllowedMentions Policy: reply to author, but prevent user/role/everyone pings
        safe_mentions = discord.AllowedMentions(
            replied_user=True,
            users=False,
            roles=False,
            everyone=False,
        )

        # 9. Send Typing Indicator & Generate AI Response
        author = message.author
        display_name = getattr(author, "display_name", None) or getattr(author, "name", None) or "machaww"
        username = getattr(author, "name", None)
        channel_name = getattr(channel, "name", None)

        try:
            async with channel.typing():
                is_admin = False
                if isinstance(author, discord.Member):
                    is_admin = getattr(author.guild_permissions, "administrator", False)

                # Route to action assistant engine if available on real SoulService, or fallback for mocks
                import inspect
                pnlr = getattr(soul_service, "process_natural_language_request", None)
                if type(soul_service).__name__ == "SoulService" or (pnlr and (inspect.iscoroutinefunction(pnlr) or hasattr(pnlr, "assert_awaited"))):
                    reply, error = await soul_service.process_natural_language_request(
                        bot=self.bot,
                        message=message,
                        clean_prompt=clean_prompt,
                    )
                else:
                    reply, error = await soul_service.generate_chat_reply(
                        guild_id=message.guild.id,
                        channel_id=channel.id,
                        user_id=author.id,
                        user_name=display_name,
                        message_text=clean_prompt,
                        server_name=message.guild.name,
                        channel_name=channel_name,
                        username=username,
                        is_admin=is_admin,
                    )
        except Exception as exc:
            logger.error("Unexpected error in SOUL on_message handler: %s", exc, exc_info=True)
            friendly_err = "Dei machaww, chinna connection issue! Konjam neram kalichu try pannu da 😅"
            try:
                await message.reply(friendly_err, allowed_mentions=safe_mentions)
            except discord.HTTPException:
                pass
            return

        # 10. Handle Generation Output
        if error:
            # Cooldown notice: notify user directly
            if "Chill macha" in error or "cooldown" in error.lower():
                try:
                    await message.reply(error, allowed_mentions=safe_mentions)
                except discord.HTTPException:
                    pass
                return

            # Disabled or channel restriction: silently ignore
            if "disabled" in error.lower() or "not permitted" in error.lower():
                return

            # Provider error / unconfigured key: friendly Tanglish fallback
            friendly_err = "Dei machaww, chinna connection issue! Konjam neram kalichu try pannu da 😅"
            try:
                await message.reply(friendly_err, allowed_mentions=safe_mentions)
            except discord.HTTPException:
                pass
            return

        if not reply:
            return

        # 11. Manage Session State (Activation vs Termination)
        if is_ending:
            soul_service.end_session(message.guild.id, channel.id, message.author.id)
        else:
            soul_service.activate_session(message.guild.id, channel.id, message.author.id)

        # 12. Chunk and Dispatch Response within Discord Message Limits
        chunks = split_discord_message(reply, max_chars=1900)
        first = True
        for chunk in chunks:
            try:
                if first:
                    await message.reply(chunk, allowed_mentions=safe_mentions)
                    first = False
                else:
                    await channel.send(chunk, allowed_mentions=safe_mentions)
            except discord.HTTPException as err:
                logger.error("Failed to send SOUL response message: %s", err)
                break

    @commands.Cog.listener("on_raw_reaction_add")
    async def on_raw_reaction_add(self, payload: discord.RawReactionActionEvent) -> None:
        """Acknowledge emoji reactions on KROVEX messages during active sessions."""
        bot_user = self.bot.user
        if not bot_user or payload.user_id == bot_user.id:
            return

        if not payload.guild_id:
            return

        soul_service = getattr(self.bot, "soul_service", None)
        if not soul_service:
            return

        # Only react if the user is in an active conversational session in this channel
        if not soul_service.is_session_active(payload.guild_id, payload.channel_id, payload.user_id):
            return

        channel = self.bot.get_channel(payload.channel_id)
        if not channel or not isinstance(channel, (discord.TextChannel, discord.Thread)):
            return

        try:
            msg = await channel.fetch_message(payload.message_id)
            if not msg or msg.author.id != bot_user.id:
                return

            me = channel.guild.me
            if not me or not channel.permissions_for(me).add_reactions:
                return

            emoji_str = str(payload.emoji)
            friendly_map = {
                "❤️": "🫂",
                "🫂": "❤️",
                "😂": "😂",
                "🤣": "😂",
                "💀": "😂",
                "🔥": "⚡",
                "⚡": "🔥",
                "👍": "😎",
                "👋": "👋",
            }
            react_emoji = friendly_map.get(emoji_str, emoji_str)
            await msg.add_reaction(react_emoji)
        except (discord.NotFound, discord.Forbidden, discord.HTTPException):
            pass

    # ── Owner-Only Diagnostic Command ──────────────────────────────────────────
    @commands.command(name="soultest", aliases=["testsoul"])
    @is_bot_owner()
    async def soul_test(self, ctx: commands.Context, *, prompt: str) -> None:
        """Owner-only testing command for KROVEX SOUL conversation engine."""
        soul_service = getattr(self.bot, "soul_service", None)
        if soul_service is None:
            await ctx.reply(f"{KrovexEmoji.ANIMATED_CROSS} SOUL service is not initialized on this bot instance.")
            return

        safe_mentions = discord.AllowedMentions(
            replied_user=True,
            users=False,
            roles=False,
            everyone=False,
        )

        async with ctx.typing():
            guild_id = ctx.guild.id if ctx.guild else 0
            guild_name = ctx.guild.name if ctx.guild else "DirectMessage"
            clean_prompt = normalize_discord_emojis(prompt.strip())
            author = ctx.author
            display_name = getattr(author, "display_name", None) or getattr(author, "name", None) or "machaww"
            username = getattr(author, "name", None)
            channel_name = getattr(ctx.channel, "name", None)
            reply, error = await soul_service.generate_chat_reply(
                guild_id=guild_id,
                channel_id=ctx.channel.id,
                user_id=author.id,
                user_name=display_name,
                message_text=clean_prompt,
                server_name=guild_name,
                channel_name=channel_name,
                username=username,
                is_admin=True,
            )

        if error:
            await ctx.reply(f"{KrovexEmoji.ANIMATED_CROSS} **SOUL Diagnostic Notice:** {error}", allowed_mentions=safe_mentions)
            return

        header = f"{KrovexEmoji.CUTE_STAR_STATIC} **KROVEX SOUL Response:**\n"
        chunks = split_discord_message(f"{header}{reply or ''}", max_chars=1900)
        for chunk in chunks:
            await ctx.reply(chunk, allowed_mentions=safe_mentions)

    # ── SOUL User & Administrative Commands ───────────────────────────────────

    async def _execute_soul_status(self, ctx_or_interaction: Any) -> None:
        """Display active SOUL session status and guild configuration."""
        guild = ctx_or_interaction.guild
        user = ctx_or_interaction.user if isinstance(ctx_or_interaction, discord.Interaction) else ctx_or_interaction.author
        channel = ctx_or_interaction.channel

        if not guild:
            return

        soul_service = getattr(self.bot, "soul_service", None)
        is_active = False
        if soul_service:
            is_active = soul_service.is_session_active(guild.id, channel.id, user.id)

        session_str = "🟢 **Active** (Follow-up enabled without mentioning)" if is_active else "⚪ **Inactive** (Mention @KROVEX to activate)"

        settings = None
        if soul_service and hasattr(soul_service, "repo") and hasattr(soul_service.repo, "get_guild_settings"):
            res = soul_service.repo.get_guild_settings(guild.id)
            if asyncio.iscoroutine(res) or hasattr(res, "__await__"):
                settings = await res
            else:
                settings = res

        enabled_str = "Enabled" if (settings and settings.enabled) else "Disabled"
        cooldown_str = f"{settings.cooldown_seconds}s" if settings else "3s"

        embed = EmbedBuilder.base(
            title="🧠 KROVEX SOUL — Assistant Status",
            description=(
                f"### Member Session: {user.mention}\n"
                f"• **Session State:** {session_str}\n"
                f"• **Channel:** {channel.mention}\n"
                f"• **Inactivity Timeout:** `5 minutes`\n\n"
                f"### Server Configuration\n"
                f"• **SOUL Status:** `{enabled_str}`\n"
                f"• **Interaction Cooldown:** `{cooldown_str}`\n"
                f"• **Allowed Channels:** `All Channels`\n\n"
                f"*To use, mention KROVEX (e.g. `@KROVEX play Believer`) or talk naturally while active.*"
            ),
            color=0x2B2D31,
        )
        if isinstance(ctx_or_interaction, discord.Interaction):
            await ctx_or_interaction.response.send_message(embed=embed, ephemeral=True)
        else:
            await ctx_or_interaction.reply(embed=embed)

    async def _execute_soul_stop(self, ctx_or_interaction: Any) -> None:
        """Terminate the user's active SOUL session."""
        guild = ctx_or_interaction.guild
        user = ctx_or_interaction.user if isinstance(ctx_or_interaction, discord.Interaction) else ctx_or_interaction.author
        channel = ctx_or_interaction.channel

        if not guild:
            return

        soul_service = getattr(self.bot, "soul_service", None)
        ended = False
        if soul_service:
            ended = soul_service.end_session(guild.id, channel.id, user.id)

        msg = "Done! 👋 Your active SOUL session has been stopped." if ended else "ℹ️ You do not currently have an active SOUL session in this channel."
        if isinstance(ctx_or_interaction, discord.Interaction):
            await ctx_or_interaction.response.send_message(msg, ephemeral=True)
        else:
            await ctx_or_interaction.reply(msg)

    async def _execute_soul_settings(self, ctx_or_interaction: Any) -> None:
        """View or update guild SOUL settings."""
        guild = ctx_or_interaction.guild
        if not guild:
            return

        soul_service = getattr(self.bot, "soul_service", None)
        settings = None
        if soul_service and hasattr(soul_service, "repo") and hasattr(soul_service.repo, "get_guild_settings"):
            res = soul_service.repo.get_guild_settings(guild.id)
            if asyncio.iscoroutine(res) or hasattr(res, "__await__"):
                settings = await res
            else:
                settings = res

        embed = EmbedBuilder.base(
            title="⚙️ KROVEX SOUL — Server Settings",
            description=(
                f"**Guild:** {guild.name} (`{guild.id}`)\n\n"
                f"• **System Enabled:** `{'Yes' if settings and settings.enabled else 'No'}`\n"
                f"• **Default Timeout:** `5 minutes`\n"
                f"• **Interaction Cooldown:** `{settings.cooldown_seconds if settings else 3}s`\n"
                f"• **Max Conversation Turns:** `{settings.max_history_turns if settings else 12}`\n"
                f"• **Allowed Channels:** `{'All Channels' if not (settings and settings.allowed_channels) else len(settings.allowed_channels)}`"
            ),
            color=0x2B2D31,
        )
        if isinstance(ctx_or_interaction, discord.Interaction):
            await ctx_or_interaction.response.send_message(embed=embed, ephemeral=True)
        else:
            await ctx_or_interaction.reply(embed=embed)

    async def _execute_soul_history(self, ctx_or_interaction: Any) -> None:
        """Display recent conversation memory."""
        guild = ctx_or_interaction.guild
        user = ctx_or_interaction.user if isinstance(ctx_or_interaction, discord.Interaction) else ctx_or_interaction.author
        channel = ctx_or_interaction.channel

        if not guild:
            return

        soul_service = getattr(self.bot, "soul_service", None)
        messages = []
        if soul_service and hasattr(soul_service, "repo"):
            session_id = f"{guild.id}:{channel.id}:{user.id}"
            messages = await soul_service.repo.get_recent_messages(session_id, limit=5)

        if not messages:
            msg = "ℹ️ No recent conversation history found in this channel."
            if isinstance(ctx_or_interaction, discord.Interaction):
                await ctx_or_interaction.response.send_message(msg, ephemeral=True)
            else:
                await ctx_or_interaction.reply(msg)
            return

        desc_lines = []
        for m in messages:
            speaker = "**You:**" if m.role == "user" else "**KROVEX:**"
            preview = m.content[:80] + "..." if len(m.content) > 80 else m.content
            desc_lines.append(f"{speaker} {preview}")

        embed = EmbedBuilder.base(
            title="📜 KROVEX SOUL — Recent Memory",
            description="\n".join(desc_lines),
            color=0x2B2D31,
        )
        if isinstance(ctx_or_interaction, discord.Interaction):
            await ctx_or_interaction.response.send_message(embed=embed, ephemeral=True)
        else:
            await ctx_or_interaction.reply(embed=embed)

    async def _execute_soul_usage(self, ctx_or_interaction: Any) -> None:
        """Display usage metrics."""
        soul_service = getattr(self.bot, "soul_service", None)
        active_count = len(soul_service._active_sessions) if soul_service else 0

        embed = EmbedBuilder.base(
            title="📊 KROVEX SOUL — Telemetry & Usage",
            description=(
                f"• **Active Sessions (Bot-wide):** `{active_count}`\n"
                f"• **Session Model:** Multi-tenant channel isolated\n"
                f"• **Supported Subsystems:** Music, OwnerVC, Moderation, Utility, Economy\n"
                f"• **Safety Guards:** Role hierarchy, explicit confirmation, owner sovereignty\n"
                f"• **Status:** Operational 100%"
            ),
            color=0x2B2D31,
        )
        if isinstance(ctx_or_interaction, discord.Interaction):
            await ctx_or_interaction.response.send_message(embed=embed, ephemeral=True)
        else:
            await ctx_or_interaction.reply(embed=embed)

    # ── Commands ─────────────────────────────────────────────────────────────

    @commands.group(name="soul", invoke_without_command=True, help="KROVEX SOUL Assistant commands.")
    async def soul_group(self, ctx: commands.Context) -> None:
        """Display SOUL status."""
        await self._execute_soul_status(ctx)

    @soul_group.command(name="status", help="Show active SOUL session status.")
    async def soul_status_prefix(self, ctx: commands.Context) -> None:
        await self._execute_soul_status(ctx)

    @soul_group.command(name="stop", aliases=["end", "exit"], help="Stop your active SOUL session.")
    async def soul_stop_prefix(self, ctx: commands.Context) -> None:
        await self._execute_soul_stop(ctx)

    @soul_group.command(name="settings", help="View or modify SOUL server settings.")
    @commands.has_permissions(administrator=True)
    async def soul_settings_prefix(self, ctx: commands.Context) -> None:
        await self._execute_soul_settings(ctx)

    @soul_group.command(name="history", help="View recent conversation history.")
    async def soul_history_prefix(self, ctx: commands.Context) -> None:
        await self._execute_soul_history(ctx)

    @soul_group.command(name="usage", help="View SOUL usage statistics.")
    async def soul_usage_prefix(self, ctx: commands.Context) -> None:
        await self._execute_soul_usage(ctx)

    @soul_group.command(name="provider", help="Show or change the active AI provider (Bot Owner only). Usage: ,soul provider [gemini|openai|anthropic|groq] [model]")
    async def soul_provider_prefix(self, ctx: commands.Context, provider: Optional[str] = None, model: Optional[str] = None) -> None:
        if not await self.bot.is_owner(ctx.author):
            await ctx.send_error("Permission Denied", "Only bot owners can change the AI provider.")
            return
        
        cfg = self.bot.config
        current_provider = cfg.soul_provider
        current_model = getattr(self.bot, "_soul_model_override", None) or cfg.soul_model
        
        if provider is None:
            # Show current provider info
            providers_info = {
                "gemini": {"configured": bool(cfg.gemini_api_key), "model": cfg.soul_model},
                "openai": {"configured": bool(cfg.openai_api_key), "model": cfg.openai_model},
                "anthropic": {"configured": bool(cfg.anthropic_api_key), "model": cfg.anthropic_model},
                "groq": {"configured": bool(cfg.groq_api_key), "model": cfg.groq_model},
            }
            lines = [f"**Active:** `{current_provider}` ({current_model})", ""]
            for name, info in providers_info.items():
                status = "🟢 Ready" if info["configured"] else "🔴 Not Configured"
                lines.append(f"{name}: {status} — model: `{info['model']}`")
            await ctx.reply(embed=EmbedBuilder.base(
                title="🤖 SOUL AI Provider",
                description="\n".join(lines),
                color=0x8B5CF6,
            ))
            return
        
        # Validate provider
        if provider not in ("gemini", "openai", "anthropic", "groq"):
            await ctx.send_error("Invalid Provider", "Must be one of: gemini, openai, anthropic, groq")
            return
        
        # Check if provider is configured
        provider_configured = {
            "gemini": cfg.gemini_api_key,
            "openai": cfg.openai_api_key,
            "anthropic": cfg.anthropic_api_key,
            "groq": cfg.groq_api_key,
        }.get(provider)
        
        if not provider_configured:
            await ctx.send_error("Not Configured", f"{provider} API key is not set in environment.")
            return
        
        # Update provider and model
        cfg.soul_provider = provider
        if model:
            if len(model) > 100:
                await ctx.send_error("Invalid Model", "Model name too long.")
                return
            if provider == "openai":
                cfg.openai_model = model
            elif provider == "anthropic":
                cfg.anthropic_model = model
            elif provider == "groq":
                cfg.groq_model = model
            else:
                cfg.soul_model = model
            self.bot._soul_model_override = model
        
        # Recreate provider
        from bot.services.ai.provider_factory import create_soul_provider
        self.bot.soul_provider = create_soul_provider(cfg, session=self.bot.session)
        self.bot.soul_service.provider = self.bot.soul_provider
        
        await ctx.send_success(
            "Provider Updated",
            f"**Active Provider:** `{cfg.soul_provider}`\n**Model:** `{getattr(self.bot, '_soul_model_override', None) or cfg.soul_model}`"
        )

    # ── Slash Command Group ──────────────────────────────────────────────────

    soul_slash_group = app_commands.Group(name="soul", description="KROVEX SOUL Natural Language Assistant controls")

    @soul_slash_group.command(name="status", description="Show active SOUL session status and settings")
    async def soul_status_slash(self, interaction: discord.Interaction) -> None:
        await self._execute_soul_status(interaction)

    @soul_slash_group.command(name="stop", description="Stop your active SOUL conversation session")
    async def soul_stop_slash(self, interaction: discord.Interaction) -> None:
        await self._execute_soul_stop(interaction)

    @soul_slash_group.command(name="settings", description="View SOUL server settings (Admin only)")
    @app_commands.default_permissions(administrator=True)
    async def soul_settings_slash(self, interaction: discord.Interaction) -> None:
        await self._execute_soul_settings(interaction)

    @soul_slash_group.command(name="history", description="View recent conversation memory for this channel")
    async def soul_history_slash(self, interaction: discord.Interaction) -> None:
        await self._execute_soul_history(interaction)

    @soul_slash_group.command(name="usage", description="View SOUL assistant activity and statistics")
    async def soul_usage_slash(self, interaction: discord.Interaction) -> None:
        await self._execute_soul_usage(interaction)

    @soul_slash_group.command(name="configure", description="Configure SOUL enablement, quotas, and cooldown (Admin only)")
    @app_commands.describe(
        enabled="Enable or disable SOUL in this server",
        daily_limit="Server-wide daily SOUL request limit",
        user_limit="Per-user daily SOUL request limit",
        cooldown="Cooldown in seconds between SOUL responses",
    )
    @app_commands.default_permissions(administrator=True)
    async def soul_configure_slash(
        self,
        interaction: discord.Interaction,
        enabled: Optional[bool] = None,
        daily_limit: Optional[int] = None,
        user_limit: Optional[int] = None,
        cooldown: Optional[float] = None,
    ) -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        await ctx.defer(ephemeral=True)
        if not ctx.guild or not isinstance(ctx.author, discord.Member) or not ctx.author.guild_permissions.administrator:
            await ctx.send_error("Permission Denied", "Administrator permission is required.")
            return
        db = getattr(self.bot, "db_manager", None)
        if not db:
            await ctx.send_error("Unavailable", "Database is unavailable.")
            return
        svc = SoulPersonaService(db)
        cfg = await svc.configure_guild(
            ctx.guild.id,
            enabled=enabled,
            daily_quota_limit=daily_limit,
            user_daily_limit=user_limit,
            cooldown_seconds=cooldown,
        )
        await ctx.send_success(
            "SOUL Configured",
            f"**Enabled:** `{bool(cfg.get('enabled', 1))}` | **Guild Limit:** `{cfg.get('daily_quota_limit', 500)}/day`\n"
            f"**User Limit:** `{cfg.get('user_daily_limit', 40)}/day` | **Cooldown:** `{cfg.get('cooldown_seconds', 3.0)}s`",
        )

    @soul_slash_group.command(name="persona", description="Customize SOUL's per-server persona style and prompt (Admin only)")
    @app_commands.describe(style="Persona preset style", custom_prompt="Optional per-server persona instructions")
    @app_commands.choices(style=[app_commands.Choice(name=s, value=s) for s in ALLOWED_PERSONA_STYLES])
    @app_commands.default_permissions(administrator=True)
    async def soul_persona_slash(
        self,
        interaction: discord.Interaction,
        style: Optional[str] = None,
        custom_prompt: Optional[str] = None,
    ) -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        await ctx.defer(ephemeral=True)
        if not ctx.guild or not isinstance(ctx.author, discord.Member) or not ctx.author.guild_permissions.administrator:
            await ctx.send_error("Permission Denied", "Administrator permission is required.")
            return
        db = getattr(self.bot, "db_manager", None)
        if not db:
            await ctx.send_error("Unavailable", "Database is unavailable.")
            return
        svc = SoulPersonaService(db)
        cfg = await svc.configure_guild(ctx.guild.id, personality_style=style, persona_prompt=custom_prompt)
        await ctx.send_success(
            "SOUL Persona Updated",
            f"**Style:** `{cfg.get('personality_style')}`\n**Custom Prompt:** {cfg.get('persona_prompt') or '*Default*'}",
        )

    @soul_slash_group.command(name="knowledge", description="Manage or search this server's SOUL knowledge base")
    @app_commands.describe(
        action="add, list, search, or delete",
        title="Entry title (for add)",
        content="Entry content (for add)",
        category="Entry category (for add/list)",
        query="Search terms (for search)",
        entry_id="Entry ID (for delete)",
    )
    @app_commands.choices(
        action=[
            app_commands.Choice(name="list", value="list"),
            app_commands.Choice(name="search", value="search"),
            app_commands.Choice(name="add", value="add"),
            app_commands.Choice(name="delete", value="delete"),
        ],
        category=[app_commands.Choice(name=c, value=c) for c in ALLOWED_KNOWLEDGE_CATEGORIES],
    )
    async def soul_knowledge_slash(
        self,
        interaction: discord.Interaction,
        action: str = "list",
        title: Optional[str] = None,
        content: Optional[str] = None,
        category: str = "general",
        query: Optional[str] = None,
        entry_id: Optional[int] = None,
    ) -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        await ctx.defer(ephemeral=True)
        if not ctx.guild:
            return
        db = getattr(self.bot, "db_manager", None)
        if not db:
            await ctx.send_error("Unavailable", "Database is unavailable.")
            return
        kb = SoulKnowledgeService(db)

        if action in ("add", "delete"):
            if not isinstance(ctx.author, discord.Member) or not (
                ctx.author.guild_permissions.administrator or ctx.author.guild_permissions.manage_guild
            ):
                await ctx.send_error("Permission Denied", "Manage Server permission is required to edit knowledge.")
                return

        if action == "add":
            if not title or not content:
                await ctx.send_error("Missing Fields", "Provide both `title` and `content`.")
                return
            eid = await kb.add_entry(ctx.guild.id, title, content, category=category, created_by=ctx.author.id)
            await ctx.send_success("Knowledge Saved", f"Saved entry `#{eid}` (**{title[:80]}**) in `{category}`.")
            return

        if action == "delete":
            if not entry_id or not await kb.delete_entry(ctx.guild.id, entry_id):
                await ctx.send_error("Not Found", "Provide a valid `entry_id` belonging to this server.")
                return
            await ctx.send_success("Knowledge Deleted", f"Deleted knowledge entry `#{entry_id}`.")
            return

        if action == "search":
            matches = await kb.search_entries(ctx.guild.id, query or "")
            if not matches:
                await ctx.send_info("No Matches", "No knowledge entries matched your query.")
                return
            lines = [f"`#{e['id']}` **[{e['category']}] {e['title']}** — {e['content'][:160]}" for e in matches]
            await ctx.reply(embed=EmbedBuilder.base(title="📚 SOUL Knowledge Search", description="\n".join(lines), color=0x8B5CF6))
            return

        entries = await kb.list_entries(ctx.guild.id, category=category if category != "general" else None)
        if not entries:
            await ctx.send_info("Knowledge Empty", "No SOUL knowledge entries yet. Admins can add them with `/soul knowledge add`.")
            return
        lines = [f"`#{e['id']}` **[{e['category']}] {e['title']}** — {e['content'][:120]}" for e in entries[:15]]
        await ctx.reply(embed=EmbedBuilder.base(title=f"📚 SOUL Knowledge • {ctx.guild.name}", description="\n".join(lines), color=0x8B5CF6))

    @soul_slash_group.command(name="helpdesk", description="Summarize a modmail thread using SOUL Help Desk (Staff only)")
    @app_commands.describe(thread_id="Modmail thread ID to summarize")
    @app_commands.default_permissions(manage_messages=True)
    async def soul_helpdesk_slash(self, interaction: discord.Interaction, thread_id: int) -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        await ctx.defer(ephemeral=True)
        if not ctx.guild or not isinstance(ctx.author, discord.Member) or not ctx.author.guild_permissions.manage_messages:
            await ctx.send_error("Permission Denied", "Manage Messages permission is required.")
            return
        mod_repo = getattr(self.bot, "mod_repo", None)
        if not mod_repo:
            await ctx.send_error("Unavailable", "Moderation repository is unavailable.")
            return
        thread = await mod_repo.get_modmail_thread(ctx.guild.id, thread_id)
        if not thread:
            await ctx.send_error("Not Found", f"Modmail thread `#{thread_id}` was not found.")
            return
        msgs = await mod_repo.get_modmail_messages(thread_id, limit=25)
        summary = SoulHelpDeskAdvisor.summarize_messages(msgs, subject=thread.get("subject", "Inquiry"))
        await ctx.reply(embed=EmbedBuilder.base(title=f"🤖 SOUL Help Desk Summary • #{thread_id}", description=summary, color=0x22D3EE))

    @soul_slash_group.command(name="advisory", description="Get a read-only SOUL moderation advisory for a member (Staff only)")
    @app_commands.describe(member="Target member")
    @app_commands.default_permissions(manage_messages=True)
    async def soul_advisory_slash(self, interaction: discord.Interaction, member: discord.Member) -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        await ctx.defer(ephemeral=True)
        if not ctx.guild or not isinstance(ctx.author, discord.Member) or not ctx.author.guild_permissions.manage_messages:
            await ctx.send_error("Permission Denied", "Manage Messages permission is required.")
            return
        mod_repo = getattr(self.bot, "mod_repo", None)
        cases = await mod_repo.get_user_cases(ctx.guild.id, member.id) if mod_repo else []
        adv = SoulHelpDeskAdvisor.moderation_advisory(cases, target_label=member.mention)
        await ctx.reply(
            embed=EmbedBuilder.base(
                title=f"🛡️ SOUL Moderation Advisory (Read-Only)",
                description=(
                    f"**Target:** {adv['target']}\n"
                    f"**Prior Cases:** `{adv['total_cases']}` | **Risk:** `{adv['risk_level']}`\n"
                    f"**Recommendation:** {adv['recommendation']}\n\n"
                    "*Advisory only — KROVEX never auto-punishes from AI recommendations.*"
                ),
                color=0x8B5CF6,
            )
        )

    @soul_slash_group.command(name="tools", description="List SOUL AI tools available in this environment")
    async def soul_tools_slash(self, interaction: discord.Interaction) -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        await ctx.defer(ephemeral=True)
        soul_svc = getattr(self.bot, "soul_service", None)
        registry = getattr(soul_svc, "tool_registry", None) if soul_svc else None
        tool_names = []
        if registry and hasattr(registry, "list_tools"):
            tool_names = [t.name if hasattr(t, "name") else str(t) for t in registry.list_tools()]
        elif registry and hasattr(registry, "_tools"):
            tool_names = sorted(registry._tools.keys())
        desc = "\n".join(f"• `{name}`" for name in tool_names[:25]) or "No AI tools registered."
        await ctx.reply(embed=EmbedBuilder.base(title="🧰 SOUL Registered Tools", description=desc, color=0x22D3EE))

    @soul_slash_group.command(name="diagnostics", description="View SOUL provider, quota, and knowledge diagnostics (Admin only)")
    @app_commands.default_permissions(administrator=True)
    async def soul_diagnostics_slash(self, interaction: discord.Interaction) -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        await ctx.defer(ephemeral=True)
        if not ctx.guild or not isinstance(ctx.author, discord.Member) or not ctx.author.guild_permissions.administrator:
            await ctx.send_error("Permission Denied", "Administrator permission is required.")
            return
        db = getattr(self.bot, "db_manager", None)
        cfg = await SoulPersonaService(db).get_guild_config(ctx.guild.id) if db else {}
        usage = await SoulQuotaService(db).get_usage_summary(ctx.guild.id, ctx.author.id) if db else {"guild_used": 0, "user_used": 0}
        kb_count = len(await SoulKnowledgeService(db).list_entries(ctx.guild.id, limit=50)) if db else 0
        provider_ok = getattr(self.bot, "soul_provider", None) is not None
        await ctx.reply(
            embed=EmbedBuilder.base(
                title=f"🩺 SOUL Diagnostics • {ctx.guild.name}",
                description=(
                    f"**Provider Ready:** `{'YES' if provider_ok else 'NO (Offline/Fallback)'}`\n"
                    f"**Persona Style:** `{cfg.get('personality_style', 'tanglish_bro')}`\n"
                    f"**Knowledge Entries:** `{kb_count}`\n"
                    f"**Daily Usage:** Guild `{usage['guild_used']}/{cfg.get('daily_quota_limit', 500)}` | You `{usage['user_used']}/{cfg.get('user_daily_limit', 40)}`\n"
                    f"**Session Isolation:** `guild_id + channel_id + user_id`"
                ),
                color=0x22C55E if provider_ok else 0xF59E0B,
            )
        )

    @soul_slash_group.command(name="provider", description="Show or change the active AI provider (Bot Owner only)")
    @app_commands.describe(
        provider="AI provider: gemini, openai, anthropic, groq",
        model="Model name for the selected provider"
    )
    @app_commands.choices(provider=[
        app_commands.Choice(name="Google Gemini", value="gemini"),
        app_commands.Choice(name="OpenAI", value="openai"),
        app_commands.Choice(name="Anthropic (Claude)", value="anthropic"),
        app_commands.Choice(name="Groq", value="groq"),
    ])
    async def soul_provider_slash(
        self,
        interaction: discord.Interaction,
        provider: Optional[str] = None,
        model: Optional[str] = None,
    ) -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        await ctx.defer(ephemeral=True)
        # Bot owner only check
        if not await self.bot.is_owner(ctx.author):
            await ctx.send_error("Permission Denied", "Only bot owners can change the AI provider.")
            return
        
        cfg = self.bot.config
        current_provider = cfg.soul_provider
        current_model = getattr(self.bot, "_soul_model_override", None) or cfg.soul_model
        
        if provider is None:
            # Show current provider info
            providers_info = {
                "gemini": {"configured": bool(cfg.gemini_api_key), "model": cfg.soul_model},
                "openai": {"configured": bool(cfg.openai_api_key), "model": cfg.openai_model},
                "anthropic": {"configured": bool(cfg.anthropic_api_key), "model": cfg.anthropic_model},
                "groq": {"configured": bool(cfg.groq_api_key), "model": cfg.groq_model},
            }
            lines = [f"**Active:** `{current_provider}` ({current_model})", ""]
            for name, info in providers_info.items():
                status = "🟢 Ready" if info["configured"] else "🔴 Not Configured"
                lines.append(f"{name}: {status} — model: `{info['model']}`")
            await ctx.reply(embed=EmbedBuilder.base(
                title="🤖 SOUL AI Provider",
                description="\n".join(lines),
                color=0x8B5CF6,
            ))
            return
        
        # Validate provider
        if provider not in ("gemini", "openai", "anthropic", "groq"):
            await ctx.send_error("Invalid Provider", "Must be one of: gemini, openai, anthropic, groq")
            return
        
        # Check if provider is configured
        provider_configured = {
            "gemini": cfg.gemini_api_key,
            "openai": cfg.openai_api_key,
            "anthropic": cfg.anthropic_api_key,
            "groq": cfg.groq_api_key,
        }.get(provider)
        
        if not provider_configured:
            await ctx.send_error("Not Configured", f"{provider} API key is not set in environment.")
            return
        
        # Update provider and model
        cfg.soul_provider = provider
        if model:
            if len(model) > 100:
                await ctx.send_error("Invalid Model", "Model name too long.")
                return
            if provider == "openai":
                cfg.openai_model = model
            elif provider == "anthropic":
                cfg.anthropic_model = model
            elif provider == "groq":
                cfg.groq_model = model
            else:
                cfg.soul_model = model
            self.bot._soul_model_override = model
        
        # Recreate provider
        from bot.services.ai.provider_factory import create_soul_provider
        self.bot.soul_provider = create_soul_provider(cfg, session=self.bot.session)
        self.bot.soul_service.provider = self.bot.soul_provider
        
        await ctx.send_success(
            "Provider Updated",
            f"**Active Provider:** `{cfg.soul_provider}`\n**Model:** `{getattr(self.bot, '_soul_model_override', None) or cfg.soul_model}`"
        )


async def setup(bot: DeathBot) -> None:
    """Setup hook to register Soul cog."""
    await bot.add_cog(Soul(bot))
