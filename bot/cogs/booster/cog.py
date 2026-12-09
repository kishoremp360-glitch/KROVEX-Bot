"""KROVEX Booster Custom Roles & Cosmetic Palette Manager."""
from __future__ import annotations

import re
from typing import TYPE_CHECKING, Optional, Union

import discord
from discord import app_commands
from discord.ext import commands

from bot.core.context import UnifiedContext
from bot.utils.embeds import EmbedBuilder
from bot.utils.logger import get_logger

if TYPE_CHECKING:
    from bot.core.bot import DeathBot

logger = get_logger("death_bot.cogs.booster")
BRAND_COLOR = 0x2B2D31
HEX_REGEX = re.compile(r"^#?([0-9a-fA-F]{6})$")


def parse_hex_color(hex_str: str) -> Optional[discord.Color]:
    """Parse a hex color string into a discord.Color instance."""
    clean = hex_str.strip()
    match = HEX_REGEX.match(clean)
    if not match:
        return None
    val = int(match.group(1), 16)
    return discord.Color(val)


class BoosterCog(commands.GroupCog, group_name="booster"):
    """Server Booster custom role creation, color updates, and automated lifecycle management."""

    def __init__(self, bot: DeathBot) -> None:
        self.bot = bot
        super().__init__()

    # ── Permission & Eligibility Checks ──────────────────────────────────────

    def _is_eligible_booster(self, member: discord.Member) -> bool:
        """Check if caller is an active Server Booster or Bot Owner."""
        if member.premium_since is not None:
            return True
        if hasattr(self.bot, "is_bot_owner") and self.bot.is_bot_owner(member):
            return True
        if member.guild_permissions.administrator:
            return True
        return False

    # ── Core Business Logic ──────────────────────────────────────────────────

    async def _execute_role_create(self, ctx: UnifiedContext, name: str, hex_color: str) -> None:
        """Create a custom cosmetic role for a Server Booster."""
        if not ctx.guild or not isinstance(ctx.author, discord.Member):
            await ctx.send_error("Server Only", "This command can only be used in a Discord server.")
            return

        member = ctx.author
        if not self._is_eligible_booster(member):
            await ctx.send_error(
                "Booster Only",
                "Custom roles are an exclusive perk for active **Server Boosters**! Boost this server to unlock your custom role.",
            )
            return

        clean_name = name.strip()
        if not clean_name or len(clean_name) > 32:
            await ctx.send_error("Invalid Name", "Role name must be between 1 and 32 characters.")
            return

        color = parse_hex_color(hex_color)
        if not color:
            await ctx.send_error("Invalid Color", "Please provide a valid 6-digit hex color code (e.g. `#FF007F` or `9D4EDD`).")
            return

        # Check bot permissions
        if not ctx.guild.me.guild_permissions.manage_roles:
            await ctx.send_error("Missing Permissions", "I need the `Manage Roles` permission to create and manage custom booster roles.")
            return

        if not self.bot.booster_repo:
            await ctx.send_error("Database Offline", "Booster database is currently unavailable.")
            return

        # Check existing booster role
        existing_record = await self.bot.booster_repo.get_booster_role(ctx.guild.id, member.id)
        if existing_record:
            old_role = ctx.guild.get_role(existing_record.role_id)
            if old_role:
                await ctx.send_error(
                    "Role Already Exists",
                    f"You already have a custom role: {old_role.mention}!\n"
                    f"Use `/booster color <hex>` or `/booster name <name>` to modify it, or `/booster delete` to replace it.",
                )
                return

        try:
            # Create the cosmetic role
            new_role = await ctx.guild.create_role(
                name=clean_name,
                color=color,
                reason=f"Custom Booster Role for {member.display_name} ({member.id})",
            )

            # Attempt positioning below anchor role if configured
            settings = await self.bot.booster_repo.get_settings(ctx.guild.id)
            if settings.anchor_role_id:
                anchor = ctx.guild.get_role(settings.anchor_role_id)
                if anchor and anchor.position > 1 and ctx.guild.me.top_role.position > anchor.position:
                    try:
                        await new_role.edit(position=max(1, anchor.position - 1))
                    except Exception as pos_err:
                        logger.debug("Could not position booster role below anchor: %s", pos_err)

            # Assign to member
            await member.add_roles(new_role, reason="Booster custom role assignment")

            # Save in database
            await self.bot.booster_repo.save_booster_role(ctx.guild.id, member.id, new_role.id)

            embed = EmbedBuilder.success(
                title="✨ Custom Booster Role Created!",
                description=(
                    f"Your custom role **{new_role.mention}** has been created and assigned!\n\n"
                    f"• **Role Name:** `{clean_name}`\n"
                    f"• **Hex Color:** `#{color.value:06X}`\n\n"
                    f"Customize anytime with `/booster color` and `/booster name`."
                ),
            )
            embed.color = color
            await ctx.reply(embed=embed)

        except discord.HTTPException as exc:
            logger.error("Failed to create booster role: %s", exc)
            await ctx.send_error("Role Creation Failed", f"Discord rejected role creation: `{exc}`")

    async def _execute_role_color(self, ctx: UnifiedContext, hex_color: str) -> None:
        """Update color of caller's existing booster custom role."""
        if not ctx.guild or not isinstance(ctx.author, discord.Member):
            await ctx.send_error("Server Only", "This command can only be used in a Discord server.")
            return

        member = ctx.author
        if not self._is_eligible_booster(member):
            await ctx.send_error("Booster Only", "Only active Server Boosters can manage custom roles.")
            return

        color = parse_hex_color(hex_color)
        if not color:
            await ctx.send_error("Invalid Color", "Please provide a valid 6-digit hex color code (e.g. `#FF007F`).")
            return

        if not self.bot.booster_repo:
            await ctx.send_error("Database Offline", "Booster database is currently unavailable.")
            return

        record = await self.bot.booster_repo.get_booster_role(ctx.guild.id, member.id)
        if not record:
            await ctx.send_error("No Custom Role", "You don't have a custom role yet! Create one using `/booster create <name> <hex>`.")
            return

        role = ctx.guild.get_role(record.role_id)
        if not role:
            await self.bot.booster_repo.delete_booster_role(ctx.guild.id, member.id)
            await ctx.send_error("Role Missing", "Your previous custom role was deleted from the server. Use `/booster create` to create a new one.")
            return

        try:
            await role.edit(color=color, reason=f"Booster role color updated by {member.display_name}")
            embed = EmbedBuilder.success(
                title="🎨 Role Color Updated!",
                description=f"Updated color for {role.mention} to `#{color.value:06X}`.",
            )
            embed.color = color
            await ctx.reply(embed=embed)
        except discord.HTTPException as exc:
            await ctx.send_error("Update Failed", f"Could not update role color: `{exc}`")

    async def _execute_role_name(self, ctx: UnifiedContext, name: str) -> None:
        """Update name of caller's existing booster custom role."""
        if not ctx.guild or not isinstance(ctx.author, discord.Member):
            await ctx.send_error("Server Only", "This command can only be used in a Discord server.")
            return

        member = ctx.author
        if not self._is_eligible_booster(member):
            await ctx.send_error("Booster Only", "Only active Server Boosters can manage custom roles.")
            return

        clean_name = name.strip()
        if not clean_name or len(clean_name) > 32:
            await ctx.send_error("Invalid Name", "Role name must be between 1 and 32 characters.")
            return

        if not self.bot.booster_repo:
            await ctx.send_error("Database Offline", "Booster database is currently unavailable.")
            return

        record = await self.bot.booster_repo.get_booster_role(ctx.guild.id, member.id)
        if not record:
            await ctx.send_error("No Custom Role", "You don't have a custom role yet! Create one using `/booster create <name> <hex>`.")
            return

        role = ctx.guild.get_role(record.role_id)
        if not role:
            await self.bot.booster_repo.delete_booster_role(ctx.guild.id, member.id)
            await ctx.send_error("Role Missing", "Your previous custom role was deleted. Create a new one with `/booster create`.")
            return

        try:
            await role.edit(name=clean_name, reason=f"Booster role renamed by {member.display_name}")
            await ctx.send_success("Role Renamed", f"Renamed your custom role to **{clean_name}** ({role.mention}).")
        except discord.HTTPException as exc:
            await ctx.send_error("Update Failed", f"Could not update role name: `{exc}`")

    async def _execute_role_delete(self, ctx: UnifiedContext) -> None:
        """Delete caller's existing booster custom role."""
        if not ctx.guild or not isinstance(ctx.author, discord.Member):
            await ctx.send_error("Server Only", "This command can only be used in a Discord server.")
            return

        member = ctx.author
        if not self.bot.booster_repo:
            await ctx.send_error("Database Offline", "Booster database is currently unavailable.")
            return

        record = await self.bot.booster_repo.get_booster_role(ctx.guild.id, member.id)
        if not record:
            await ctx.send_error("No Custom Role", "You do not have a custom booster role to delete.")
            return

        role = ctx.guild.get_role(record.role_id)
        if role:
            try:
                await role.delete(reason=f"Booster role deleted by {member.display_name}")
            except Exception as exc:
                logger.warning("Could not delete role %s: %s", record.role_id, exc)

        await self.bot.booster_repo.delete_booster_role(ctx.guild.id, member.id)
        await ctx.send_success("Role Deleted", "Your custom booster role has been deleted.")

    async def _execute_setup(self, ctx: UnifiedContext, anchor_role: Optional[discord.Role] = None) -> None:
        """Configure server booster anchor role."""
        if not ctx.guild or not isinstance(ctx.author, discord.Member):
            await ctx.send_error("Server Only", "This command can only be used in a Discord server.")
            return
        if not ctx.author.guild_permissions.administrator:
            await ctx.send_error("Permission Denied", "Administrator permissions are required to configure booster settings.")
            return
        if not self.bot.booster_repo:
            await ctx.send_error("Database Offline", "Booster database is currently unavailable.")
            return

        anchor_id = anchor_role.id if anchor_role else None
        await self.bot.booster_repo.update_settings(ctx.guild.id, anchor_role_id=anchor_id)

        if anchor_role:
            await ctx.send_success(
                "Booster Anchor Set",
                f"Custom booster roles will now be placed immediately below **{anchor_role.mention}**.",
            )
        else:
            await ctx.send_success(
                "Booster Anchor Cleared",
                "Custom booster roles will now be created at the default bot hierarchy position.",
            )

    # ── Event Listener: Boost Expiration ─────────────────────────────────────

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member) -> None:
        """Clean up custom booster role if member stops boosting."""
        if before.premium_since and not after.premium_since:
            if not self.bot.booster_repo:
                return
            record = await self.bot.booster_repo.get_booster_role(after.guild.id, after.id)
            if record:
                role = after.guild.get_role(record.role_id)
                if role:
                    try:
                        await role.delete(reason=f"Server boost expired for {after.display_name}")
                        logger.info("Deleted expired booster role %d for member %d in guild %d", record.role_id, after.id, after.guild.id)
                    except Exception as err:
                        logger.warning("Failed to delete expired booster role: %s", err)
                await self.bot.booster_repo.delete_booster_role(after.guild.id, after.id)

    # ── Slash Commands ───────────────────────────────────────────────────────

    @app_commands.command(name="create", description="Create your personal custom colored role (Server Boosters only)")
    @app_commands.describe(name="Role name (max 32 characters)", hex_color="6-digit hex color (e.g. #FF007F or 9D4EDD)")
    async def slash_create(self, interaction: discord.Interaction, name: str, hex_color: str) -> None:
        await self._execute_role_create(UnifiedContext.from_interaction(interaction), name, hex_color)

    @app_commands.command(name="color", description="Update the hex color of your custom booster role")
    @app_commands.describe(hex_color="New 6-digit hex color (e.g. #00F0FF)")
    async def slash_color(self, interaction: discord.Interaction, hex_color: str) -> None:
        await self._execute_role_color(UnifiedContext.from_interaction(interaction), hex_color)

    @app_commands.command(name="name", description="Update the name of your custom booster role")
    @app_commands.describe(name="New role name (max 32 characters)")
    async def slash_name(self, interaction: discord.Interaction, name: str) -> None:
        await self._execute_role_name(UnifiedContext.from_interaction(interaction), name)

    @app_commands.command(name="delete", description="Delete your custom booster role")
    async def slash_delete(self, interaction: discord.Interaction) -> None:
        await self._execute_role_delete(UnifiedContext.from_interaction(interaction))

    @app_commands.command(name="setup", description="Admin only: Set the anchor role for booster role hierarchy")
    @app_commands.describe(anchor_role="Role below which custom booster roles should be positioned")
    @app_commands.default_permissions(administrator=True)
    async def slash_setup(self, interaction: discord.Interaction, anchor_role: Optional[discord.Role] = None) -> None:
        await self._execute_setup(UnifiedContext.from_interaction(interaction), anchor_role)

    # ── Prefix Commands ──────────────────────────────────────────────────────

    @commands.group(name="booster", invoke_without_command=True)
    async def booster_prefix_group(self, ctx: commands.Context) -> None:
        embed = EmbedBuilder.base(
            title="✨ Server Booster Custom Roles",
            description=(
                "Exclusive cosmetic roles for active Server Boosters!\n\n"
                "• `.booster create <name> <hex>` — Create your custom role\n"
                "• `.booster color <hex>` — Change role color\n"
                "• `.booster name <name>` — Rename your role\n"
                "• `.booster delete` — Delete your custom role\n"
                "• `.booster setup [role]` — Admin: set role hierarchy anchor"
            ),
            color=BRAND_COLOR,
        )
        await ctx.reply(embed=embed)

    @booster_prefix_group.command(name="create")
    async def prefix_create(self, ctx: commands.Context, name: str, hex_color: str) -> None:
        await self._execute_role_create(UnifiedContext.from_prefix(ctx), name, hex_color)

    @booster_prefix_group.command(name="color")
    async def prefix_color(self, ctx: commands.Context, hex_color: str) -> None:
        await self._execute_role_color(UnifiedContext.from_prefix(ctx), hex_color)

    @booster_prefix_group.command(name="name")
    async def prefix_name(self, ctx: commands.Context, *, name: str) -> None:
        await self._execute_role_name(UnifiedContext.from_prefix(ctx), name)

    @booster_prefix_group.command(name="delete")
    async def prefix_delete(self, ctx: commands.Context) -> None:
        await self._execute_role_delete(UnifiedContext.from_prefix(ctx))

    @booster_prefix_group.command(name="setup")
    @commands.has_permissions(administrator=True)
    async def prefix_setup(self, ctx: commands.Context, anchor_role: Optional[discord.Role] = None) -> None:
        await self._execute_setup(UnifiedContext.from_prefix(ctx), anchor_role)


async def setup(bot: DeathBot) -> None:
    """Setup hook to register BoosterCog."""
    await bot.add_cog(BoosterCog(bot))
