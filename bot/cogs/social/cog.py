"""KROVEX Social, Reputation, Custom Bio, Marriage & Leaderboard System."""
from __future__ import annotations

import random
from typing import TYPE_CHECKING, Any, Dict, List, Optional

import discord
from discord import app_commands
from discord.ext import commands

from bot.core.context import UnifiedContext
from bot.services.community_platform import CommunityPlatformService
from bot.services.entertainment_platform import ALLOWED_WATCHLIST_STATUSES, EntertainmentService
from bot.utils.embeds import EmbedBuilder
from bot.utils.emojis import KrovexEmoji
from bot.utils.logger import get_logger

if TYPE_CHECKING:
    from bot.core.bot import DeathBot

logger = get_logger("death_bot.cogs.social")
BRAND_COLOR = 0x2B2D31


class MarriageProposalView(discord.ui.View):
    """Interactive proposal view with Accept and Decline buttons."""

    def __init__(self, proposer: discord.Member, target: discord.Member, bot: "DeathBot") -> None:
        super().__init__(timeout=120.0)
        self.proposer = proposer
        self.target = target
        self.bot = bot
        self.accepted: Optional[bool] = None

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.target.id:
            await interaction.response.send_message(
                "❌ Only the proposed user can respond to this marriage proposal!",
                ephemeral=True,
            )
            return False
        return True

    @discord.ui.button(label="Accept Proposal 💍", style=discord.ButtonStyle.success)
    async def accept(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        self.accepted = True
        for item in self.children:
            item.disabled = True

        if self.bot.social_repo:
            await self.bot.social_repo.marry(
                guild_id=interaction.guild_id or 0,
                user_id=self.proposer.id,
                partner_id=self.target.id,
            )

        embed = EmbedBuilder.success(
            title="💍 Marriage Sealed!",
            description=(
                f"**{self.target.mention}** accepted **{self.proposer.mention}**'s proposal!\n\n"
                f"✨ May your union bring eternal harmony and joy to the server.\n"
                f"Check your combined bond anytime with `/social profile`!"
            ),
        )
        await interaction.response.edit_message(embed=embed, view=self)
        self.stop()

    @discord.ui.button(label="Decline 💔", style=discord.ButtonStyle.danger)
    async def decline(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        self.accepted = False
        for item in self.children:
            item.disabled = True

        embed = EmbedBuilder.warning(
            title="💔 Proposal Declined",
            description=f"**{self.target.mention}** declined **{self.proposer.mention}**'s proposal.",
        )
        await interaction.response.edit_message(embed=embed, view=self)
        self.stop()


class LeaderboardView(discord.ui.View):
    """Interactive switcher for Server Leaderboards."""

    def __init__(self, cog: "Social", ctx: UnifiedContext, initial_category: str = "levels") -> None:
        super().__init__(timeout=90.0)
        self.cog = cog
        self.ctx = ctx
        self.category = initial_category

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message("Only the command caller can switch leaderboard views.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="⭐ Levels & XP", style=discord.ButtonStyle.primary)
    async def view_levels(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        embed = await self.cog._build_levels_leaderboard(self.ctx)
        await interaction.response.edit_message(embed=embed, view=self)

    @discord.ui.button(label="🪙 Economy Balance", style=discord.ButtonStyle.secondary)
    async def view_balance(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        embed = await self.cog._build_balance_leaderboard(self.ctx)
        await interaction.response.edit_message(embed=embed, view=self)

    @discord.ui.button(label="💖 Reputation", style=discord.ButtonStyle.success)
    async def view_rep(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        embed = await self.cog._build_rep_leaderboard(self.ctx)
        await interaction.response.edit_message(embed=embed, view=self)


class Social(commands.GroupCog, group_name="social"):
    """User profiles, reputation giving, customizable bios, marriages, and server leaderboards."""

    def __init__(self, bot: DeathBot) -> None:
        self.bot = bot
        super().__init__()

    # ── Profile Business Logic ────────────────────────────────────────────────

    async def _execute_profile(self, ctx: UnifiedContext, target: Optional[discord.Member] = None) -> None:
        """Display an enhanced user profile with level, balance, bio, badges, rep, and marriage partner."""
        member = target or (ctx.author if isinstance(ctx.author, discord.Member) else None)
        if not member:
            await ctx.send_error("Error", "Could not resolve user instance.")
            return

        profile = None
        if self.bot.user_repo:
            profile = await self.bot.user_repo.get_or_create(member.id)

        rep = 0
        marriage = None
        if self.bot.social_repo and ctx.guild:
            rep = await self.bot.social_repo.get_reputation(member.id)
            marriage = await self.bot.social_repo.get_marriage(ctx.guild.id, member.id)

        xp = profile.xp if profile else 0
        lvl = profile.level if profile else 1
        balance = profile.balance if profile else 0
        bio = profile.bio if (profile and profile.bio) else "A mysterious KROVEX user."

        badges_list = profile.badges if (profile and profile.badges) else []
        badges_str = " ".join(badges_list) if badges_list else "None"

        embed = EmbedBuilder.base(
            title=f"{KrovexEmoji.AESTHETIC} User Profile • {member.display_name}",
            description=f"*{bio}*",
            color=BRAND_COLOR,
            thumbnail=member.display_avatar.url,
        )
        embed.add_field(name="Level & XP", value=f"⭐ Level `{lvl}` • ✨ `{xp}` XP", inline=True)
        embed.add_field(name="Balance", value=f"🪙 `{balance:,}` Coins", inline=True)
        embed.add_field(name="Reputation", value=f"💖 `{rep}` Rep", inline=True)

        if marriage:
            partner_id = marriage.partner_id if marriage.user_id == member.id else marriage.user_id
            created_ts = int(marriage.created_at.timestamp()) if hasattr(marriage.created_at, "timestamp") else 0
            ts_str = f" (<t:{created_ts}:R>)" if created_ts else ""
            embed.add_field(name="Married To", value=f"💍 <@{partner_id}>{ts_str}", inline=True)
        else:
            embed.add_field(name="Relationship", value="Single", inline=True)

        embed.add_field(name="Badges", value=badges_str, inline=True)
        embed.add_field(name="Joined Server", value=f"<t:{int(member.joined_at.timestamp())}:R>" if member.joined_at else "Unknown", inline=True)

        await ctx.reply(embed=embed)

    # ── Bio Command ──────────────────────────────────────────────────────────

    async def _execute_bio(self, ctx: UnifiedContext, text: str) -> None:
        """Update personal profile bio."""
        clean_text = text.strip()
        if not clean_text:
            await ctx.send_error("Invalid Bio", "Please provide a valid bio text.")
            return
        if len(clean_text) > 250:
            await ctx.send_error("Bio Too Long", "Profile bio must not exceed 250 characters.")
            return

        if self.bot.social_repo:
            await self.bot.social_repo.set_bio(ctx.author.id, clean_text)

        await ctx.send_success("Bio Updated", f"Your personal bio has been updated:\n\n*\"{clean_text}\"*")

    # ── Reputation Command ───────────────────────────────────────────────────

    async def _execute_rep(self, ctx: UnifiedContext, target: discord.Member) -> None:
        """Award +1 reputation point to another server member."""
        if target.id == ctx.author.id:
            await ctx.send_error("Cannot Rep Yourself", "You cannot award reputation points to yourself!")
            return
        if target.bot:
            await ctx.send_error("Cannot Rep Bots", "Bots do not participate in reputation scores!")
            return
        if not self.bot.social_repo or not ctx.guild:
            await ctx.send_error("Database Offline", "Social database is currently unavailable.")
            return

        success, msg, new_rep = await self.bot.social_repo.add_reputation(
            guild_id=ctx.guild.id,
            giver_id=ctx.author.id,
            receiver_id=target.id,
        )
        if not success:
            await ctx.send_error("Reputation Cooldown", msg)
            return

        embed = EmbedBuilder.success(
            title="💖 Reputation Awarded!",
            description=(
                f"**{ctx.author.mention}** gave **+1 Rep** to **{target.mention}**!\n\n"
                f"**{target.display_name}** now has **{new_rep}** Reputation points."
            ),
        )
        await ctx.reply(embed=embed)

    # ── Marriage Commands ────────────────────────────────────────────────────

    async def _execute_marry(self, ctx: UnifiedContext, target: discord.Member) -> None:
        """Propose marriage to a server member."""
        if target.id == ctx.author.id:
            await ctx.send_error("Invalid Proposal", "You cannot marry yourself!")
            return
        if target.bot:
            await ctx.send_error("Invalid Proposal", "You cannot marry a Discord bot!")
            return
        if not ctx.guild or not self.bot.social_repo:
            await ctx.send_error("Unavailable", "Marriage database is currently unavailable.")
            return

        existing_author = await self.bot.social_repo.get_marriage(ctx.guild.id, ctx.author.id)
        if existing_author:
            partner_id = existing_author.partner_id if existing_author.user_id == ctx.author.id else existing_author.user_id
            await ctx.send_error("Already Married", f"You are already married to <@{partner_id}>! Use `/social divorce` first.")
            return

        existing_target = await self.bot.social_repo.get_marriage(ctx.guild.id, target.id)
        if existing_target:
            await ctx.send_error("Target Already Married", f"**{target.display_name}** is already married to another member!")
            return

        embed = EmbedBuilder.base(
            title="💍 Marriage Proposal",
            description=(
                f"**{ctx.author.mention}** has proposed marriage to **{target.mention}**!\n\n"
                f"Do you accept this proposal?"
            ),
            color=0xFF70A6,
        )
        view = MarriageProposalView(proposer=ctx.author, target=target, bot=self.bot)
        await ctx.reply(embed=embed, view=view)

    async def _execute_divorce(self, ctx: UnifiedContext) -> None:
        """Divorce your current marriage partner."""
        if not ctx.guild or not self.bot.social_repo:
            await ctx.send_error("Unavailable", "Marriage database is currently unavailable.")
            return

        existing = await self.bot.social_repo.get_marriage(ctx.guild.id, ctx.author.id)
        if not existing:
            await ctx.send_error("Not Married", "You are not currently married to anyone in this server.")
            return

        partner_id = existing.partner_id if existing.user_id == ctx.author.id else existing.user_id
        await self.bot.social_repo.divorce(ctx.guild.id, ctx.author.id)

        await ctx.send_info(
            "💔 Marriage Dissolved",
            f"You have divorced <@{partner_id}>. You are both now single.",
        )

    # ── Leaderboard Builders ─────────────────────────────────────────────────

    async def _build_levels_leaderboard(self, ctx: UnifiedContext) -> discord.Embed:
        guild_id = ctx.guild.id if ctx.guild else 0
        rows = await self.bot.level_repo.get_leaderboard(guild_id, limit=10) if self.bot.level_repo else []
        embed = EmbedBuilder.base(
            title=f"⭐ Top Levels & Experience • {ctx.guild.name if ctx.guild else ''}",
            color=0xFEE75C,
        )
        if not rows:
            embed.description = "*No members have earned XP in this server yet.*"
            return embed

        lines = []
        medals = ["🥇", "🥈", "🥉"]
        for idx, r in enumerate(rows, start=1):
            badge = medals[idx - 1] if idx <= 3 else f"`#{idx}`"
            lines.append(f"{badge} <@{r['user_id']}> — Level **{r.get('level', 0)}** • `{r.get('xp', 0):,}` XP")
        embed.description = "\n".join(lines)
        return embed

    async def _build_balance_leaderboard(self, ctx: UnifiedContext) -> discord.Embed:
        guild_id = ctx.guild.id if ctx.guild else 0
        rows = []
        if self.bot.economy_repo:
            rows = await self.bot.economy_repo.get_leaderboard(guild_id, limit=10)
        embed = EmbedBuilder.base(
            title=f"🪙 Top Wealth & Economy • {ctx.guild.name if ctx.guild else ''}",
            color=0x57F287,
        )
        if not rows:
            embed.description = "*No members have accumulated balance in this server yet.*"
            return embed

        lines = []
        medals = ["🥇", "🥈", "🥉"]
        for idx, r in enumerate(rows, start=1):
            badge = medals[idx - 1] if idx <= 3 else f"`#{idx}`"
            net = r.get("wallet", 0) + r.get("bank", 0)
            lines.append(f"{badge} <@{r['user_id']}> — **{net:,}** Coins")
        embed.description = "\n".join(lines)
        return embed

    async def _build_rep_leaderboard(self, ctx: UnifiedContext) -> discord.Embed:
        rows = []
        if self.bot.social_repo:
            rows = await self.bot.social_repo.get_top_reputation(limit=10)
        embed = EmbedBuilder.base(
            title="💖 Top Reputation Rankings",
            color=0xEB459E,
        )
        if not rows:
            embed.description = "*No members have earned reputation points yet.*"
            return embed

        lines = []
        medals = ["🥇", "🥈", "🥉"]
        for idx, r in enumerate(rows, start=1):
            badge = medals[idx - 1] if idx <= 3 else f"`#{idx}`"
            lines.append(f"{badge} <@{r['user_id']}> — **{r.get('reputation', 0)}** Rep")
        embed.description = "\n".join(lines)
        return embed

    async def _execute_leaderboard(self, ctx: UnifiedContext, category: str = "levels") -> None:
        """Display server leaderboard with interactive switcher buttons."""
        cat = category.lower()
        if cat in ("balance", "coins", "eco"):
            embed = await self._build_balance_leaderboard(ctx)
        elif cat in ("rep", "reputation"):
            embed = await self._build_rep_leaderboard(ctx)
        else:
            embed = await self._build_levels_leaderboard(ctx)

        view = LeaderboardView(self, ctx, initial_category=cat)
        await ctx.reply(embed=embed, view=view)

    # ── Slash Commands ───────────────────────────────────────────────────────

    @app_commands.command(name="profile", description="View your or another member's profile card, stats, and marriage")
    @app_commands.describe(member="Member to view (defaults to yourself)")
    async def profile_slash(self, interaction: discord.Interaction, member: Optional[discord.Member] = None) -> None:
        await self._execute_profile(UnifiedContext.from_interaction(interaction), member)

    @app_commands.command(name="bio", description="Customize your personal profile bio")
    @app_commands.describe(text="New bio text (up to 250 characters)")
    async def bio_slash(self, interaction: discord.Interaction, text: str) -> None:
        await self._execute_bio(UnifiedContext.from_interaction(interaction), text)

    @app_commands.command(name="rep", description="Give +1 reputation point to another member (24h cooldown)")
    @app_commands.describe(member="Member to award reputation to")
    async def rep_slash(self, interaction: discord.Interaction, member: discord.Member) -> None:
        await self._execute_rep(UnifiedContext.from_interaction(interaction), member)

    @app_commands.command(name="marry", description="Propose marriage to a server member")
    @app_commands.describe(member="Member to propose to")
    async def marry_slash(self, interaction: discord.Interaction, member: discord.Member) -> None:
        await self._execute_marry(UnifiedContext.from_interaction(interaction), member)

    @app_commands.command(name="divorce", description="Divorce your current marriage partner")
    async def divorce_slash(self, interaction: discord.Interaction) -> None:
        await self._execute_divorce(UnifiedContext.from_interaction(interaction))

    @app_commands.command(name="leaderboard", description="View server leaderboards for levels, coins, and reputation")
    @app_commands.choices(category=[
        app_commands.Choice(name="⭐ Levels & Experience", value="levels"),
        app_commands.Choice(name="🪙 Economy & Coins", value="balance"),
        app_commands.Choice(name="💖 Reputation", value="rep"),
    ])
    async def leaderboard_slash(self, interaction: discord.Interaction, category: str = "levels") -> None:
        await self._execute_leaderboard(UnifiedContext.from_interaction(interaction), category)

    @app_commands.command(name="missions", description="View daily and weekly community missions")
    async def missions_slash(self, interaction: discord.Interaction) -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        await ctx.defer(ephemeral=True)
        if not ctx.guild:
            return
        db = getattr(self.bot, "db_manager", None)
        if not db:
            await ctx.send_error("Unavailable", "Database is unavailable.")
            return
        svc = CommunityPlatformService(db)
        missions = await svc.list_missions(ctx.guild.id)
        lines = [
            f"• `{m['code']}` — **{m['title']}** (`{m['period']}`) → `+{m['reward_xp']} XP`, `+{m['reward_coins']} Coins`"
            for m in missions
        ]
        await ctx.reply(
            embed=EmbedBuilder.base(
                title=f"🎯 Community Missions • {ctx.guild.name}",
                description="\n".join(lines) + "\n\nUse `/social claim <code >` to claim!",
                color=0x8B5CF6,
            )
        )

    @app_commands.command(name="claim", description="Claim rewards for a daily or weekly mission")
    @app_commands.describe(mission_code="Mission code (e.g. daily_checkin)")
    async def claim_slash(self, interaction: discord.Interaction, mission_code: str) -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        await ctx.defer(ephemeral=True)
        if not ctx.guild:
            return
        db = getattr(self.bot, "db_manager", None)
        if not db:
            await ctx.send_error("Unavailable", "Database is unavailable.")
            return
        svc = CommunityPlatformService(db)
        ok, msg, _ = await svc.claim_mission(
            ctx.guild.id,
            ctx.author.id,
            mission_code,
            level_repo=getattr(self.bot, "level_repo", None),
            user_repo=getattr(self.bot, "user_repo", None),
        )
        if ok:
            await ctx.send_success("Mission Claimed", msg)
        else:
            await ctx.send_error("Cannot Claim", msg)

    @app_commands.command(name="badges", description="View earned community achievement badges")
    @app_commands.describe(member="Target member (defaults to you)")
    async def badges_slash(self, interaction: discord.Interaction, member: Optional[discord.Member] = None) -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        await ctx.defer(ephemeral=True)
        if not ctx.guild:
            return
        db = getattr(self.bot, "db_manager", None)
        if not db:
            await ctx.send_error("Unavailable", "Database is unavailable.")
            return
        target = member or ctx.author
        badges = await CommunityPlatformService(db).list_badges(ctx.guild.id, target.id)
        desc = "\n".join(f"• **{b['badge_label']}** (`{b['badge_code']}`)" for b in badges) or "No badges earned yet."
        await ctx.reply(embed=EmbedBuilder.base(title=f"🏅 Badges • {target.display_name}", description=desc, color=0x22D3EE))

    @app_commands.command(name="awardbadge", description="Award a community badge to a member (Admin only)")
    @app_commands.describe(member="Target member", code="Short badge code", label="Display label")
    @app_commands.default_permissions(administrator=True)
    async def awardbadge_slash(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        code: str,
        label: str,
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
        await CommunityPlatformService(db).award_badge(ctx.guild.id, member.id, code, label, awarded_by=ctx.author.id)
        await ctx.send_success("Badge Awarded", f"Awarded **{label}** to {member.mention}.")

    @app_commands.command(name="poll", description="Create a persisted community poll")
    @app_commands.describe(question="Poll question", options_csv="Comma-separated options (2-6)")
    async def poll_slash(self, interaction: discord.Interaction, question: str, options_csv: str) -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        await ctx.defer(ephemeral=False)
        if not ctx.guild:
            return
        db = getattr(self.bot, "db_manager", None)
        if not db:
            await ctx.send_error("Unavailable", "Database is unavailable.")
            return
        opts = [o.strip() for o in options_csv.split(",") if o.strip()]
        try:
            poll_id = await CommunityPlatformService(db).create_poll(ctx.guild.id, ctx.author.id, question, opts)
        except ValueError as err:
            await ctx.send_error("Invalid Poll", str(err))
            return
        body = "\n".join(f"`{idx}.` {opt}" for idx, opt in enumerate(opts[:6], start=1))
        await ctx.reply(
            embed=EmbedBuilder.base(
                title=f"📊 Community Poll #{poll_id}",
                description=f"**{question}**\n\n{body}\n\nVote with `/social vote {poll_id} <option_number>`",
                color=0x8B5CF6,
            )
        )

    @app_commands.command(name="vote", description="Vote in a community poll")
    @app_commands.describe(poll_id="Poll ID", option_number="1-based option number")
    async def vote_slash(self, interaction: discord.Interaction, poll_id: int, option_number: int) -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        await ctx.defer(ephemeral=True)
        if not ctx.guild:
            return
        db = getattr(self.bot, "db_manager", None)
        if not db:
            await ctx.send_error("Unavailable", "Database is unavailable.")
            return
        ok, msg, _ = await CommunityPlatformService(db).vote_poll(ctx.guild.id, poll_id, ctx.author.id, option_number)
        if ok:
            await ctx.send_success("Vote Recorded", msg)
        else:
            await ctx.send_error("Vote Failed", msg)

    @app_commands.command(name="watchlist", description="Manage your personal anime watchlist")
    @app_commands.describe(
        action="add, list, or remove",
        title="Anime title (for add/remove)",
        status="Watch status (for add)",
        rating="Optional rating 1-10 (for add)",
    )
    @app_commands.choices(
        action=[
            app_commands.Choice(name="list", value="list"),
            app_commands.Choice(name="add", value="add"),
            app_commands.Choice(name="remove", value="remove"),
        ],
        status=[app_commands.Choice(name=s, value=s) for s in ALLOWED_WATCHLIST_STATUSES],
    )
    async def watchlist_slash(
        self,
        interaction: discord.Interaction,
        action: str = "list",
        title: Optional[str] = None,
        status: str = "plan_to_watch",
        rating: Optional[int] = None,
    ) -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        await ctx.defer(ephemeral=True)
        if not ctx.guild:
            return
        db = getattr(self.bot, "db_manager", None)
        if not db:
            await ctx.send_error("Unavailable", "Database is unavailable.")
            return
        svc = EntertainmentService(db)
        if action == "add":
            if not title:
                await ctx.send_error("Missing Title", "Provide an anime `title`.")
                return
            await svc.add_to_watchlist(ctx.guild.id, ctx.author.id, title, status=status, rating=rating)
            await ctx.send_success("Watchlist Updated", f"Saved **{title[:80]}** as `{status}`.")
            return
        if action == "remove":
            if not title or not await svc.remove_from_watchlist(ctx.guild.id, ctx.author.id, title):
                await ctx.send_error("Not Found", "Provide a title currently in your watchlist.")
                return
            await ctx.send_success("Removed", f"Removed **{title[:80]}** from your watchlist.")
            return
        items = await svc.list_watchlist(ctx.guild.id, ctx.author.id)
        desc = "\n".join(
            f"• **{it['title']}** (`{it['status']}`" + (f" • ⭐ {it['rating']}/10)" if it.get("rating") else ")")
            for it in items
        ) or "Your watchlist is empty. Use `/social watchlist add`!"
        await ctx.reply(embed=EmbedBuilder.base(title=f"🍿 Anime Watchlist • {ctx.author.display_name}", description=desc, color=0x8B5CF6))

    @app_commands.command(name="animerec", description="Get curated anime recommendations by genre")
    @app_commands.describe(genre="Optional genre (action, sci-fi, fantasy, slice-of-life, mystery)")
    async def animerec_slash(self, interaction: discord.Interaction, genre: Optional[str] = None) -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        await ctx.defer(ephemeral=True)
        recs = EntertainmentService.recommend_anime(genre)
        lines = [f"• **{r['title']}** (`{r['genre']}`) — {r['note']}" for r in recs]
        await ctx.reply(embed=EmbedBuilder.base(title="🎬 Anime Recommendations", description="\n".join(lines), color=0x22D3EE))

    # ── Prefix Commands ──────────────────────────────────────────────────────

    @commands.command(name="profile", help="View your or another member's profile card.")
    async def profile_prefix(self, ctx: commands.Context, member: Optional[discord.Member] = None) -> None:
        await self._execute_profile(UnifiedContext.from_prefix(ctx), member)

    @commands.command(name="bio", help="Customize your personal profile bio.")
    async def bio_prefix(self, ctx: commands.Context, *, text: str) -> None:
        await self._execute_bio(UnifiedContext.from_prefix(ctx), text)

    @commands.command(name="rep", help="Give +1 reputation point to a member.")
    async def rep_prefix(self, ctx: commands.Context, member: discord.Member) -> None:
        await self._execute_rep(UnifiedContext.from_prefix(ctx), member)

    @commands.command(name="marry", help="Propose marriage to another member.")
    async def marry_prefix(self, ctx: commands.Context, member: discord.Member) -> None:
        await self._execute_marry(UnifiedContext.from_prefix(ctx), member)

    @commands.command(name="divorce", help="Divorce your current partner.")
    async def divorce_prefix(self, ctx: commands.Context) -> None:
        await self._execute_divorce(UnifiedContext.from_prefix(ctx))

    @commands.command(name="sociallb", aliases=["socialtop", "socialleaderboard"], help="View server leaderboards.")
    async def leaderboard_prefix(self, ctx: commands.Context, category: str = "levels") -> None:
        await self._execute_leaderboard(UnifiedContext.from_prefix(ctx), category)

    @commands.command(name="daily", help="Claim your daily coin reward.")
    @commands.cooldown(1, 86400, commands.BucketType.user)
    async def daily_prefix(self, ctx: commands.Context) -> None:
        if not self.bot.user_repo:
            await ctx.send("Database is unavailable.")
            return
        reward = random.randint(100, 300)
        new_balance = await self.bot.user_repo.update_balance(ctx.author.id, reward)
        await self.bot.user_repo.add_xp(ctx.author.id, 25)
        embed = EmbedBuilder.success(
            title="Daily Reward Claimed!",
            description=f"You claimed **+{reward}** 🪙 Coins!\nEarned **+25** XP!\n**New Balance:** `{new_balance}` Coins",
        )
        await ctx.reply(embed=embed)


async def setup(bot: DeathBot) -> None:
    """Setup hook to register cog."""
    await bot.add_cog(Social(bot))
