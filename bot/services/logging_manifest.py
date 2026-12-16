"""Centralized manifest for KROVEX's 12 logging categories and 77 channels."""
from __future__ import annotations

from typing import Dict, List, Set

LOG_CATEGORY_NAME = "⛨・KROVEX AUDIT VAULT"

CYBER_VOID_COLORS: Dict[str, int] = {
    "purple": 0x8B5CF6,
    "cyan": 0x22D3EE,
    "success": 0x22C55E,
    "warning": 0xF59E0B,
    "error": 0xEF4444,
}

LOG_CATEGORY_TITLES: Dict[str, str] = {
    "member": "MEMBER LOGS",
    "message": "MESSAGE LOGS",
    "moderation": "MODERATION LOGS",
    "role": "ROLE LOGS",
    "channel": "CHANNEL LOGS",
    "voice": "VOICE LOGS",
    "security": "SECURITY LOGS",
    "automation": "AUTOMATION LOGS",
    "community": "COMMUNITY LOGS",
}

LOG_CHANNEL_MANIFEST: Dict[str, List[str]] = {
    "member": [
        "member-join-logs",
        "member-leave-logs",
        "member-update-logs",
        "nickname-change-logs",
        "username-change-logs",
        "avatar-change-logs",
    ],
    "message": [
        "message-delete-logs",
        "message-edit-logs",
        "bulk-delete-logs",
        "message-pin-logs",
        "message-unpin-logs",
        "attachment-logs",
    ],
    "moderation": [
        "ban-logs",
        "unban-logs",
        "kick-logs",
        "timeout-logs",
        "warning-logs",
        "purge-logs",
        "mod-action-logs",
    ],
    "role": [
        "role-create-logs",
        "role-delete-logs",
        "role-update-logs",
        "role-add-logs",
        "role-remove-logs",
        "permission-change-logs",
    ],
    "channel": [
        "channel-create-logs",
        "channel-delete-logs",
        "channel-update-logs",
        "channel-permission-logs",
        "server-update-logs",
    ],
    "voice": [
        "voice-join-logs",
        "voice-leave-logs",
        "voice-move-logs",
        "voice-mute-logs",
        "voice-deafen-logs",
        "voice-disconnect-logs",
        "voice-stream-logs",
    ],
    "security": [
        "anti-nuke-logs",
        "anti-raid-logs",
        "anti-spam-logs",
        "suspicious-account-logs",
        "webhook-security-logs",
        "quarantine-logs",
        "security-incident-logs",
    ],
    "automation": [
        "bot-command-logs",
        "slash-command-logs",
        "failed-command-logs",
        "automod-logs",
        "verification-logs",
        "welcome-logs",
        "ticket-logs",
        "giveaway-logs",
    ],
    "system": [
        "bot-startup-logs",
        "bot-shutdown-logs",
        "bot-status-logs",
        "bot-error-logs",
        "database-logs",
        "backup-logs",
        "vault-logs",
        "api-logs",
        "performance-logs",
    ],
    "music": [
        "music-play-logs",
        "music-skip-logs",
        "music-stop-logs",
        "music-queue-logs",
        "music-error-logs",
    ],
    "community": [
        "invite-create-logs",
        "invite-delete-logs",
        "boost-logs",
        "emoji-logs",
        "sticker-logs",
        "event-logs",
        "stage-logs",
    ],
    "dashboard": [
        "dashboard-login-logs",
        "dashboard-settings-logs",
        "dashboard-admin-logs",
        "dashboard-security-logs",
    ],
}

# Fallback mapping from Cyber Void names back to normal *-logs channel names.
NEW_TO_LEGACY_CHANNEL_MAP: Dict[str, str] = {
    "member-join-logs": "identity-arrivals",
    "member-leave-logs": "identity-departures",
    "member-update-logs": "identity-evolution",
    "nickname-change-logs": "identity-aliases",
    "username-change-logs": "identity-signatures",
    "avatar-change-logs": "identity-visuals",
    "message-delete-logs": "message-erasure",
    "message-edit-logs": "message-revisions",
    "bulk-delete-logs": "message-purge",
    "message-pin-logs": "message-pins",
    "message-unpin-logs": "message-unpins",
    "attachment-logs": "message-attachments",
    "ban-logs": "protocol-banishment",
    "unban-logs": "protocol-restoration",
    "kick-logs": "protocol-ejection",
    "timeout-logs": "protocol-time-lock",
    "warning-logs": "protocol-warnings",
    "purge-logs": "protocol-cleansing",
    "mod-action-logs": "protocol-operations",
    "role-create-logs": "matrix-genesis",
    "role-delete-logs": "matrix-deletion",
    "role-update-logs": "matrix-evolution",
    "role-add-logs": "matrix-assignment",
    "role-remove-logs": "matrix-revocation",
    "permission-change-logs": "matrix-permission-shift",
    "channel-create-logs": "grid-genesis",
    "channel-delete-logs": "grid-erasure",
    "channel-update-logs": "grid-evolution",
    "channel-permission-logs": "grid-access-control",
    "server-update-logs": "grid-server-state",
    "voice-join-logs": "frequency-arrivals",
    "voice-leave-logs": "frequency-departures",
    "voice-move-logs": "frequency-transfers",
    "voice-mute-logs": "frequency-mute-state",
    "voice-deafen-logs": "frequency-deafen-state",
    "voice-disconnect-logs": "frequency-disconnects",
    "voice-stream-logs": "frequency-broadcasts",
    "anti-nuke-logs": "threat-nuke-detection",
    "anti-raid-logs": "threat-raid-detection",
    "anti-spam-logs": "threat-spam-detection",
    "suspicious-account-logs": "threat-identity-scan",
    "webhook-security-logs": "threat-webhook-watch",
    "quarantine-logs": "threat-containment",
    "security-incident-logs": "threat-incident-center",
    "bot-command-logs": "core-command-trace",
    "slash-command-logs": "core-slash-interface",
    "failed-command-logs": "core-failure-trace",
    "automod-logs": "core-auto-enforcement",
    "verification-logs": "core-verification-gate",
    "welcome-logs": "core-welcome-sequence",
    "ticket-logs": "core-ticket-operations",
    "giveaway-logs": "core-giveaway-engine",
    "bot-startup-logs": "system-boot-sequence",
    "bot-shutdown-logs": "system-shutdown-sequence",
    "bot-status-logs": "system-presence-state",
    "bot-error-logs": "system-error-terminal",
    "database-logs": "system-database-watch",
    "backup-logs": "system-backup-vault",
    "vault-logs": "system-vault-integrity",
    "api-logs": "system-api-monitor",
    "performance-logs": "system-performance-pulse",
    "music-play-logs": "audio-playback",
    "music-skip-logs": "audio-skip-sequence",
    "music-stop-logs": "audio-session-termination",
    "music-queue-logs": "audio-queue-state",
    "music-error-logs": "audio-engine-errors",
    "invite-create-logs": "signal-invite-genesis",
    "invite-delete-logs": "signal-invite-revocation",
    "boost-logs": "signal-boost-events",
    "emoji-logs": "signal-emoji-registry",
    "sticker-logs": "signal-sticker-registry",
    "event-logs": "signal-event-calendar",
    "stage-logs": "signal-stage-activity",
    "dashboard-login-logs": "control-authentication",
    "dashboard-settings-logs": "control-configuration",
    "dashboard-admin-logs": "control-operator-actions",
    "dashboard-security-logs": "control-security-monitor",
}

LEGACY_CHANNEL_MIGRATION_MAP: Dict[str, str] = {
    alt_name: normal_name for normal_name, alt_name in NEW_TO_LEGACY_CHANNEL_MAP.items()
}

# Sensitive destinations restricted to server owner and administrators.
OWNER_RESTRICTED_CHANNELS: Set[str] = {
    "bot-error-logs",
    "database-logs",
    "backup-logs",
    "vault-logs",
    "anti-nuke-logs",
    "anti-raid-logs",
    "security-incident-logs",
    "dashboard-login-logs",
    "dashboard-admin-logs",
    "dashboard-security-logs",
}


def all_manifest_channels() -> List[str]:
    """Return all 77 dedicated channel names in manifest order."""
    return [channel for channels in LOG_CHANNEL_MANIFEST.values() for channel in channels]


LOG_CHANNEL_COUNT: int = sum(len(channels) for channels in LOG_CHANNEL_MANIFEST.values())
