"""Persistence tests for the restart-safe Discord audit delivery outbox."""

import discord
import pytest
from unittest.mock import AsyncMock, MagicMock

from bot.services.logging_service import LoggingService

from bot.database.repositories.sqlite_repos import LoggingRepository
from bot.database.sqlite_manager import SQLiteDatabaseManager


@pytest.mark.asyncio
async def test_outbox_persists_pending_delivery_and_marks_success(tmp_path):
    database = SQLiteDatabaseManager(db_path=tmp_path / "krovex-test.sqlite")
    await database.connect()
    try:
        repository = LoggingRepository(database)
        delivery_id = await repository.enqueue_log_delivery(
            1234,
            "msg_delete",
            5678,
            '{"title":"Deleted message"}',
        )

        due = await repository.get_due_log_deliveries()
        assert len(due) == 1
        assert due[0]["id"] == delivery_id
        assert due[0]["guild_id"] == 1234
        assert due[0]["channel_id"] == 5678
        assert due[0]["embed_json"] == '{"title":"Deleted message"}'

        await repository.mark_log_delivery_sent(delivery_id)
        assert await repository.get_due_log_deliveries() == []
        assert await repository.get_log_delivery_counts(1234) == {"sent": 1}
    finally:
        await database.close()


@pytest.mark.asyncio
async def test_outbox_retry_backoff_and_dead_letter_budget(tmp_path):
    database = SQLiteDatabaseManager(db_path=tmp_path / "krovex-retry-test.sqlite")
    await database.connect()
    try:
        repository = LoggingRepository(database)
        delivery_id = await repository.enqueue_log_delivery(
            1234,
            "backup",
            None,
            '{"title":"Backup completed"}',
        )

        await repository.retry_log_delivery(
            delivery_id,
            attempts=0,
            error="Discord temporarily unavailable",
            delay_seconds=3600,
            max_attempts=3,
        )
        assert await repository.get_due_log_deliveries() == []

        row = await database.fetchone(
            "SELECT attempts, status, last_error FROM logging_delivery_outbox WHERE id = ?",
            (delivery_id,),
        )
        assert row["attempts"] == 1
        assert row["status"] == "pending"
        assert row["last_error"] == "Discord temporarily unavailable"

        await repository.retry_log_delivery(
            delivery_id,
            attempts=2,
            error="Still unavailable",
            delay_seconds=3600,
            max_attempts=3,
        )
        counts = await repository.get_log_delivery_counts(1234)
        assert counts == {"dead": 1}
    finally:
        await database.close()


@pytest.mark.asyncio
async def test_outbox_worker_sends_persisted_embed_and_marks_it_delivered():
    bot = MagicMock()
    bot.logging_repo = MagicMock()
    bot.logging_repo.get_due_log_deliveries = AsyncMock(return_value=[{
        "id": 41,
        "guild_id": 1234,
        "event_name": "msg_delete",
        "channel_id": 5678,
        "embed_json": '{"title":"Recovered audit card","description":"queued before restart"}',
        "attempts": 0,
    }])
    bot.logging_repo.mark_log_delivery_sent = AsyncMock()
    guild = MagicMock(spec=discord.Guild)
    channel = MagicMock(spec=discord.TextChannel)
    channel.send = AsyncMock()
    guild.get_channel.return_value = channel
    bot.get_guild.return_value = guild

    service = LoggingService(bot)
    await service._drain_log_outbox()

    channel.send.assert_awaited_once()
    assert channel.send.call_args.kwargs["embed"].title == "Recovered audit card"
    bot.logging_repo.mark_log_delivery_sent.assert_awaited_once_with(41)


@pytest.mark.asyncio
async def test_outbox_worker_schedules_retry_when_discord_rejects_delivery():
    bot = MagicMock()
    bot.logging_repo = MagicMock()
    bot.logging_repo.get_due_log_deliveries = AsyncMock(return_value=[{
        "id": 42,
        "guild_id": 1234,
        "event_name": "msg_delete",
        "channel_id": 5678,
        "embed_json": '{"title":"Retry this audit card"}',
        "attempts": 2,
    }])
    bot.logging_repo.retry_log_delivery = AsyncMock()
    guild = MagicMock(spec=discord.Guild)
    channel = MagicMock(spec=discord.TextChannel)
    channel.send = AsyncMock(side_effect=discord.Forbidden(MagicMock(), "missing permissions"))
    guild.get_channel.return_value = channel
    bot.get_guild.return_value = guild

    service = LoggingService(bot)
    await service._drain_log_outbox()

    bot.logging_repo.retry_log_delivery.assert_awaited_once()
    args = bot.logging_repo.retry_log_delivery.call_args.args
    assert args[0] == 42
    assert args[1] == 2
    assert "Forbidden" in args[2]
    assert args[3] >= 5
