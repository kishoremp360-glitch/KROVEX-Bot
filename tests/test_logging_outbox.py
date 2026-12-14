"""Persistence tests for the restart-safe Discord audit delivery outbox."""

import pytest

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
