"""Safe, idempotent provisioning for KROVEX's dedicated Cyber Void logging channels."""

from __future__ import annotations

import inspect
from typing import Any, Dict, Iterable, List, Optional, Tuple

import discord

from bot.services.logging_manifest import (
    LOG_CATEGORY_TITLES,
    LOG_CHANNEL_MANIFEST,
    OWNER_RESTRICTED_CHANNELS,
)


class LoggingSetupError(RuntimeError):
    """Raised when logging destinations cannot be provisioned safely."""


async def provision_logging_channels_with_summary(
    guild: discord.Guild,
    *,
    reason: str = "KROVEX automatic logging setup",
    logging_repo: Optional[Any] = None,
    categories: Optional[Iterable[str]] = None,
) -> Tuple[Dict[str, discord.TextChannel], Dict[str, Any]]:
    """Create missing Cyber Void logging categories/channels and return (channels, summary).

    Existing channels are preserved. This routine never deletes or renames channels
    and never overwrites manually configured ACLs on pre-existing categories/channels.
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

    saved_destinations: Dict[str, Dict[str, Optional[int]]] = {}
    get_dest = getattr(logging_repo, "get_channel_destinations", None) if logging_repo else None
    if callable(get_dest):
        try:
            dest_res = get_dest(guild.id)
            if inspect.isawaitable(dest_res):
                dest_res = await dest_res
            if isinstance(dest_res, dict):
                saved_destinations = dest_res
        except Exception:
            saved_destinations = {}

    summary: Dict[str, Any] = {
        "categories_found": 0,
        "categories_created": 0,
        "channels_found": 0,
        "channels_created": 0,
        "channels_repaired": 0,
        "permission_issues": [],
        "failed_operations": [],
    }

    result: Dict[str, discord.TextChannel] = {}
    destination_records: Dict[str, Tuple[int, Optional[int]]] = {}
    guild_roles = guild.roles if isinstance(getattr(guild, "roles", None), (list, tuple)) else []

    selected_keys = set(categories) if categories is not None else None
    for category_key, channel_names in LOG_CHANNEL_MANIFEST.items():
        if selected_keys is not None and category_key not in selected_keys:
            continue
        display_name = LOG_CATEGORY_TITLES.get(category_key, f"{category_key.upper()} LOGS")
        guild_categories = getattr(guild, "categories", [])
        category = (
            discord.utils.get(guild_categories, name=display_name)
            if isinstance(guild_categories, (list, tuple))
            else None
        )
        if not isinstance(category, discord.CategoryChannel):
            category = None

        def _is_admin_role(r: Any) -> bool:
            r_name = (getattr(r, "name", "") or "").casefold().strip()
            r_perms = getattr(r, "permissions", None)
            return r_name in {"owner", "admin", "administrator"} or bool(
                r_perms and getattr(r_perms, "administrator", False)
            )

        guild_owner = getattr(guild, "owner", None)
        owner_override = {guild_owner: staff_read_overwrite} if isinstance(guild_owner, discord.Member) else {}

        category_overwrites: Dict[Any, discord.PermissionOverwrite] = {
            guild.default_role: everyone_overwrite,
            me: bot_overwrite,
            **owner_override,
            **{
                role: staff_read_overwrite
                for role in guild_roles
                if (
                    _is_admin_role(role)
                    or (role.name.casefold().strip() in {"moderator", "mod"} and category_key in moderator_categories)
                    or (role.name.casefold().strip() in {"helper", "support"} and category_key in helper_categories)
                )
            },
        }
        owner_admin_only_overwrites: Dict[Any, discord.PermissionOverwrite] = {
            guild.default_role: everyone_overwrite,
            me: bot_overwrite,
            **owner_override,
            **{
                role: staff_read_overwrite
                for role in guild_roles
                if _is_admin_role(role)
            },
        }

        if category is None:
            try:
                category = await guild.create_category(
                    display_name,
                    overwrites=category_overwrites,
                    reason=reason,
                )
                summary["categories_created"] += 1
            except discord.Forbidden as exc:
                summary["permission_issues"].append(f"Category {display_name}: Forbidden ({exc})")
                summary["failed_operations"].append(f"create_category:{display_name}")
                continue
            except discord.HTTPException as exc:
                summary["failed_operations"].append(f"create_category:{display_name} ({type(exc).__name__})")
                continue
        else:
            summary["categories_found"] += 1
            try:
                await category.set_permissions(
                    me,
                    overwrite=bot_overwrite,
                    reason=reason,
                )
            except discord.Forbidden as exc:
                summary["permission_issues"].append(f"Category {display_name} ACL: Forbidden ({exc})")
            except discord.HTTPException:
                pass
            # Preserve existing category ACLs; only ensure bot overwrite is present.
            category_overwrites = dict(getattr(category, "overwrites", {}) or {})
            category_overwrites[me] = bot_overwrite

        for channel_name in channel_names:
            channel: Optional[discord.TextChannel] = None
            repaired = False

            # 1. Reuse previously registered destination if still valid in this guild.
            saved_rec = saved_destinations.get(channel_name, {})
            saved_id = saved_rec.get("channel_id") if isinstance(saved_rec, dict) else None
            if saved_id:
                maybe_ch = guild.get_channel(int(saved_id))
                if isinstance(maybe_ch, discord.TextChannel):
                    channel = maybe_ch

            # 2. Otherwise search guild-wide by exact Cyber Void channel name.
            if channel is None:
                guild_text_channels = getattr(guild, "text_channels", [])
                found = (
                    discord.utils.get(guild_text_channels, name=channel_name)
                    if isinstance(guild_text_channels, (list, tuple))
                    else None
                )
                if isinstance(found, discord.TextChannel):
                    channel = found
                    if saved_id != found.id:
                        repaired = True

            if channel is None:
                child_overwrites = (
                    owner_admin_only_overwrites
                    if channel_name in OWNER_RESTRICTED_CHANNELS
                    else category_overwrites
                )
                try:
                    channel = await category.create_text_channel(
                        channel_name,
                        topic=f"KROVEX Cyber Void destination: {channel_name}",
                        overwrites=child_overwrites,
                        reason=reason,
                    )
                    summary["channels_created"] += 1
                except discord.Forbidden as exc:
                    summary["permission_issues"].append(f"#{channel_name}: Forbidden ({exc})")
                    summary["failed_operations"].append(f"create_channel:{channel_name}")
                    continue
                except discord.HTTPException as exc:
                    summary["failed_operations"].append(f"create_channel:{channel_name} ({type(exc).__name__})")
                    continue
            else:
                summary["channels_found"] += 1
                try:
                    await channel.set_permissions(
                        me,
                        overwrite=bot_overwrite,
                        reason=reason,
                    )
                except discord.Forbidden as exc:
                    summary["permission_issues"].append(f"#{channel_name} ACL: Forbidden ({exc})")
                except discord.HTTPException:
                    pass
                if repaired:
                    summary["channels_repaired"] += 1

            result[channel_name] = channel
            destination_records[channel_name] = (channel.id, getattr(channel, "category_id", None))

    persist = getattr(logging_repo, "set_channel_destinations", None)
    if callable(persist) and destination_records:
        persist_res = persist(guild.id, destination_records)
        if inspect.isawaitable(persist_res):
            await persist_res

    return result, summary


async def provision_logging_channels(
    guild: discord.Guild,
    *,
    reason: str = "KROVEX automatic logging setup",
    logging_repo: Optional[Any] = None,
    categories: Optional[Iterable[str]] = None,
) -> Dict[str, discord.TextChannel]:
    """Create missing logging categories/channels and return a name-to-channel map."""
    channels, _ = await provision_logging_channels_with_summary(
        guild,
        reason=reason,
        logging_repo=logging_repo,
        categories=categories,
    )
    return channels
