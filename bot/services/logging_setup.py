"""Safe, idempotent provisioning for KROVEX's dedicated logging channels."""

from __future__ import annotations

from typing import Any, Dict, Optional

import discord

from bot.services.logging_manifest import LOG_CHANNEL_MANIFEST


class LoggingSetupError(RuntimeError):
    """Raised when logging destinations cannot be provisioned safely."""


async def provision_logging_channels(
    guild: discord.Guild,
    *,
    reason: str = "KROVEX automatic logging setup",
    logging_repo: Optional[Any] = None,
) -> Dict[str, discord.TextChannel]:
    """Create missing logging categories/channels and return a name-to-channel map.

    Existing channels are preserved. This routine never deletes or renames channels
    and never changes @everyone overwrites on pre-existing categories.
    """
    me = guild.me
    if me is None:
        raise LoggingSetupError("KROVEX's guild member is not available yet.")

    permissions = me.guild_permissions
    if not permissions.manage_channels:
        raise LoggingSetupError("KROVEX needs Manage Channels to create logging destinations.")

    if not permissions.view_channel or not permissions.send_messages or not permissions.embed_links:
        raise LoggingSetupError(
            "KROVEX needs View Channel, Send Messages and Embed Links to deliver logs."
        )

    bot_overwrite = discord.PermissionOverwrite(
        view_channel=True,
        send_messages=True,
        embed_links=True,
        read_message_history=True,
    )
    everyone_overwrite = discord.PermissionOverwrite(
        view_channel=False,
        send_messages=False,
    )
    staff_read_overwrite = discord.PermissionOverwrite(
        view_channel=True,
        send_messages=False,
        read_message_history=True,
    )
    moderator_categories = {
        "member", "message", "moderation", "role", "channel",
        "voice", "automation", "community", "music",
    }
    helper_categories = {"member", "automation", "community"}

    result: Dict[str, discord.TextChannel] = {}
    destination_records = {}
    for category_key, channel_names in LOG_CHANNEL_MANIFEST.items():
        display_name = f"{category_key.upper()} LOGS"
        guild_categories = getattr(guild, "categories", [])
        category = discord.utils.get(guild_categories, name=display_name) if isinstance(guild_categories, (list, tuple)) else None
        if not isinstance(category, discord.CategoryChannel):
            category = None

        category_overwrites = {
            guild.default_role: everyone_overwrite,
            me: bot_overwrite,
            **{
                role: staff_read_overwrite
                for role in (guild.roles if isinstance(getattr(guild, "roles", None), (list, tuple)) else [])
                if (
                    role.name.casefold().strip() in {"owner", "admin", "administrator"}
                    or (role.name.casefold().strip() in {"moderator", "mod"} and category_key in moderator_categories)
                    or (role.name.casefold().strip() in {"helper", "support"} and category_key in helper_categories)
                )
            },
        }

        if category is None:
            category = await guild.create_category(
                display_name,
                overwrites=category_overwrites,
                reason=reason,
            )
        else:
            # Preserve existing category access policy. Ensure only the bot's
            # own delivery permissions are present; do not rewrite staff roles.
            await category.set_permissions(
                me,
                overwrite=bot_overwrite,
                reason=reason,
            )
            # Preserve the category's manually configured ACLs for new child
            # channels; only the bot overwrite is ensured by this setup.
            category_overwrites = dict(category.overwrites)
            category_overwrites[me] = bot_overwrite

        for channel_name in channel_names:
            # Search guild-wide to avoid duplicating a channel that already exists
            # outside the expected category. Existing placement is preserved.
            guild_text_channels = getattr(guild, "text_channels", [])
            channel = discord.utils.get(guild_text_channels, name=channel_name) if isinstance(guild_text_channels, (list, tuple)) else None
            if not isinstance(channel, discord.TextChannel):
                channel = None
            if channel is None:
                channel = await category.create_text_channel(
                    channel_name,
                    topic=f"KROVEX dedicated event destination: {channel_name}",
                    # Explicit ACLs ensure new unsynchronised channels stay private.
                    overwrites=category_overwrites,
                    reason=reason,
                )
            else:
                await channel.set_permissions(
                    me,
                    overwrite=bot_overwrite,
                    reason=reason,
                )
            result[channel_name] = channel
            destination_records[channel_name] = (channel.id, getattr(channel, "category_id", None))

    persist = getattr(logging_repo, "set_channel_destinations", None)
    if callable(persist):
        await persist(guild.id, destination_records)

    return result
