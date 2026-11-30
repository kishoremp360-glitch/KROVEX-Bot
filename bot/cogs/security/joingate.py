"""Interactive Joingate Verification Cog for Death Bot (Wick Parity).

Provides member verification flow:
- `/joingate setup`, `/joingate post`, `/joingate toggle`, `/joingate status`
- Persistent JoingateVerifyView with button and math captcha modals
- Unverified quarantine role assignment and verified role granting
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Optional

import discord
from discord import app_commands
from discord.ext import commands

from bot.cogs.security._joingate_views import JoingateVerifyView
from bot.database.models import JoingateSettings
from bot.utils.embeds import EmbedBuilder
from bot.utils.logger import get_logger

if TYPE_CHECKING:
    from bot.core.bot import DeathBot

logger = get_logger("death_bot.cogs.security.joingate")


class Joingate(commands.GroupCog, group_name="joingate", group_description="Interactive server joingate verification"):
    """Joingate verification gate shielding server entrance."""

    def __init__(self, bot: "DeathBot") -> None:
        super().__init__()
        self.bot = bot

    async def cog_load(self) -> None:
        """Register persistent views on cog load."""
        self.bot.add_view(JoingateVerifyView(self.bot))

    # ══════════════════════════════════════════════════════════════════════════
    # Commands
    # ══════════════════════════════════════════════════════════════════════════

    @app_commands.command(name="setup", description="Configure server Joingate verification gate.")
    @app_commands.describe(
        channel="Channel where the verification message will be posted",
        verified_role="Role awarded to members when they pass verification",
        unverified_role="Optional quarantine role assigned to new members until verified",
        type="Verification challenge type ('button' or 'captcha')",
        title="Custom title for the verification embed",
        description="Custom description/rules for the verification embed",
    )
    @app_commands.choices(type=[
        app_commands.Choice(name="One-Click Button (Instant)", value="button"),
        app_commands.Choice(name="Interactive Math Captcha (Anti-Bot)", value="captcha"),
    ])
    @app_commands.default_permissions(administrator=True)
    async def joingate_setup(
        self,
        interaction: discord.Interaction,
        channel: discord.TextChannel,
        verified_role: discord.Role,
        unverified_role: Optional[discord.Role] = None,
        type: str = "button",
        title: Optional[str] = None,
        description: Optional[str] = None,
    ) -> None:
        if not interaction.guild:
            await interaction.response.send_message("This command can only be used in a server.", ephemeral=True)
            return
        if not interaction.user.guild_permissions.administrator and interaction.user.id != interaction.guild.owner_id:
            await interaction.response.send_message("Administrator permission required.", ephemeral=True)
            return

        settings = JoingateSettings(
            guild_id=interaction.guild.id,
            enabled=True,
            channel_id=channel.id,
            verified_role_id=verified_role.id,
            unverified_role_id=unverified_role.id if unverified_role else None,
            verification_type=type,
            custom_title=title or "Server Verification Gate",
            custom_description=description,
        )
        if hasattr(self.bot, "joingate_repo") and self.bot.joingate_repo:
            await self.bot.joingate_repo.upsert(settings)

        embed = EmbedBuilder.success(
            title="🛡️ Joingate Configured & Enabled",
            description=(
                f"**Verification Channel:** {channel.mention}\n"
                f"**Verified Role:** {verified_role.mention}\n"
                f"**Quarantine Role:** {unverified_role.mention if unverified_role else '*None*'}\n"
                f"**Challenge Type:** `{type.upper()}`\n\n"
                f"💡 *Run `/joingate post` to post the interactive gate message in {channel.mention}.*"
            ),
        )
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="post", description="Post or update the interactive verification gate embed.")
    @app_commands.default_permissions(administrator=True)
    async def joingate_post(self, interaction: discord.Interaction) -> None:
        if not interaction.guild:
            await interaction.response.send_message("This command can only be used in a server.", ephemeral=True)
            return
        if not interaction.user.guild_permissions.administrator and interaction.user.id != interaction.guild.owner_id:
            await interaction.response.send_message("Administrator permission required.", ephemeral=True)
            return

        if not hasattr(self.bot, "joingate_repo") or not self.bot.joingate_repo:
            await interaction.response.send_message("Joingate repository not loaded.", ephemeral=True)
            return

        jg = await self.bot.joingate_repo.get(interaction.guild.id)
        if not jg or not jg.channel_id:
            await interaction.response.send_message("❌ Joingate is not configured yet. Run `/joingate setup` first.", ephemeral=True)
            return

        channel = interaction.guild.get_channel(jg.channel_id)
        if not isinstance(channel, discord.TextChannel):
            await interaction.response.send_message(f"❌ Configured channel ID `{jg.channel_id}` was not found.", ephemeral=True)
            return

        desc = jg.custom_description or (
            "Welcome! To access the rest of the server and verify that you are human, "
            "please click the **Verify** button below."
        )
        embed = EmbedBuilder.info(
            title=jg.custom_title or "🛡️ Server Verification Gate",
            description=desc,
        )
        embed.set_footer(text="KROVEX Advanced Security • Joingate Subsystem")

        view = JoingateVerifyView(self.bot)
        msg = await channel.send(embed=embed, view=view)
        await self.bot.joingate_repo.set_message_id(interaction.guild.id, msg.id)

        await interaction.response.send_message(
            f"✅ Verification gate successfully posted in {channel.mention} ([Jump to Message]({msg.jump_url})).",
            ephemeral=True,
        )

    @app_commands.command(name="toggle", description="Enable or disable the Joingate verification gate.")
    @app_commands.describe(enabled="Whether Joingate is active")
    @app_commands.default_permissions(administrator=True)
    async def joingate_toggle(self, interaction: discord.Interaction, enabled: bool) -> None:
        if not interaction.guild:
            await interaction.response.send_message("This command can only be used in a server.", ephemeral=True)
            return
        if not interaction.user.guild_permissions.administrator and interaction.user.id != interaction.guild.owner_id:
            await interaction.response.send_message("Administrator permission required.", ephemeral=True)
            return

        if not hasattr(self.bot, "joingate_repo") or not self.bot.joingate_repo:
            await interaction.response.send_message("Joingate repository not loaded.", ephemeral=True)
            return

        await self.bot.joingate_repo.set_enabled(interaction.guild.id, enabled)
        status_text = "**ENABLED**" if enabled else "**DISABLED**"
        await interaction.response.send_message(
            f"🛡️ Joingate verification is now {status_text}.",
            ephemeral=True,
        )

    @app_commands.command(name="status", description="View current Joingate verification status and configuration.")
    @app_commands.default_permissions(administrator=True)
    async def joingate_status(self, interaction: discord.Interaction) -> None:
        if not interaction.guild:
            await interaction.response.send_message("This command can only be used in a server.", ephemeral=True)
            return
        if not interaction.user.guild_permissions.administrator and interaction.user.id != interaction.guild.owner_id:
            await interaction.response.send_message("Administrator permission required.", ephemeral=True)
            return

        if not hasattr(self.bot, "joingate_repo") or not self.bot.joingate_repo:
            await interaction.response.send_message("Joingate repository not loaded.", ephemeral=True)
            return

        jg = await self.bot.joingate_repo.get(interaction.guild.id)
        if not jg:
            await interaction.response.send_message("ℹ️ Joingate is not configured for this server. Use `/joingate setup` to configure.", ephemeral=True)
            return

        chan = interaction.guild.get_channel(jg.channel_id) if jg.channel_id else None
        v_role = interaction.guild.get_role(jg.verified_role_id) if jg.verified_role_id else None
        u_role = interaction.guild.get_role(jg.unverified_role_id) if jg.unverified_role_id else None

        embed = EmbedBuilder.info(
            title="🛡️ Joingate Verification Status",
            description=(
                f"**Status:** {'🟢 Active' if jg.enabled else '🔴 Disabled'}\n"
                f"**Gate Channel:** {chan.mention if chan else '*Not set*'}\n"
                f"**Verified Role:** {v_role.mention if v_role else '*Not set*'}\n"
                f"**Quarantine Role:** {u_role.mention if u_role else '*None*'}\n"
                f"**Challenge Type:** `{jg.verification_type.upper()}`\n"
                f"**Gate Message ID:** `{jg.message_id or 'None'}`\n"
            ),
        )
        await interaction.response.send_message(embed=embed)

    @commands.group(name="joingate", invoke_without_command=True)
    @commands.has_permissions(administrator=True)
    async def joingate_prefix(self, ctx: commands.Context) -> None:
        """Joingate management command group."""
        await ctx.send("Usage: `!joingate <setup|post|toggle|status>` or use `/joingate`.")

    @joingate_prefix.command(name="status")
    @commands.has_permissions(administrator=True)
    async def joingate_prefix_status(self, ctx: commands.Context) -> None:
        if not hasattr(self.bot, "joingate_repo") or not self.bot.joingate_repo:
            await ctx.send("Joingate repository not available.")
            return
        jg = await self.bot.joingate_repo.get(ctx.guild.id)
        if not jg:
            await ctx.send("Joingate is not configured. Use `/joingate setup`.")
            return
        await ctx.send(f"🛡️ Joingate: {'Enabled' if jg.enabled else 'Disabled'}, Channel: <#{jg.channel_id}>, Type: {jg.verification_type}")

    @joingate_prefix.command(name="toggle")
    @commands.has_permissions(administrator=True)
    async def joingate_prefix_toggle(self, ctx: commands.Context, enabled: bool) -> None:
        if hasattr(self.bot, "joingate_repo") and self.bot.joingate_repo:
            await self.bot.joingate_repo.set_enabled(ctx.guild.id, enabled)
            await ctx.send(f"🛡️ Joingate enabled: {enabled}")


async def setup(bot: "DeathBot") -> None:
    """Setup hook to register the Joingate cog."""
    await bot.add_cog(Joingate(bot))
