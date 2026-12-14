"""Tests for KROVEX Automatic Server Role Setup System."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from bot.cogs.admin.setup_wizard import SetupWizard
from bot.core.context import UnifiedContext
from bot.database.repositories.sqlite_repos import RoleSetupRepository
from bot.database.sqlite_manager import SQLiteDatabaseManager
from bot.services.role_setup_service import (
    SERVER_ROLE_HIERARCHY,
    is_auto_role_setup_enabled,
    permissions_for_profile,
    preview_role_setup,
    run_role_setup,
)


def _make_guild(guild_id: int = 1001, manage_roles: bool = True, bot_pos: int = 30, existing_roles=None):
    guild = MagicMock(spec=discord.Guild)
    guild.id = guild_id
    guild.name = "Role Test Guild"
    guild.owner_id = 999
    me = MagicMock(spec=discord.Member)
    me.guild_permissions = discord.Permissions(manage_roles=manage_roles)
    me.top_role = MagicMock(spec=discord.Role)
    me.top_role.position = bot_pos
    guild.me = me
    guild.roles = list(existing_roles or [])
    created_counter = {"n": 1}

    async def fake_create_role(**kwargs):
        r = MagicMock(spec=discord.Role)
        r.id = 5000 + created_counter["n"]
        created_counter["n"] += 1
        r.name = kwargs["name"]
        r.position = created_counter["n"]
        r.delete = AsyncMock()
        guild.roles.append(r)
        return r

    guild.create_role = AsyncMock(side_effect=fake_create_role)
    guild.edit_role_positions = AsyncMock()
    return guild


def test_role_hierarchy_has_twenty_unique_roles_and_no_admin():
    assert len(SERVER_ROLE_HIERARCHY) == 20
    names = [s.name for s in SERVER_ROLE_HIERARCHY]
    assert len(names) == len(set(names))
    for spec in SERVER_ROLE_HIERARCHY:
        perms = permissions_for_profile(spec.profile)
        assert perms.administrator is False


@pytest.mark.asyncio
async def test_new_guild_setup_creates_lowest_to_highest_and_persists(tmp_path):
    db = SQLiteDatabaseManager(db_path=tmp_path / "roles.sqlite")
    await db.connect()
    try:
        repo = RoleSetupRepository(db)
        guild = _make_guild(guild_id=1001)

        res = await run_role_setup(guild, role_repo=repo)
        assert res["ok"] is True
        assert len(res["created"]) == 20
        # Created lowest -> highest
        assert res["created"][0].name == "🎉 Event Ping"
        assert res["created"][-1].name == "👑 Owner"

        # Repeated run is idempotent and creates 0 duplicates
        res2 = await run_role_setup(guild, role_repo=repo)
        assert res2["ok"] is True
        assert len(res2["created"]) == 0
        assert len(res2["existing"]) == 20

        # Guild isolation
        other_records = await repo.get_guild_role_records(2002)
        assert other_records == []
        guild_records = await repo.get_guild_role_records(1001)
        assert len(guild_records) == 20
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_missing_manage_roles_fails_closed():
    guild = _make_guild(manage_roles=False)
    res = await run_role_setup(guild)
    assert res["ok"] is False
    assert res["permission_issues"]
    guild.create_role.assert_not_awaited()


@pytest.mark.asyncio
async def test_hierarchy_restriction_skips_roles_above_bot():
    high_role = MagicMock(spec=discord.Role)
    high_role.id = 1
    high_role.name = "👑 Owner"
    high_role.position = 50
    guild = _make_guild(bot_pos=25, existing_roles=[high_role])

    res = await run_role_setup(guild, sync_hierarchy=True)
    assert res["ok"] is True
    assert any("👑 Owner" in msg for msg in res["hierarchy_issues"])


@pytest.mark.asyncio
async def test_partial_failure_rolls_back_newly_created_roles(tmp_path):
    db = SQLiteDatabaseManager(db_path=tmp_path / "roles_rollback.sqlite")
    await db.connect()
    try:
        repo = RoleSetupRepository(db)
        guild = _make_guild()
        created_objs = []
        calls = {"n": 0}

        async def flaky_create(**kwargs):
            calls["n"] += 1
            if calls["n"] == 3:
                raise discord.Forbidden(MagicMock(), "Missing access")
            r = MagicMock(spec=discord.Role)
            r.id = 7000 + calls["n"]
            r.name = kwargs["name"]
            r.delete = AsyncMock()
            created_objs.append(r)
            return r

        guild.create_role = AsyncMock(side_effect=flaky_create)
        res = await run_role_setup(guild, role_repo=repo, rollback_on_failure=True)

        assert res["ok"] is False
        assert len(res["rolled_back"]) == 2
        for r in created_objs:
            r.delete.assert_awaited_once()
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_setup_roles_command_rejects_unauthorized_and_auto_join_default(monkeypatch):
    monkeypatch.delenv("AUTO_ROLE_SETUP", raising=False)
    assert is_auto_role_setup_enabled() is False

    bot = MagicMock()
    bot.role_setup_repo = None
    cog = SetupWizard(bot)

    ctx = MagicMock(spec=UnifiedContext)
    ctx.defer = AsyncMock()
    ctx.send_error = AsyncMock()
    ctx.guild = _make_guild()
    ctx.author = MagicMock(spec=discord.Member)
    ctx.author.id = 123
    ctx.author.guild_permissions = discord.Permissions(send_messages=True)

    await cog._execute_setuproles(ctx, action="setup")
    ctx.send_error.assert_awaited_once()
    assert "Permission Denied" in ctx.send_error.call_args.args[0]

    # Auto-join must do nothing when AUTO_ROLE_SETUP is false
    await cog.on_guild_join(ctx.guild)
    ctx.guild.create_role.assert_not_awaited()
