"""Entertainment, mini-games, PvP challenges, and randomness cog."""

from __future__ import annotations

import asyncio
import random
from typing import TYPE_CHECKING, Optional

import aiohttp

import discord
from discord import app_commands
from discord.ext import commands

from bot.core.context import UnifiedContext
from bot.utils.embeds import EmbedBuilder
from bot.utils.emojis import KrovexEmoji

if TYPE_CHECKING:
    from bot.core.bot import DeathBot

BRAND_COLOR = 0x2B2D31


class Fun(commands.Cog, name="Fun & Entertainment"):
    """Mini-games, chance-based queries, PvP challenges, and entertainment tools."""

    def __init__(self, bot: DeathBot) -> None:
        self.bot = bot

    async def _execute_coinflip(
        self,
        ctx: UnifiedContext,
        opponent: Optional[discord.Member] = None,
        call: Optional[str] = "heads",
    ) -> None:
        """Shared logic for coinflip, supporting solo flip and PvP challenge."""
        if opponent is not None:
            if opponent.bot:
                await ctx.send_error("Invalid Opponent", "You cannot challenge a bot! Challenge another player instead.")
                return
            if opponent.id == ctx.author.id:
                await ctx.send_error("Invalid Opponent", "You cannot challenge yourself! Challenge another player.")
                return

            chosen_call = (call or "heads").lower().strip()
            if chosen_call not in ("heads", "tails", "h", "t"):
                chosen_call = "heads"
            author_call = "Heads" if chosen_call.startswith("h") else "Tails"
            opp_call = "Tails" if author_call == "Heads" else "Heads"

            outcome = random.choice(["Heads", "Tails"])
            winner = ctx.author if outcome == author_call else opponent
            loser = opponent if winner == ctx.author else ctx.author

            embed = EmbedBuilder.base(
                title="🪙 PvP Coin Flip Duel",
                description=(
                    f"**Challenger:** {ctx.author.mention} picked **{author_call}**\n"
                    f"**Opponent:** {opponent.mention} gets **{opp_call}**\n\n"
                    f"The coin spun in the air and landed on: **{outcome}**!\n\n"
                    f"🏆 **Winner:** {winner.mention} wins the showdown! 🎉\n"
                    f"Better luck next time, {loser.mention}!"
                ),
                color=BRAND_COLOR,
            )
            await ctx.reply(embed=embed)
            return

        outcome = random.choice(["Heads", "Tails"])
        coin_emoji = "🪙"
        embed = EmbedBuilder.base(
            title=f"{coin_emoji} Coin Flip",
            description=f"The coin landed on: **{outcome}**!",
            color=BRAND_COLOR,
        )
        await ctx.reply(embed=embed)

    @commands.command(name="coinflip", aliases=["flip", "coin"], help="Flip a coin or challenge another player (e.g. coinflip @user heads).")
    async def coinflip_prefix(
        self,
        ctx: commands.Context,
        opponent: Optional[discord.Member] = None,
        call: Optional[str] = "heads",
    ) -> None:
        await self._execute_coinflip(UnifiedContext.from_prefix(ctx), opponent, call)

    async def _execute_roll(
        self,
        ctx: UnifiedContext,
        target_or_dice: Optional[str] = None,
        opponent: Optional[discord.Member] = None,
    ) -> None:
        """Shared logic for dice roll, supporting solo roll and PvP dice duel."""
        dice_str = "1d6"
        target_opponent: Optional[discord.Member] = opponent

        # Parse arguments: check if target_or_dice is a member mention or dice notation
        if target_or_dice:
            if target_or_dice.startswith("<@") and target_or_dice.endswith(">"):
                # First argument was a member mention
                cleaned = target_or_dice.strip("<@!>")
                if ctx.guild and cleaned.isdigit():
                    target_opponent = ctx.guild.get_member(int(cleaned))
            elif "d" in target_or_dice.lower() or target_or_dice.isdigit():
                dice_str = target_or_dice

        if target_opponent is not None:
            if target_opponent.bot:
                await ctx.send_error("Invalid Opponent", "You cannot challenge a bot! Challenge another player instead.")
                return
            if target_opponent.id == ctx.author.id:
                await ctx.send_error("Invalid Opponent", "You cannot challenge yourself! Challenge another player.")
                return

            p1_roll1, p1_roll2 = random.randint(1, 6), random.randint(1, 6)
            p2_roll1, p2_roll2 = random.randint(1, 6), random.randint(1, 6)
            p1_total = p1_roll1 + p1_roll2
            p2_total = p2_roll1 + p2_roll2

            if p1_total > p2_total:
                result_line = f"🏆 **Winner:** {ctx.author.mention} dominates with **{p1_total}** vs {p2_total}! 🎉"
            elif p2_total > p1_total:
                result_line = f"🏆 **Winner:** {target_opponent.mention} dominates with **{p2_total}** vs {p1_total}! 🎉"
            else:
                result_line = f"🤝 **Draw!** Both rolled **{p1_total}**! What a match!"

            embed = EmbedBuilder.base(
                title="🎲 PvP 2d6 Dice Showdown",
                description=(
                    f"**{ctx.author.mention}** challenged **{target_opponent.mention}** to a dice duel!\n\n"
                    f"🎲 **{ctx.author.display_name}:** `{p1_roll1}` + `{p1_roll2}` = **{p1_total}**\n"
                    f"🎲 **{target_opponent.display_name}:** `{p2_roll1}` + `{p2_roll2}` = **{p2_total}**\n\n"
                    f"{result_line}"
                ),
                color=BRAND_COLOR,
            )
            await ctx.reply(embed=embed)
            return

        try:
            parts = dice_str.lower().split("d")
            if len(parts) == 1:
                count = 1
                sides = int(parts[0])
            else:
                count = int(parts[0]) if parts[0] else 1
                sides = int(parts[1])

            if count < 1 or count > 20:
                await ctx.send_error("Invalid Dice", "You can roll between 1 and 20 dice at once.")
                return
            if sides < 2 or sides > 1000:
                await ctx.send_error("Invalid Sides", "Dice sides must be between 2 and 1000.")
                return

            rolls = [random.randint(1, sides) for _ in range(count)]
            total = sum(rolls)

            embed = EmbedBuilder.base(
                title="🎲 Dice Roll Result",
                description=f"Rolled `{count}d{sides}`: {', '.join(str(r) for r in rolls)}\n\n**Total:** `{total}`",
                color=BRAND_COLOR,
            )
            await ctx.reply(embed=embed)
        except ValueError:
            await ctx.send_error("Format Error", "Usage: `roll [NdS] [opponent]`, e.g., `roll 2d6` or `roll @user`.")

    @commands.command(name="roll", aliases=["dice"], help="Roll dice or challenge another player (e.g. roll @user or roll 2d6).")
    async def roll_prefix(
        self,
        ctx: commands.Context,
        target_or_dice: Optional[str] = None,
        opponent: Optional[discord.Member] = None,
    ) -> None:
        await self._execute_roll(UnifiedContext.from_prefix(ctx), target_or_dice, opponent)

    async def _execute_eightball(self, ctx: UnifiedContext, question: str) -> None:
        """Shared logic for 8-ball."""
        responses = [
            "It is certain.",
            "Without a doubt.",
            "You may rely on it.",
            "Yes, definitely.",
            "As I see it, yes.",
            "Most likely.",
            "Reply hazy, try again.",
            "Ask again later.",
            "Better not tell you now.",
            "Cannot predict now.",
            "Don't count on it.",
            "My reply is no.",
            "My sources say no.",
            "Outlook not so good.",
            "Very doubtful.",
        ]
        answer = random.choice(responses)
        embed = EmbedBuilder.base(
            title="🎱 Magic 8-Ball",
            color=BRAND_COLOR,
        )
        embed.add_field(name="Question", value=question, inline=False)
        embed.add_field(name="Prediction", value=f"*{answer}*", inline=False)
        await ctx.reply(embed=embed)

    @commands.command(name="8ball", aliases=["eightball"], help="Ask the magic 8-ball a question.")
    async def eightball_prefix(self, ctx: commands.Context, *, question: str) -> None:
        await self._execute_eightball(UnifiedContext.from_prefix(ctx), question)

    async def _execute_challenge(
        self,
        ctx: UnifiedContext,
        opponent: discord.Member,
        game_name: str = "dice",
    ) -> None:
        """Challenge another player to a mini-game showdown."""
        if opponent.bot:
            await ctx.send_error("Invalid Opponent", "You cannot challenge a bot! Challenge another player instead.")
            return
        if opponent.id == ctx.author.id:
            await ctx.send_error("Invalid Opponent", "You cannot challenge yourself! Challenge another player.")
            return

        choice = game_name.lower().strip()
        if choice in ("coin", "coinflip", "flip"):
            await self._execute_coinflip(ctx, opponent=opponent)
        elif choice in ("rps", "rockpaperscissors"):
            minigames = self.bot.get_cog("game")
            if minigames and hasattr(minigames, "_execute_rps"):
                await minigames._execute_rps(ctx, bet=0, opponent=opponent)
            else:
                await ctx.send_error("Game Offline", "Rock Paper Scissors is currently unavailable.")
        elif choice in ("math", "mathduel", "fastmath"):
            await self._execute_mathduel(ctx, opponent)
        else:
            await self._execute_roll(ctx, opponent=opponent)

    @commands.command(name="challenge", aliases=["pvp", "playerchallenge"], help="Challenge another player to a mini-game (e.g. challenge @user [dice/coin/rps/math]).")
    async def challenge_prefix(
        self,
        ctx: commands.Context,
        opponent: discord.Member,
        game: str = "dice",
    ) -> None:
        await self._execute_challenge(UnifiedContext.from_prefix(ctx), opponent, game)

    async def _execute_mathduel(
        self,
        ctx: UnifiedContext,
        opponent: discord.Member,
    ) -> None:
        """Rapid mental math showdown between two players."""
        if opponent.bot:
            await ctx.send_error("Invalid Opponent", "You cannot challenge a bot! Challenge another player instead.")
            return
        if opponent.id == ctx.author.id:
            await ctx.send_error("Invalid Opponent", "You cannot challenge yourself! Challenge another player.")
            return

        num1 = random.randint(12, 99)
        num2 = random.randint(7, 49)
        op_symbol = random.choice(["+", "-", "*"])
        if op_symbol == "+":
            expected = num1 + num2
        elif op_symbol == "-":
            expected = num1 - num2
        else:
            num1 = random.randint(3, 15)
            num2 = random.randint(3, 12)
            expected = num1 * num2

        embed = EmbedBuilder.base(
            title="🧠 Fast Math Duel!",
            description=(
                f"**{ctx.author.mention}** vs **{opponent.mention}**\n\n"
                f"Solve this equation first in chat:\n"
                f"# `{num1} {op_symbol} {num2} = ?`\n\n"
                f"⏱️ You have **15 seconds** to reply with the exact number!"
            ),
            color=BRAND_COLOR,
        )
        await ctx.reply(embed=embed)

        def check(m: discord.Message) -> bool:
            if m.channel.id != ctx.channel.id:
                return False
            if m.author.id not in (ctx.author.id, opponent.id):
                return False
            return m.content.strip() == str(expected)

        try:
            msg = await self.bot.wait_for("message", timeout=15.0, check=check)
            winner = msg.author
            loser = opponent if winner.id == ctx.author.id else ctx.author
            win_embed = EmbedBuilder.base(
                title="🏆 Math Duel Winner!",
                description=(
                    f"🎉 {winner.mention} answered correctly with **{expected}**!\n\n"
                    f"Lightning-fast brain power! Well played, {loser.mention}."
                ),
                color=0x00F5A0,
            )
            await ctx.reply(embed=win_embed)
        except asyncio.TimeoutError:
            timeout_embed = EmbedBuilder.base(
                title="⏰ Math Duel Expired",
                description=f"Time's up! Neither player solved it in time.\nThe correct answer was **{expected}**.",
                color=0xF59E0B,
            )
            await ctx.reply(embed=timeout_embed)

    @commands.command(name="mathduel", aliases=["fastmath", "math"], help="Challenge another player to a rapid mental math duel.")
    async def mathduel_prefix(self, ctx: commands.Context, opponent: discord.Member) -> None:
        await self._execute_mathduel(UnifiedContext.from_prefix(ctx), opponent)

    async def _groq_chat(self, ctx: UnifiedContext, *, system: str, user_text: str, title: str, max_input: int = 1200) -> None:
        user_text = (user_text or "").strip()
        if not user_text:
            await ctx.send_error("Missing input", "Please provide text (or reply to a message).")
            return
        if len(user_text) > max_input:
            await ctx.send_error("Too long", f"Please keep input under {max_input} characters.")
            return
        api_key = getattr(getattr(self.bot, "config", None), "groq_api_key", None)
        model = getattr(getattr(self.bot, "config", None), "groq_model", "llama-3.1-8b-instant")
        if not api_key:
            await ctx.send_error("AI not configured", "GROQ_API_KEY is not set on the bot.")
            return
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user_text},
            ],
            "temperature": 0.4,
            "max_tokens": 450,
        }
        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        try:
            session = getattr(self.bot, "session", None)
            close_session = False
            if session is None:
                session = aiohttp.ClientSession()
                close_session = True
            try:
                async with session.post("https://api.groq.com/openai/v1/chat/completions", json=payload, headers=headers, timeout=aiohttp.ClientTimeout(total=20)) as resp:
                    data = await resp.json(content_type=None)
                    if resp.status != 200:
                        msg = (data.get("error", {}) or {}).get("message") if isinstance(data, dict) else None
                        await ctx.send_error("AI request failed", f"Groq API error ({resp.status}). {msg or ''}".strip())
                        return
            finally:
                if close_session:
                    await session.close()
        except asyncio.TimeoutError:
            await ctx.send_error("AI timeout", "Groq took too long to respond. Try again.")
            return
        except Exception as e:
            await ctx.send_error("AI error", f"Could not contact Groq: {type(e).__name__}")
            return
        answer = ""
        try:
            answer = (((data.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
        except Exception:
            answer = ""
        if not answer:
            await ctx.send_error("No answer", "Groq returned an empty response.")
            return
        embed = EmbedBuilder.base(title=title, description=answer[:1800], color=BRAND_COLOR)
        embed.set_footer(text=f"Model: {model} • Requested by {ctx.author.display_name}")
        await ctx.reply(embed=embed)

    async def _execute_ask(self, ctx: UnifiedContext, question: str) -> None:
        await self._groq_chat(ctx, system="You are KROVEX AI assistant. Be helpful, concise, and safe. Keep answers under 1200 characters.", user_text=question, title="KROVEX AI", max_input=500)

    @commands.command(name="ask", aliases=["ai", "groq"], help="Ask KROVEX AI (Groq). Usage: !ask <question>")
    @commands.cooldown(1, 10, commands.BucketType.user)
    async def ask_prefix(self, ctx: commands.Context, *, question: str) -> None:
        await self._execute_ask(UnifiedContext.from_prefix(ctx), question)

    @app_commands.command(name="ask", description="Ask KROVEX AI (Groq)")
    @app_commands.describe(question="Your question")
    @app_commands.checks.cooldown(1, 10.0, key=lambda i: i.user.id)
    async def ask_slash(self, interaction: discord.Interaction, question: str) -> None:
        await self._execute_ask(UnifiedContext.from_interaction(interaction), question)

    async def _execute_summarize(self, ctx: UnifiedContext, text: str) -> None:
        text = (text or "").strip()
        if not text and ctx.message and ctx.message.reference and ctx.message.reference.resolved:
            ref = ctx.message.reference.resolved
            if isinstance(ref, discord.Message):
                text = (ref.content or "").strip()
        await self._groq_chat(ctx, system="Summarize the user's text clearly and concisely. Use short bullet points when helpful. Keep it factual and safe.", user_text=text, title="KROVEX AI Summary", max_input=2000)

    async def _execute_rewrite(self, ctx: UnifiedContext, text: str) -> None:
        await self._groq_chat(ctx, system="Rewrite the user's text to be clearer, polite, and professional while keeping the original meaning. Return only the rewritten text.", user_text=text, title="KROVEX AI Rewrite", max_input=1500)

    @commands.command(name="summarize", aliases=["summary", "tldr"], help="Summarize text (or reply to a message with !summarize).")
    @commands.cooldown(1, 10, commands.BucketType.user)
    async def summarize_prefix(self, ctx: commands.Context, *, text: str = "") -> None:
        await self._execute_summarize(UnifiedContext.from_prefix(ctx), text)

    @app_commands.command(name="summarize", description="Summarize text with KROVEX AI")
    @app_commands.describe(text="Text to summarize")
    @app_commands.checks.cooldown(1, 10.0, key=lambda i: i.user.id)
    async def summarize_slash(self, interaction: discord.Interaction, text: str) -> None:
        await self._execute_summarize(UnifiedContext.from_interaction(interaction), text)

    @commands.command(name="rewrite", aliases=["rephrase"], help="Rewrite text clearly and professionally.")
    @commands.cooldown(1, 10, commands.BucketType.user)
    async def rewrite_prefix(self, ctx: commands.Context, *, text: str = "") -> None:
        await self._execute_rewrite(UnifiedContext.from_prefix(ctx), text)

    @app_commands.command(name="rewrite", description="Rewrite text clearly and professionally")
    @app_commands.describe(text="Text to rewrite")
    @app_commands.checks.cooldown(1, 10.0, key=lambda i: i.user.id)
    async def rewrite_slash(self, interaction: discord.Interaction, text: str) -> None:
        await self._execute_rewrite(UnifiedContext.from_interaction(interaction), text)


    @commands.command(name="vibecheck", aliases=["vibe"], help="Check someone's vibe (playful).")
    async def vibecheck_prefix(self, ctx: commands.Context, member: Optional[discord.Member] = None) -> None:
        target = member or ctx.author
        score = random.randint(0, 100)
        labels = [(90,"God-tier aura"),(75,"Elite vibe"),(60,"Solid energy"),(40,"Mid but chill"),(20,"Chaotic neutral"),(0,"Needs a snack")]
        label = next(l for n,l in labels if score >= n)
        bar = "█" * (score // 10) + "░" * (10 - score // 10)
        embed = EmbedBuilder.base(title="Vibe Check", description=f"{target.mention}\n\n`{bar}` **{score}/100**\n**{label}**", color=BRAND_COLOR)
        await UnifiedContext.from_prefix(ctx).reply(embed=embed)

    @commands.command(name="fortune", help="Get a KROVEX-themed fortune.")
    async def fortune_prefix(self, ctx: commands.Context) -> None:
        fortunes = [
            "Today your luck is loading... but it will arrive.",
            "A good decision you made earlier will pay off soon.",
            "Your next W is closer than you think.",
            "Someone is about to appreciate your effort.",
            "Stay calm. The chaos is not your problem today.",
            "A small risk will bring a fun reward.",
            "Your vibe will confuse your enemies (in a good way).",
            "You will dodge drama like a pro today.",
            "The server gods approve of your energy.",
            "Trust the process. Even lag ends eventually.",
        ]
        embed = EmbedBuilder.base(title="KROVEX Fortune", description=f"🔮 {random.choice(fortunes)}", color=BRAND_COLOR)
        await UnifiedContext.from_prefix(ctx).reply(embed=embed)

    @commands.command(name="ship", help="Playful compatibility check between two users.")
    async def ship_prefix(self, ctx: commands.Context, user1: discord.Member, user2: Optional[discord.Member] = None) -> None:
        a = user1
        b = user2 or ctx.author
        if a.id == b.id:
            await UnifiedContext.from_prefix(ctx).send_error("Ship failed", "Pick two different people.")
            return
        seed = (min(a.id,b.id), max(a.id,b.id))
        rng = random.Random(seed)
        score = rng.randint(5, 100)
        heart = "💔" if score < 30 else "💛" if score < 60 else "💖" if score < 85 else "💞"
        bar = "█" * (score // 10) + "░" * (10 - score // 10)
        names = f"{a.display_name[:8]} + {b.display_name[:8]}"
        embed = EmbedBuilder.base(title=f"{heart} Ship Meter", description=f"**{names}**\n`{bar}` **{score}%**", color=BRAND_COLOR)
        await UnifiedContext.from_prefix(ctx).reply(embed=embed)


    @commands.command(name="compliment", aliases=["praise"], help="Give someone a wholesome compliment.")
    async def compliment_prefix(self, ctx: commands.Context, member: Optional[discord.Member] = None) -> None:
        target = member or ctx.author
        lines = [
            "has main-character energy today.",
            "is low-key carrying the whole vibe.",
            "makes this server better just by being here.",
            "has elite problem-solving energy.",
            "is dangerously consistent. Respect.",
            "has a W personality.",
        ]
        embed = EmbedBuilder.base(title="Compliment", description=f"{target.mention} {random.choice(lines)}", color=0x22C55E)
        await UnifiedContext.from_prefix(ctx).reply(embed=embed)

    @commands.command(name="roast", help="Light playful roast (safe).")
    async def roast_prefix(self, ctx: commands.Context, member: Optional[discord.Member] = None) -> None:
        target = member or ctx.author
        lines = [
            "is proof that Wi-Fi can have mood swings.",
            "types like their keyboard needs a motivational speech.",
            "has 'I'll do it in 5 minutes' energy.",
            "is running on confidence and 2% battery.",
            "could lose a staring contest with a loading screen.",
            "has big brain ideas... loading... still loading.",
        ]
        embed = EmbedBuilder.base(title="Light Roast", description=f"{target.mention} {random.choice(lines)}", color=0xF59E0B)
        await UnifiedContext.from_prefix(ctx).reply(embed=embed)

    @commands.command(name="rate", help="Rate something out of 10 (playful).")
    async def rate_prefix(self, ctx: commands.Context, *, thing: str) -> None:
        thing = thing.strip()
        if len(thing) > 80:
            await UnifiedContext.from_prefix(ctx).send_error("Too long", "Keep it under 80 characters.")
            return
        score = random.randint(0, 10)
        comment = ["criminally underrated","solid","kinda mid","actually fire","mysteriously decent","chaotic but iconic"][score % 6]
        embed = EmbedBuilder.base(title="KROVEX Rating", description=f"**{thing}**\nRating: **{score}/10** — {comment}.", color=BRAND_COLOR)
        await UnifiedContext.from_prefix(ctx).reply(embed=embed)

async def setup(bot: DeathBot) -> None:
    """Setup hook to register cog."""
    await bot.add_cog(Fun(bot))