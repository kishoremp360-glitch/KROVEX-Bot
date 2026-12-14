"""Server Intelligence service: Blueprints, Permission Auditor, Config Diff, and Health."""
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

import discord

from bot.services.logging_manifest import LOG_CHANNEL_MANIFEST, OWNER_RESTRICTED_CHANNELS
from bot.services.security_service import capture_guild_structure_snapshot, diff_guild_structure

DANGEROUS_PERMISSIONS = (
    "administrator",
    "manage_guild",
    "manage_roles",
    "manage_channels",
    "manage_webhooks",
    "ban_members",
    "kick_members",
)


def audit_guild_permissions(guild: discord.Guild) -> Dict[str, Any]:
    """Audit roles and channels for dangerous permissions or public sensitive log access."""
    risky_roles: List[Dict[str, Any]] = []
    everyone_risks: List[str] = []
    public_sensitive_channels: List[str] = []

    default_role = getattr(guild, "default_role", None)
    if default_role is not None:
        perms = getattr(default_role, "permissions", None)
        if perms:
            for perm_name in DANGEROUS_PERMISSIONS:
                if getattr(perms, perm_name, False):
                    everyone_risks.append(perm_name)

    for role in getattr(guild, "roles", []) or []:
        if role == default_role or getattr(role, "managed", False):
            continue
        perms = getattr(role, "permissions", None)
        if not perms:
            continue
        found = [p for p in DANGEROUS_PERMISSIONS if getattr(perms, p, False)]
        if found:
            risky_roles.append({
                "name": getattr(role, "name", "unknown"),
                "id": getattr(role, "id", 0),
                "permissions": found,
            })

    for ch in getattr(guild, "text_channels", []) or []:
        ch_name = getattr(ch, "name", "")
        if ch_name in OWNER_RESTRICTED_CHANNELS and default_role is not None and hasattr(ch, "overwrites_for"):
            ow = ch.overwrites_for(default_role)
            if getattr(ow, "view_channel", None) is not False:
                public_sensitive_channels.append(ch_name)

    score = max(
        0,
        100 - (len(everyone_risks) * 25) - (len(public_sensitive_channels) * 15) - (max(0, len(risky_roles) - 3) * 5),
    )
    return {
        "score": score,
        "everyone_risks": everyone_risks,
        "risky_roles": risky_roles,
        "public_sensitive_channels": public_sensitive_channels,
    }


def validate_blueprint_payload(raw_json: str) -> tuple[bool, str, Optional[Dict[str, Any]]]:
    """Validate an imported server blueprint JSON string without applying destructive changes."""
    try:
        data = json.loads(raw_json)
    except json.JSONDecodeError as exc:
        return False, f"Invalid JSON: {exc}", None

    if not isinstance(data, dict):
        return False, "Blueprint root must be a JSON object.", None

    structure = data.get("structure") if "structure" in data and isinstance(data["structure"], dict) else data
    roles = structure.get("roles")
    channels = structure.get("channels")
    if not isinstance(roles, list) or not isinstance(channels, list):
        return False, "Blueprint must contain 'roles' and 'channels' lists.", None

    return True, f"Valid blueprint ({len(roles)} roles, {len(channels)} channels).", structure


async def compute_server_health(bot: Any, guild: discord.Guild) -> Dict[str, Any]:
    """Aggregate logging, security, role setup, and database health for a guild."""
    total_manifest = sum(len(v) for v in LOG_CHANNEL_MANIFEST.values())
    logging_repo = getattr(bot, "logging_repo", None)
    destinations = {}
    outbox_counts = {"pending": 0, "sent": 0, "dead": 0}
    if logging_repo:
        if hasattr(logging_repo, "get_channel_destinations"):
            destinations = await logging_repo.get_channel_destinations(guild.id)
        if hasattr(logging_repo, "get_log_delivery_counts"):
            outbox_counts = await logging_repo.get_log_delivery_counts(guild.id)

    sec_repo = getattr(bot, "security_repo", None)
    sec_settings = await sec_repo.get_settings(guild.id) if (sec_repo and hasattr(sec_repo, "get_settings")) else {}
    perm_audit = audit_guild_permissions(guild)

    return {
        "logging_destinations": len(destinations) if isinstance(destinations, dict) else 0,
        "logging_total": total_manifest,
        "outbox_pending": int(outbox_counts.get("pending", 0)),
        "outbox_dead": int(outbox_counts.get("dead", 0)),
        "anti_nuke": bool(sec_settings.get("anti_nuke", 0)) if isinstance(sec_settings, dict) else False,
        "anti_raid": bool(sec_settings.get("anti_raid", 0)) if isinstance(sec_settings, dict) else False,
        "permission_score": perm_audit["score"],
        "everyone_risks": perm_audit["everyone_risks"],
    }


__all__ = [
    "audit_guild_permissions",
    "capture_guild_structure_snapshot",
    "compute_server_health",
    "diff_guild_structure",
    "validate_blueprint_payload",
]
