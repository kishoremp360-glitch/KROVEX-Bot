"""Unit and persistence tests for KROVEX Phase 1 Core Platform."""
from __future__ import annotations

import asyncio
import pytest

from bot.core.event_bus import EventBus, KrovexEvent
from bot.core.module_registry import FeatureFlagService, ModuleDefinition, ModuleRegistry
from bot.core.task_registry import TaskRegistry
from bot.database.repositories.sqlite_repos import CorePlatformRepository
from bot.database.sqlite_manager import SQLiteDatabaseManager


@pytest.mark.asyncio
async def test_event_bus_dispatch_error_isolation_and_idempotency():
    bus = EventBus()
    received = []

    async def failing_listener(event: KrovexEvent):
        raise RuntimeError("boom")

    async def healthy_listener(event: KrovexEvent):
        received.append((event.event_type, event.guild_id, event.correlation_id))

    bus.subscribe("member.join", failing_listener)
    bus.subscribe("member.join", healthy_listener)

    ev = KrovexEvent(event_type="member.join", guild_id=101, idempotency_key="join:101:55")
    delivered = await bus.emit(ev)
    assert delivered == 1
    assert len(received) == 1
    assert bus.get_metrics()["errors"] == 1

    # Duplicate idempotency key is dropped cleanly
    dup_delivered = await bus.emit(ev)
    assert dup_delivered == 0
    assert len(received) == 1


@pytest.mark.asyncio
async def test_module_registry_dependencies_and_feature_flags_isolation(tmp_path):
    db = SQLiteDatabaseManager(db_path=tmp_path / "core_platform.sqlite")
    await db.connect()
    try:
        repo = CorePlatformRepository(db)
        registry = ModuleRegistry(repo)
        await registry.sync_to_db()

        modules = await repo.get_modules()
        assert any(m["name"] == "logging" for m in modules)

        # Disabling core prevents enabling a module that depends on core
        ok, _ = await registry.set_enabled("core", False)
        assert ok is True
        ok_dep, msg = await registry.set_enabled("logging", True)
        assert ok_dep is False
        assert "core" in msg

        # Re-enabling core allows enabling logging
        await registry.set_enabled("core", True)
        ok_log, _ = await registry.set_enabled("logging", True)
        assert ok_log is True

        # Per-guild feature flag isolation
        flags = FeatureFlagService(repo)
        await flags.set_flag(1001, "workflows_v1", True)
        assert await flags.is_enabled(1001, "workflows_v1") is True
        assert await flags.is_enabled(2002, "workflows_v1") is False
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_task_registry_prevents_duplicates_and_cancels_cleanly():
    registry = TaskRegistry()
    started = 0

    async def worker():
        nonlocal started
        started += 1
        await asyncio.sleep(10)

    t1 = registry.start_task("heartbeat", worker)
    t2 = registry.start_task("heartbeat", worker)
    assert t1 is not None
    assert t2 is None
    assert registry.is_running("heartbeat") is True

    await asyncio.sleep(0.01)
    assert started == 1

    await registry.cancel_all(timeout=1.0)
    assert registry.is_running("heartbeat") is False
