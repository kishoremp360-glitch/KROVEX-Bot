"""Tests for Phase 4 Workflow & Automation Engine."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from bot.cogs.automation.workflow import WorkflowCog
from bot.core.event_bus import EventBus, KrovexEvent
from bot.database.repositories.sqlite_repos import WorkflowRepository
from bot.database.sqlite_manager import SQLiteDatabaseManager
from bot.services.workflow_engine import (
    MAX_RECURSION_DEPTH,
    WorkflowEngine,
    evaluate_conditions,
    validate_workflow_spec,
)


def _make_interaction(guild: MagicMock, *, admin: bool = True) -> MagicMock:
    user = MagicMock(spec=discord.Member)
    user.id = 1001
    perms = discord.Permissions.none()
    if admin:
        perms.manage_guild = True
    user.guild_permissions = perms

    inter = MagicMock(spec=discord.Interaction)
    inter.guild = guild
    inter.user = user
    inter.channel = MagicMock()
    inter.response = MagicMock()
    inter.response.is_done.return_value = True
    inter.response.defer = AsyncMock()
    inter.followup = MagicMock()
    inter.followup.send = AsyncMock()
    return inter


def test_validate_workflow_spec_and_conditions() -> None:
    ok, _ = validate_workflow_spec(
        "member.join",
        [{"field": "username", "op": "contains", "value": "bot"}],
        [{"type": "log_audit", "params": {"message": "flagged"}}],
    )
    assert ok is True

    bad_trigger, _ = validate_workflow_spec("arbitrary.exec", [], [{"type": "log_audit"}])
    assert bad_trigger is False

    bad_action, _ = validate_workflow_spec("member.join", [], [{"type": "eval_python"}])
    assert bad_action is False

    assert evaluate_conditions([{"field": "level", "op": "gt", "value": 5}], {"level": 10}) is True
    assert evaluate_conditions([{"field": "level", "op": "gt", "value": 5}], {"level": 2}) is False
    assert evaluate_conditions([{"field": "role", "op": "in", "value": ["vip", "og"]}], {"role": "vip"}) is True


@pytest.mark.asyncio
async def test_workflow_engine_isolation_idempotency_and_loop_guard(tmp_path) -> None:
    db = SQLiteDatabaseManager(tmp_path / "phase4.db")
    await db.connect()
    try:
        repo = WorkflowRepository(db)
        bus = EventBus()
        bot = SimpleNamespace(event_bus=bus)
        engine = WorkflowEngine(bot, repo)
        engine.attach_to_event_bus(bus)

        wf_g1 = await repo.create_workflow(
            111,
            name="G1 Join Audit",
            trigger_event="member.join",
            conditions=[{"field": "kind", "op": "eq", "value": "new"}],
            actions=[{"type": "log_audit", "params": {"message": "Joined"}}],
            cooldown_seconds=0,
        )
        wf_g2 = await repo.create_workflow(
            222,
            name="G2 Join Audit",
            trigger_event="member.join",
            conditions=[],
            actions=[{"type": "log_audit", "params": {"message": "Joined G2"}}],
            cooldown_seconds=0,
        )

        # Emit for guild 111 only
        await bus.emit(KrovexEvent(event_type="member.join", guild_id=111, payload={"kind": "new"}, idempotency_key="k-1"))
        g1_execs = await repo.list_executions(111, workflow_id=wf_g1)
        g2_execs = await repo.list_executions(222, workflow_id=wf_g2)
        assert len(g1_execs) == 1
        assert g1_execs[0]["status"] == "success"
        assert len(g2_execs) == 0

        # Duplicate idempotency key does not re-execute
        await bus.emit(KrovexEvent(event_type="member.join", guild_id=111, payload={"kind": "new"}, idempotency_key="k-1"))
        assert len(await repo.list_executions(111, workflow_id=wf_g1)) == 1

        # Loop / depth guard
        wf_obj = await repo.get_workflow(111, wf_g1)
        assert wf_obj is not None
        res_depth = await engine.run_workflow(wf_obj, {}, depth=MAX_RECURSION_DEPTH)
        assert res_depth["status"] == "skipped"

        res_loop = await engine.run_workflow(wf_obj, {}, depth=0, visited={wf_g1})
        assert res_loop["status"] == "skipped"
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_workflow_cog_crud_templates_and_dry_run(tmp_path) -> None:
    db = SQLiteDatabaseManager(tmp_path / "phase4_cog.db")
    await db.connect()
    try:
        repo = WorkflowRepository(db)
        bus = EventBus()
        bot = SimpleNamespace(workflow_repo=repo, workflow_engine=None, event_bus=bus)
        bot.workflow_engine = WorkflowEngine(bot, repo)

        guild = MagicMock(spec=discord.Guild)
        guild.id = 777
        guild.name = "KROVEX Flow Guild"
        cog = WorkflowCog(bot)  # type: ignore[arg-type]

        # Permission denied for non-manager
        i_denied = _make_interaction(guild, admin=False)
        await cog.workflow_list.callback(cog, i_denied)
        assert "Permission Denied" in str(i_denied.followup.send.call_args.kwargs["embeds"][0].title)

        # Create, test (dry-run), disable, enable, templates, history, delete
        await cog.workflow_create.callback(
            cog, _make_interaction(guild), "WelcomeFlow", "member.join", "log_audit", "hi", "tier", "vip"
        )
        wfs = await repo.list_workflows(guild.id)
        assert len(wfs) == 1
        wf_id = wfs[0]["id"]

        i_test = _make_interaction(guild)
        await cog.workflow_test.callback(cog, i_test, wf_id, '{"tier": "vip"}')
        assert "Dry-Run" in str(i_test.followup.send.call_args.kwargs["embeds"][0].title)

        await cog.workflow_disable.callback(cog, _make_interaction(guild), wf_id)
        assert (await repo.get_workflow(guild.id, wf_id))["enabled"] is False
        await cog.workflow_enable.callback(cog, _make_interaction(guild), wf_id)
        assert (await repo.get_workflow(guild.id, wf_id))["enabled"] is True

        await cog.workflow_templates.callback(cog, _make_interaction(guild), "welcome_audit")
        assert len(await repo.list_workflows(guild.id)) == 2

        await cog.workflow_history.callback(cog, _make_interaction(guild), wf_id)
        await cog.workflow_delete.callback(cog, _make_interaction(guild), wf_id)
        assert await repo.get_workflow(guild.id, wf_id) is None
    finally:
        await db.close()
