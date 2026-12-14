"""KROVEX Automatic Server Role Setup & Hierarchy Service.

Creates and synchronizes a structured 20-role server hierarchy with granular
permissions, exact hex colors, idempotency, hierarchy guards, and rollback support.
Never deletes existing roles, never grants Administrator by default, and never
assigns staff roles automatically.
"""
from __future__ import annotations

import asyncio
import inspect
import os
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import discord

from bot.utils.logger import get_logger

logger = get_logger("death_bot.services.role_setup")

SETUP_VERSION = 1


def is_auto_role_setup_enabled() -> bool:
    """Return True only when AUTO_ROLE_SETUP=true is explicitly enabled."""
    return os.getenv("AUTO_ROLE_SETUP", "false").strip().lower() == "true"


@dataclass(frozen=True)
class RoleSpec:
    name: str
    color_hex: str
    category: str
    profile: str
    hoist: bool
    mentionable: bool = False


# Ordered highest -> lowest in intended Discord hierarchy.
SERVER_ROLE_HIERARCHY: List[RoleSpec] = [
    # Leadership
    RoleSpec("👑 Owner", "#E74C3C", "Leadership", "owner", hoist=True),
    RoleSpec("💎 Co-Owner", "#E056FD", "Leadership", "co_owner", hoist=True),
    RoleSpec("⚜️ Head Admin", "#F1C40F", "Leadership", "head_admin", hoist=True),
    RoleSpec("🛡️ Administrator", "#E67E22", "Leadership", "administrator", hoist=True),
    # Moderation
    RoleSpec("🔨 Head Moderator", "#3498DB", "Moderation", "head_moderator", hoist=True),
    RoleSpec("⚔️ Moderator", "#2980B9", "Moderation", "moderator", hoist=True),
    RoleSpec("🧹 Junior Moderator", "#1ABC9C", "Moderation", "junior_moderator", hoist=True),
    RoleSpec("🤝 Helper", "#2ECC71", "Moderation", "helper", hoist=True),
    # Special Members
    RoleSpec("💠 Server Booster", "#FF73FA", "Special Members", "community", hoist=False),
    RoleSpec("🌟 VIP", "#F39C12", "Special Members", "community", hoist=False),
    RoleSpec("🏆 OG Member", "#9B59B6", "Special Members", "community", hoist=False),
    RoleSpec("🎭 Event Winner", "#D35400", "Special Members", "community", hoist=False),
    # Community
    RoleSpec("💜 Regular", "#A78BFA", "Community", "community", hoist=False),
    RoleSpec("✨ Member", "#D8B4FE", "Community", "community", hoist=False),
    RoleSpec("🌱 New Member", "#95A5A6", "Community", "community", hoist=False),
    # Utility
    RoleSpec("🎮 Gamer", "#5865F2", "Utility", "utility", hoist=False),
    RoleSpec("🎧 Music Lover", "#9B59B6", "Utility", "utility", hoist=False),
    RoleSpec("🍿 Anime", "#E67E22", "Utility", "utility", hoist=False),
    RoleSpec("📢 Announcement Ping", "#2ECC71", "Utility", "utility", hoist=False),
    RoleSpec("🎉 Event Ping", "#3498DB", "Utility", "utility", hoist=False),
]


def permissions_for_profile(profile: str) -> discord.Permissions:
    """Return granular Discord Permissions for a role profile (never Administrator)."""
    if profile == "owner":
        # Full authority belongs to the actual Discord server owner.
        return discord.Permissions.none()
    if profile in ("co_owner", "head_admin"):
        return discord.Permissions(
            manage_channels=True,
            manage_messages=True,
            manage_events=True,
            manage_nicknames=True,
            kick_members=True,
            ban_members=True,
            moderate_members=True,
            view_audit_log=True,
        )
    if profile == "administrator":
        return discord.Permissions(
            manage_messages=True,
            manage_channels=True,
            manage_events=True,
            kick_members=True,
            ban_members=True,
            moderate_members=True,
        )
    if profile == "head_moderator":
        return discord.Permissions(
            manage_messages=True,
            kick_members=True,
            ban_members=True,
            moderate_members=True,
            view_audit_log=True,
        )
    if profile == "moderator":
        return discord.Permissions(
            manage_messages=True,
            kick_members=True,
            moderate_members=True,
            view_audit_log=True,
        )
    if profile == "junior_moderator":
        return discord.Permissions(
            manage_messages=True,
            moderate_members=True,
        )
    if profile == "helper":
        return discord.Permissions(
            view_channel=True,
            send_messages=True,
            read_message_history=True,
        )
    return discord.Permissions.none()


def _color_from_hex(color_hex: str) -> discord.Color:
    return discord.Color(int(color_hex.lstrip("#"), 16))


def preview_role_setup(guild: discord.Guild) -> Dict[str, Any]:
    """Inspect guild permissions, hierarchy, and missing/existing roles without mutating Discord."""
    me = getattr(guild, "me", None)
    existing_by_name = {
        getattr(r, "name", ""): r
        for r in (getattr(guild, "roles", []) or [])
        if getattr(r, "name", None)
    }
    permission_issues: List[str] = []
    hierarchy_issues: List[str] = []

    if me is None:
        permission_issues.append("Bot guild member is unavailable.")
    else:
        perms = getattr(me, "guild_permissions", None)
        if not (perms and getattr(perms, "manage_roles", False)):
            permission_issues.append("KROVEX is missing the **Manage Roles** permission.")

    to_create: List[RoleSpec] = []
    existing: List[RoleSpec] = []
    bot_top_pos = getattr(getattr(me, "top_role", None), "position", 0) if me else 0

    for spec in SERVER_ROLE_HIERARCHY:
        role = existing_by_name.get(spec.name)
        if role is None:
            to_create.append(spec)
        else:
            existing.append(spec)
            if me and getattr(role, "position", 0) >= bot_top_pos and bot_top_pos > 0:
                hierarchy_issues.append(
                    f"Existing role `{spec.name}` (pos {role.position}) is >= bot top role (pos {bot_top_pos})."
                )

    return {
        "to_create": to_create,
        "existing": existing,
        "permission_issues": permission_issues,
        "hierarchy_issues": hierarchy_issues,
        "bot_top_position": bot_top_pos,
    }


async def _upsert_record(
    role_repo: Any,
    guild_id: int,
    spec: RoleSpec,
    role_id: Optional[int],
    status: str,
) -> None:
    if role_repo is None or not callable(getattr(role_repo, "upsert_role_record", None)):
        return
    res = role_repo.upsert_role_record(
        guild_id=guild_id,
        role_name=spec.name,
        role_id=role_id,
        role_color=spec.color_hex,
        permission_profile=spec.profile,
        creation_status=status,
        setup_version=SETUP_VERSION,
    )
    if inspect.isawaitable(res):
        await res


async def run_role_setup(
    guild: discord.Guild,
    *,
    sync_hierarchy: bool = False,
    role_repo: Optional[Any] = None,
    rollback_on_failure: bool = True,
    reason: str = "KROVEX Automatic Server Role Setup",
) -> Dict[str, Any]:
    """Create missing roles (lowest -> highest) without deleting or modifying existing roles."""
    preview = preview_role_setup(guild)
    if preview["permission_issues"]:
        return {
            "ok": False,
            "created": [],
            "existing": preview["existing"],
            "failed": [],
            "rolled_back": [],
            "permission_issues": preview["permission_issues"],
            "hierarchy_issues": preview["hierarchy_issues"],
        }

    me = guild.me
    bot_top_pos = getattr(getattr(me, "top_role", None), "position", 0) if me else 0
    existing_by_name = {
        getattr(r, "name", ""): r
        for r in (getattr(guild, "roles", []) or [])
        if getattr(r, "name", None)
    }

    created_roles: List[discord.Role] = []
    created_specs: List[RoleSpec] = []
    existing_specs: List[RoleSpec] = []
    failed: List[str] = []
    hierarchy_issues: List[str] = list(preview["hierarchy_issues"])
    rolled_back: List[str] = []

    # Create from lowest to highest so natural position order matches SERVER_ROLE_HIERARCHY.
    ordered_roles: List[tuple[RoleSpec, discord.Role]] = []
    for spec in reversed(SERVER_ROLE_HIERARCHY):
        existing_role = existing_by_name.get(spec.name)
        if existing_role is not None:
            existing_specs.append(spec)
            ordered_roles.append((spec, existing_role))
            await _upsert_record(role_repo, guild.id, spec, getattr(existing_role, "id", None), "existing")
            continue

        try:
            perms = permissions_for_profile(spec.profile)
            new_role = await guild.create_role(
                name=spec.name,
                permissions=perms,
                color=_color_from_hex(spec.color_hex),
                hoist=spec.hoist,
                mentionable=spec.mentionable,
                reason=reason,
            )
            created_roles.append(new_role)
            created_specs.append(spec)
            ordered_roles.append((spec, new_role))
            logger.info("Created role '%s' (%s) in guild %s", spec.name, new_role.id, guild.id)
            await _upsert_record(role_repo, guild.id, spec, getattr(new_role, "id", None), "created")
        except (discord.Forbidden, discord.HTTPException) as exc:
            err_msg = f"{spec.name}: {type(exc).__name__}: {exc}"
            failed.append(err_msg)
            logger.warning("Failed to create role '%s' in guild %s: %s", spec.name, guild.id, exc)
            await _upsert_record(role_repo, guild.id, spec, None, "failed")
            if rollback_on_failure and created_roles:
                for cr in reversed(created_roles):
                    try:
                        await cr.delete(reason="KROVEX Role Setup Rollback after failure")
                        rolled_back.append(cr.name)
                    except Exception:
                        pass
                for cs in created_specs:
                    await _upsert_record(role_repo, guild.id, cs, None, "rolled_back")
                return {
                    "ok": False,
                    "created": [],
                    "existing": existing_specs,
                    "failed": failed,
                    "rolled_back": rolled_back,
                    "permission_issues": [],
                    "hierarchy_issues": hierarchy_issues,
                }

    # Optional hierarchy sync (only for roles strictly below bot's highest role)
    if sync_hierarchy and bot_top_pos > 1 and ordered_roles:
        max_assignable = max(1, bot_top_pos - 1)
        # ordered_roles is currently lowest -> highest
        positions: Dict[discord.Role, int] = {}
        start_pos = max(1, max_assignable - len(ordered_roles) + 1)
        for idx, (spec, role_obj) in enumerate(ordered_roles):
            current_pos = getattr(role_obj, "position", 0)
            if current_pos >= bot_top_pos:
                hierarchy_issues.append(f"Skipped moving `{spec.name}` (above/equal to bot top role).")
                continue
            target_pos = min(max_assignable, start_pos + idx)
            positions[role_obj] = target_pos
        if positions and hasattr(guild, "edit_role_positions"):
            try:
                await guild.edit_role_positions(positions=positions, reason="KROVEX Role Hierarchy Sync")
            except (discord.Forbidden, discord.HTTPException) as exc:
                hierarchy_issues.append(f"Hierarchy sync partially skipped: {type(exc).__name__}")

    return {
        "ok": len(failed) == 0,
        "created": created_specs,
        "existing": existing_specs,
        "failed": failed,
        "rolled_back": rolled_back,
        "permission_issues": [],
        "hierarchy_issues": hierarchy_issues,
    }


async def get_role_setup_status(guild: discord.Guild, role_repo: Optional[Any] = None) -> Dict[str, Any]:
    """Return live + persisted role setup status for a guild."""
    preview = preview_role_setup(guild)
    records: List[Dict[str, Any]] = []
    if role_repo and callable(getattr(role_repo, "get_guild_role_records", None)):
        res = role_repo.get_guild_role_records(guild.id)
        if inspect.isawaitable(res):
            res = await res
        if isinstance(res, list):
            records = res
    return {
        "total_defined": len(SERVER_ROLE_HIERARCHY),
        "present_count": len(preview["existing"]),
        "missing_count": len(preview["to_create"]),
        "missing_names": [s.name for s in preview["to_create"]],
        "permission_issues": preview["permission_issues"],
        "hierarchy_issues": preview["hierarchy_issues"],
        "db_records": len(records),
    }
