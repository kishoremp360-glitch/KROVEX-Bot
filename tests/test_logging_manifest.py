"""Contract tests for the dedicated KROVEX logging manifest."""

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
