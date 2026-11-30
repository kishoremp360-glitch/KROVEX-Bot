"""Persistent UI Views and Modals for KROVEX Joingate Verification Subsystem."""
from __future__ import annotations

import random
from typing import TYPE_CHECKING, Optional

import discord

from bot.utils.logger import get_logger

if TYPE_CHECKING:
    from bot.core.bot import DeathBot

logger = get_logger("death_bot.cogs.security.joingate")


class JoingateCaptchaModal(discord.ui.Modal):
    """Dynamic math challenge modal for Joingate verification."""

    def __init__(self, bot: "DeathBot", num1: int, num2: int) -> None:
        super().__init__(title="🛡️ Human Verification Gate")
        self.bot = bot
        self.expected_answer = str(num1 + num2)

        self.answer_input = discord.ui.TextInput(
            label=f"What is {num1} + {num2}?",
            placeholder="Type your number answer here...",
            min_length=1,
            max_length=6,
            required=True,
        )
        self.add_item(self.answer_input)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        if not interaction.guild or not isinstance(interaction.user, discord.Member):
            await interaction.response.send_message("Verification must be completed inside a server.", ephemeral=True)
            return

        user_answer = self.answer_input.value.strip()
        if user_answer != self.expected_answer:
            await interaction.response.send_message(
                "❌ **Verification Failed:** Incorrect answer. Click **Verify** again to retry.",
                ephemeral=True,
            )
            return

        if not hasattr(self.bot, "joingate_repo") or not self.bot.joingate_repo:
            await interaction.response.send_message("Verification system is unavailable.", ephemeral=True)
            return

        jg = await self.bot.joingate_repo.get(interaction.guild.id)
        if not jg or not jg.enabled:
            await interaction.response.send_message("Verification is not enabled on this server.", ephemeral=True)
            return

        member = interaction.user
        roles_to_add = []
        roles_to_remove = []

        if jg.verified_role_id:
            v_role = interaction.guild.get_role(jg.verified_role_id)
            if v_role and v_role not in member.roles:
                roles_to_add.append(v_role)

        if jg.unverified_role_id:
            u_role = interaction.guild.get_role(jg.unverified_role_id)
            if u_role and u_role in member.roles:
                roles_to_remove.append(u_role)

        try:
            if roles_to_add:
                await member.add_roles(*roles_to_add, reason="KROVEX Joingate: Captcha verification completed")
            if roles_to_remove:
                await member.remove_roles(*roles_to_remove, reason="KROVEX Joingate: Quarantine role removed")

            await interaction.response.send_message(
                "✅ **Verification Successful!** Welcome to the server. You now have full access.",
                ephemeral=True,
            )
            logger.info("Joingate: Member %s (%s) verified via Captcha in guild %s", member, member.id, interaction.guild.id)
        except discord.Forbidden:
            await interaction.response.send_message(
                "⚠️ **Error:** I do not have permission to manage your roles. Please inform server administrators.",
                ephemeral=True,
            )
        except Exception as err:
            logger.error("Joingate verification error for user %s: %s", member.id, err)
            await interaction.response.send_message("An unexpected error occurred during role assignment.", ephemeral=True)


class JoingateVerifyView(discord.ui.View):
    """Persistent view for Joingate verification gate."""

    def __init__(self, bot: "DeathBot") -> None:
        super().__init__(timeout=None)
        self.bot = bot

    @discord.ui.button(
        label="Verify",
        style=discord.ButtonStyle.success,
        emoji="🛡️",
        custom_id="krovex:joingate:verify",
    )
    async def verify_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not interaction.guild or not isinstance(interaction.user, discord.Member):
            await interaction.response.send_message("Verification must be completed inside a server.", ephemeral=True)
            return

        if not hasattr(self.bot, "joingate_repo") or not self.bot.joingate_repo:
            await interaction.response.send_message("Verification service is unavailable.", ephemeral=True)
            return

        jg = await self.bot.joingate_repo.get(interaction.guild.id)
        if not jg or not jg.enabled:
            await interaction.response.send_message("Verification is currently disabled on this server.", ephemeral=True)
            return

        member = interaction.user
        if jg.verified_role_id and any(r.id == jg.verified_role_id for r in member.roles):
            await interaction.response.send_message("ℹ️ You are already verified in this server!", ephemeral=True)
            return

        if jg.verification_type == "captcha":
            n1 = random.randint(3, 25)
            n2 = random.randint(2, 20)
            modal = JoingateCaptchaModal(bot=self.bot, num1=n1, num2=n2)
            await interaction.response.send_modal(modal)
            return

        # Button mode - instant grant
        roles_to_add = []
        roles_to_remove = []

        if jg.verified_role_id:
            v_role = interaction.guild.get_role(jg.verified_role_id)
            if v_role and v_role not in member.roles:
                roles_to_add.append(v_role)

        if jg.unverified_role_id:
            u_role = interaction.guild.get_role(jg.unverified_role_id)
            if u_role and u_role in member.roles:
                roles_to_remove.append(u_role)

        try:
            if roles_to_add:
                await member.add_roles(*roles_to_add, reason="KROVEX Joingate: One-click verification passed")
            if roles_to_remove:
                await member.remove_roles(*roles_to_remove, reason="KROVEX Joingate: Quarantine role removed")

            await interaction.response.send_message(
                "✅ **Verification Complete!** You have been granted access to the server.",
                ephemeral=True,
            )
            logger.info("Joingate: Member %s (%s) verified via Button in guild %s", member, member.id, interaction.guild.id)
        except discord.Forbidden:
            await interaction.response.send_message(
                "⚠️ **Permission Error:** The bot cannot manage your roles. Ensure my role is higher than the verified role.",
                ephemeral=True,
            )
        except Exception as err:
            logger.error("Joingate button verification error: %s", err)
            await interaction.response.send_message("An unexpected error occurred during role assignment.", ephemeral=True)
