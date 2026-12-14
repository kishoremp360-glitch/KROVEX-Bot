"""Regression tests for the current KROVEX logging architecture."""

from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from bot.services.logging_manifest import LOG_CHANNEL_COUNT, LOG_CHANNEL_MANIFEST
from bot.services.logging_service import EVENT_CHANNEL_MAP, LoggingService


@pytest.fixture
def mock_bot():
    bot = MagicMock()
    bot.user = MagicMock()
    bot.user.id = 1570428426974662718
    bot.logging_repo = MagicMock()
    bot.logging_repo.get_settings = AsyncMock(return_value={"logging_enabled": 1})
    bot.logging_repo.get_channel_destinations = AsyncMock(return_value={})
    bot.logging_repo.is_logging_enabled = AsyncMock(return_value=True)
    bot.logging_repo.is_event_enabled = AsyncMock(return_value=True)
    bot.logging_repo.log_event = AsyncMock()
    return bot


def test_manifest_contains_twelve_categories_and_seventy_seven_channels():
    assert len(LOG_CHANNEL_MANIFEST) == 12
    assert LOG_CHANNEL_COUNT == 77
    names = [name for channels in LOG_CHANNEL_MANIFEST.values() for name in channels]
    assert len(names) == len(set(names))


def test_every_current_gateway_event_routes_to_a_real_manifest_channel():
    manifest_channels = {
        name for channels in LOG_CHANNEL_MANIFEST.values() for name in channels
    }
    assert len(EVENT_CHANNEL_MAP) == 80
    assert set(EVENT_CHANNEL_MAP.values()) <= manifest_channels


@pytest.mark.asyncio
async def test_event_uses_its_dedicated_channel_and_persists_audit_record(mock_bot):
    service = LoggingService(mock_bot)
    guild = MagicMock(spec=discord.Guild)
    guild.id = 111222

    dedicated = MagicMock(spec=discord.TextChannel)
    dedicated.id = 7001
    dedicated.name = "message-delete-logs"
    dedicated.send = AsyncMock()
    guild.text_channels = [dedicated]

    embed = discord.Embed(title="Test deletion", description="A message was deleted")
    await service._emit_log(
        guild,
        "messages",
        "msg_delete",
        embed,
        "Deleted message in test channel",
        actor_id=101,
        target_id=202,
    )

    dedicated.send.assert_awaited_once()
    assert "KROVEX" in dedicated.send.call_args.kwargs["embed"].footer.text
    assert dedicated.send.call_args.kwargs["allowed_mentions"].everyone is False
    mock_bot.logging_repo.log_event.assert_awaited_once_with(
        111222,
        "msg_delete",
        "Deleted message in test channel",
        101,
        202,
    )


@pytest.mark.asyncio
async def test_delivery_failure_is_recorded_in_audit_details(mock_bot):
    service = LoggingService(mock_bot)
    guild = MagicMock(spec=discord.Guild)
    guild.id = 111222

    dedicated = MagicMock(spec=discord.TextChannel)
    dedicated.id = 7002
    dedicated.name = "message-delete-logs"
    dedicated.send = AsyncMock(side_effect=discord.Forbidden(MagicMock(), "missing permissions"))
    guild.text_channels = [dedicated]

    await service._emit_log(
        guild,
        "messages",
        "msg_delete",
        discord.Embed(title="Test"),
        "Deletion details",
    )

    mock_bot.logging_repo.log_event.assert_awaited_once()
    saved_details = mock_bot.logging_repo.log_event.call_args.args[2]
    assert saved_details.startswith("Deletion details")
    assert "[delivery_failed:" in saved_details


@pytest.mark.asyncio
async def test_internal_security_event_bridge_posts_to_security_incident_channel(mock_bot):
    service = LoggingService(mock_bot)
    guild = MagicMock(spec=discord.Guild)
    guild.id = 987654

    destination = MagicMock(spec=discord.TextChannel)
    destination.id = 7003
    destination.name = "security-incident-logs"
    destination.send = AsyncMock()
    guild.text_channels = [destination]

    await service.on_krovex_audit_event(
        guild,
        "security_incident",
        "Security Incident Recorded",
        "A test incident was detected.",
        actor_id=111,
        target_id=222,
        color=0xFB4565,
    )

    destination.send.assert_awaited_once()
    mock_bot.logging_repo.log_event.assert_awaited_once()
    sent_embed = destination.send.call_args.kwargs["embed"]
    assert sent_embed.title == "Security Incident Recorded"
    assert "KROVEX" in sent_embed.footer.text
