"""Preservation and recovery regressions for KROVEX logging setup/delivery."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import discord
import pytest

from bot.cogs.logging.cog import LEGACY_DESTINATION_MAP, Logging


def _mock_bot() -> MagicMock:
    bot = MagicMock()
    bot.user = MagicMock()
    bot.user.id = 1570428426974662718
    bot.logging_repo = MagicMock()
    bot.logging_repo.update_settings = AsyncMock()
    bot.logging_repo.get_channel_destinations = AsyncMock(return_value={})
    bot.logging_repo.get_settings = AsyncMock(return_value={"logging_enabled": 1})
    bot.logging_repo.is_logging_enabled = AsyncMock(return_value=True)
    bot.logging_repo.is_event_enabled = AsyncMock(return_value=True)
    bot.logging_repo.log_event = AsyncMock()
    return bot


def _mock_channel(channel_id: int, name: str) -> MagicMock:
    channel = MagicMock(spec=discord.TextChannel)
    channel.id = channel_id
    channel.name = name
    channel.send = AsyncMock()
    channel.delete = AsyncMock()
    return channel


def _summary() -> dict:
    return {
        "categories_found": 12,
        "categories_created": 0,
        "channels_found": 1,
        "channels_created": 0,
        "channels_repaired": 0,
        "permission_issues": [],
        "failed_operations": [],
    }


@pytest.mark.asyncio
async def test_autolog_partial_provisioning_preserves_existing_legacy_destinations():
    """A failed channel must not clear a previously configured legacy log channel."""
    bot = _mock_bot()
    cog = Logging(bot)
    guild = MagicMock(spec=discord.Guild)
    guild.id = 111222

    available = _mock_channel(7001, "bot-status-logs")
    # Only one of the seven legacy destinations was provisioned; the rest failed.
    channels = {"bot-status-logs": available}

    with patch(
        "bot.services.logging_setup.provision_logging_channels_with_summary",
        new=AsyncMock(return_value=(channels, _summary())),
    ):
        ok, _title, _summary_text = await cog._run_autolog_setup(guild)

    assert ok is True
    updates = bot.logging_repo.update_settings.call_args.kwargs
    assert updates["status_log_channel"] == 7001
    assert updates["logging_enabled"] == 1
    for column in LEGACY_DESTINATION_MAP:
        if column != "status_log_channel":
            assert column not in updates, f"{column} must not be cleared by partial setup"


@pytest.mark.asyncio
async def test_on_guild_join_partial_provisioning_preserves_existing_legacy_destinations():
    """Join-time auto setup must behave like manual setup on partial failure."""
    bot = _mock_bot()
    cog = Logging(bot)
    guild = MagicMock(spec=discord.Guild)
    guild.id = 111222
    guild.name = "Test Guild"

    channels = {"member-join-logs": _mock_channel(7101, "member-join-logs")}

    with patch(
        "bot.services.logging_setup.provision_logging_channels_with_summary",
        new=AsyncMock(return_value=(channels, _summary())),
    ):
        await cog.on_guild_join(guild)

    updates = bot.logging_repo.update_settings.call_args.kwargs
    assert updates["member_log_channel"] == 7101
    assert updates["logging_enabled"] == 1
    for column in LEGACY_DESTINATION_MAP:
        if column != "member_log_channel":
            assert column not in updates, f"{column} must not be cleared by join-time setup"


@pytest.mark.asyncio
async def test_autolog_category_subset_only_updates_selected_legacy_destination():
    """Selecting one category must not rewrite unrelated legacy destinations."""
    bot = _mock_bot()
    cog = Logging(bot)
    guild = MagicMock(spec=discord.Guild)
    guild.id = 111222

    channels = {"mod-action-logs": _mock_channel(7201, "mod-action-logs")}

    with patch(
        "bot.services.logging_setup.provision_logging_channels_with_summary",
        new=AsyncMock(return_value=(channels, _summary())),
    ):
        ok, _title, _summary_text = await cog._run_autolog_setup(
            guild, categories=["moderation"]
        )

    assert ok is True
    updates = bot.logging_repo.update_settings.call_args.kwargs
    assert updates["mod_log_channel"] == 7201
    assert set(updates) == {"mod_log_channel", "logging_enabled"}


@pytest.mark.asyncio
async def test_dead_letter_requeue_restores_delivery(tmp_path):
    """Dead-lettered audit cards can be requeued for another delivery attempt."""
    from bot.database.repositories.sqlite_repos import LoggingRepository
    from bot.database.sqlite_manager import SQLiteDatabaseManager

    database = SQLiteDatabaseManager(db_path=tmp_path / "krovex-requeue.sqlite")
    await database.connect()
    try:
        repo = LoggingRepository(database)
        delivery_id = await repo.enqueue_log_delivery(
            1234, "backup", 5678, '{"title":"Backup"}'
        )
        for attempts in range(3):
            await repo.retry_log_delivery(
                delivery_id, attempts, "Discord unavailable", 1, max_attempts=3
            )
        assert await repo.get_log_delivery_counts(1234) == {"dead": 1}

        requeued = await repo.requeue_dead_letter_deliveries(1234, delivery_id)
        assert requeued == 1
        due = await repo.get_due_log_deliveries()
        assert [row["id"] for row in due] == [delivery_id]

        await repo.mark_log_delivery_sent(delivery_id)
        assert await repo.get_log_delivery_counts(1234) == {"sent": 1}
    finally:
        await database.close()


@pytest.mark.asyncio
async def test_pending_delivery_survives_service_restart():
    """A fresh service instance drains a card persisted before the restart."""
    from bot.services.logging_service import LoggingService

    bot = MagicMock()
    bot.logging_repo = MagicMock()
    bot.logging_repo.get_due_log_deliveries = AsyncMock(return_value=[{
        "id": 91,
        "guild_id": 1234,
        "event_name": "msg_delete",
        "channel_id": 5678,
        "embed_json": '{"title":"Queued before restart"}',
        "attempts": 0,
    }])
    bot.logging_repo.mark_log_delivery_sent = AsyncMock()
    bot.logging_repo.retry_log_delivery = AsyncMock()

    guild = MagicMock(spec=discord.Guild)
    channel = MagicMock(spec=discord.TextChannel)
    channel.send = AsyncMock()
    guild.get_channel.return_value = channel
    bot.get_guild.return_value = guild

    restarted_service = LoggingService(bot)
    await restarted_service._drain_log_outbox()

    channel.send.assert_awaited_once()
    assert channel.send.call_args.kwargs["embed"].title == "Queued before restart"
    bot.logging_repo.mark_log_delivery_sent.assert_awaited_once_with(91)
