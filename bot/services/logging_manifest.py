"""Canonical manifest for KROVEX's automatic server logging channels.

Keep this manifest declarative. Channel creation and event routing consume the
same source of truth so a provisioned channel cannot silently lack a route.
"""

from __future__ import annotations

from typing import Final

LOG_CATEGORY_NAME: Final[str] = "⛨・KROVEX AUDIT VAULT"

# category key -> (Discord category display name, channel names)
LOG_CHANNEL_MANIFEST: Final[dict[str, tuple[str, ...]]] = {
    "member": (
        "member-join-logs",
        "member-leave-logs",
        "member-update-logs",
        "nickname-change-logs",
        "username-change-logs",
        "avatar-change-logs",
    ),
    "message": (
        "message-delete-logs",
        "message-edit-logs",
        "bulk-delete-logs",
        "message-pin-logs",
        "message-unpin-logs",
        "attachment-logs",
    ),
    "moderation": (
        "ban-logs",
        "unban-logs",
        "kick-logs",
        "timeout-logs",
        "warning-logs",
        "purge-logs",
        "mod-action-logs",
    ),
    "role": (
        "role-create-logs",
        "role-delete-logs",
        "role-update-logs",
        "role-add-logs",
        "role-remove-logs",
        "permission-change-logs",
    ),
    "channel": (
        "channel-create-logs",
        "channel-delete-logs",
        "channel-update-logs",
        "channel-permission-logs",
        "server-update-logs",
    ),
    "voice": (
        "voice-join-logs",
        "voice-leave-logs",
        "voice-move-logs",
        "voice-mute-logs",
        "voice-deafen-logs",
        "voice-disconnect-logs",
        "voice-stream-logs",
    ),
    "security": (
        "anti-nuke-logs",
        "anti-raid-logs",
        "anti-spam-logs",
        "suspicious-account-logs",
        "webhook-security-logs",
        "quarantine-logs",
        "security-incident-logs",
    ),
    "automation": (
        "bot-command-logs",
        "slash-command-logs",
        "failed-command-logs",
        "automod-logs",
        "verification-logs",
        "welcome-logs",
        "ticket-logs",
        "giveaway-logs",
    ),
    "system": (
        "bot-startup-logs",
        "bot-shutdown-logs",
        "bot-status-logs",
        "bot-error-logs",
        "database-logs",
        "backup-logs",
        "vault-logs",
        "api-logs",
        "performance-logs",
    ),
    "music": (
        "music-play-logs",
        "music-skip-logs",
        "music-stop-logs",
        "music-queue-logs",
        "music-error-logs",
    ),
    "community": (
        "invite-create-logs",
        "invite-delete-logs",
        "boost-logs",
        "emoji-logs",
        "sticker-logs",
        "event-logs",
        "stage-logs",
    ),
    "dashboard": (
        "dashboard-login-logs",
        "dashboard-settings-logs",
        "dashboard-admin-logs",
        "dashboard-security-logs",
    ),
}

LOG_CHANNEL_COUNT: Final[int] = sum(
    len(channels) for channels in LOG_CHANNEL_MANIFEST.values()
)

# These destinations contain operational or security-sensitive metadata.
OWNER_RESTRICTED_CHANNELS: Final[frozenset[str]] = frozenset(
    {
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
)
