"""Contract tests for the dedicated KROVEX logging manifest."""

from bot.services.logging_service import EVENT_CHANNEL_MAP
from bot.services.logging_manifest import (
    LOG_CHANNEL_MANIFEST,
    LOG_CHANNEL_COUNT,
    OWNER_RESTRICTED_CHANNELS,
)


def test_logging_manifest_has_twelve_categories_and_seventy_seven_channels():
    assert len(LOG_CHANNEL_MANIFEST) == 12
    assert LOG_CHANNEL_COUNT == 77


def test_logging_manifest_channel_names_are_unique_and_discord_safe():
    names = [name for channels in LOG_CHANNEL_MANIFEST.values() for name in channels]
    assert len(names) == len(set(names))
    assert all(name == name.lower() for name in names)
    assert all(" " not in name for name in names)
    assert all(1 <= len(name) <= 100 for name in names)


def test_sensitive_destinations_are_in_manifest():
    names = {name for channels in LOG_CHANNEL_MANIFEST.values() for name in channels}
    assert OWNER_RESTRICTED_CHANNELS <= names


def test_all_supported_event_types_have_dedicated_destinations():
    expected_events = {
        "msg_delete", "msg_edit", "bulk_delete",
        "member_join", "member_leave", "member_update", "nick_change", "role_change", "role_add", "role_remove",
        "role_create", "role_delete", "role_update", "role_permissions_update",
        "status_change", "voice_join", "voice_leave", "voice_move", "voice_mute", "voice_deafen", "voice_disconnect", "voice_stream",
        "channel_create", "channel_delete", "channel_update", "channel_permission_update", "server_update",
        "invite_create", "invite_delete", "boost_change", "emoji_update", "sticker_update",
        "scheduled_event", "stage_event", "stage_update", "message_pin", "message_unpin", "attachment",
        "bot_command", "slash_command", "failed_app_command", "username_change", "avatar_change",
        "failed_command", "mod_action", "warning", "kick", "ban", "unban", "timeout", "purge",
        "anti_nuke", "anti_raid", "anti_spam", "suspicious_account", "webhook_security",
        "quarantine", "security_incident", "automod", "verification", "welcome", "ticket", "giveaway",
        "music_play", "music_skip", "music_stop", "music_queue", "music_error",
        "bot_startup", "bot_shutdown", "bot_error", "database", "backup", "vault", "api", "performance",
        "dashboard_login", "dashboard_settings", "dashboard_admin", "dashboard_security",
    }
    manifest_channels = {
        name for channels in LOG_CHANNEL_MANIFEST.values() for name in channels
    }
    assert set(EVENT_CHANNEL_MAP) == expected_events
    assert set(EVENT_CHANNEL_MAP.values()) == manifest_channels
