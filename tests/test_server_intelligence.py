"""Tests for Phase 2 Server Intelligence service and /server cog."""
from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from bot.cogs.admin.server_intel import ServerIntelligenceCog
from bot.services.server_intelligence import (
    audit_guild_permissions,
    compute_server_health,
    validate_blueprint_payload,
)


def _make_guild(*, everyone_admin: bool = False, public_sensitive: bool = False) -> MagicMock:
    default_perms = discord.Permissions.none()
    if everyone_admin:
        default_perms.administrator = True
    everyone = MagicMock()
    everyone.id = 1
    everyone.name = "@everyone"
    everyone.managed = False
    everyone.permissions = default_perms
    everyone.position = 0

    mod_perms = discord.Permissions.none()
    mod_perms.kick_members = True
    mod_role = MagicMock()
    mod_role.id = 2
    mod_role.name = "Moderator"
    mod_role.managed = False
    mod_role.permissions = mod_perms
    mod_role.position = 1

    sensitive_ch = MagicMock(spec=discord.TextChannel)
    sensitive_ch.id = 100
    sensitive_ch.name = "anti-nuke-logs"
    sensitive_ch.position = 0
    sensitive_ch.category = None
    sensitive_ch.overwrites_for.return_value = discord.PermissionOverwrite(
        view_channel=True if public_sensitive else False
    )

    guild = MagicMock(spec=discord.Guild)
    guild.id = 999888777
    guild.name = "KROVEX Test Guild"
    guild.member_count = 42
    guild.default_role = everyone
    guild.roles = [everyone, mod_role]
    guild.text_channels = [sensitive_ch]
    guild.voice_channels = []
    guild.categories = []
    guild.channels = [sensitive_ch]
    return guild


def test_audit_guild_permissions_clean_vs_risky() -> None:
    clean = audit_guild_permissions(_make_guild())
    assert clean["score"] == 100
    assert clean["everyone_risks"] == []
    assert clean["public_sensitive_channels"] == []
    assert len(clean["risky_roles"]) == 1

    risky = audit_guild_permissions(_make_guild(everyone_admin=True, public_sensitive=True))
    assert "administrator" in risky["everyone_risks"]
    assert "anti-nuke-logs" in risky["public_sensitive_channels"]
    assert risky["score"] == 60


def test_validate_blueprint_payload() -> None:
    ok, msg, parsed = validate_blueprint_payload('{"roles": [], "channels": []}')
    assert ok is True
    assert "0 roles, 0 channels" in msg
    assert parsed == {"roles": [], "channels": []}

    ok_wrapped, _, parsed_wrapped = validate_blueprint_payload(
        json.dumps({"format": "krovex-server-template-v1", "structure": {"roles": [{"name": "A"}], "channels": []}})
    )
    assert ok_wrapped is True
    assert parsed_wrapped == {"roles": [{"name": "A"}], "channels": []}

    bad_json, _, _ = validate_blueprint_payload("{invalid")
    assert bad_json is False

    bad_shape, _, _ = validate_blueprint_payload('{"roles": []}')
    assert bad_shape is False


@pytest.mark.asyncio
async def test_compute_server_health() -> None:
    guild = _make_guild()
    bot = SimpleNamespace(
        logging_repo=SimpleNamespace(
            get_channel_destinations=AsyncMock(return_value={"bot_startup": 1, "ban": 2}),
            get_log_delivery_counts=AsyncMock(return_value={"pending": 1, "sent": 10, "dead": 0}),
        ),
        security_repo=SimpleNamespace(
            get_settings=AsyncMock(return_value={"anti_nuke": 1, "anti_raid": 0}),
        ),
    )
    health = await compute_server_health(bot, guild)
    assert health["logging_destinations"] == 2
    assert health["outbox_pending"] == 1
    assert health["outbox_dead"] == 0
    assert health["anti_nuke"] is True
    assert health["anti_raid"] is False
    assert health["permission_score"] == 100


@pytest.mark.asyncio
async def test_server_cog_blueprint_create_view_diff_export_and_audit() -> None:
    guild = _make_guild()
    stored_rows = []

    async def _execute(sql: str, params: tuple):
        stored_rows.append({
            "id": len(stored_rows) + 1,
            "guild_id": params[0],
            "created_by": params[1],
            "snapshot_json": params[2],
            "sha256": params[3],
            "created_at": "2026-12-14T00:00:00Z",
        })

    async def _fetchone(sql: str, params: tuple):
        return stored_rows[-1] if stored_rows else None

    bot = SimpleNamespace(
        db_manager=SimpleNamespace(execute=AsyncMock(side_effect=_execute), fetchone=AsyncMock(side_effect=_fetchone)),
        logging_repo=None,
        security_repo=None,
    )
    cog = ServerIntelligenceCog(bot)  # type: ignore[arg-type]

    def _make_interaction() -> MagicMock:
        inter = MagicMock(spec=discord.Interaction)
        inter.guild = guild
        inter.user = MagicMock(id=555)
        inter.channel = MagicMock()
        inter.response = MagicMock()
        inter.response.is_done.return_value = False
        inter.response.defer = AsyncMock()
        inter.followup = MagicMock()
        inter.followup.send = AsyncMock()
        return inter

    # Create
    i_create = _make_interaction()
    await cog.server_blueprint.callback(cog, i_create, action="create")
    assert len(stored_rows) == 1
    assert i_create.followup.send.await_count == 1

    # View
    i_view = _make_interaction()
    await cog.server_blueprint.callback(cog, i_view, action="view")
    assert i_view.followup.send.await_count == 1

    # Diff
    i_diff = _make_interaction()
    await cog.server_blueprint.callback(cog, i_diff, action="diff")
    assert i_diff.followup.send.await_count == 1

    # Export
    i_export = _make_interaction()
    await cog.server_blueprint.callback(cog, i_export, action="export")
    assert "file" in i_export.followup.send.call_args.kwargs

    # Validate
    i_val = _make_interaction()
    await cog.server_blueprint.callback(cog, i_val, action="validate", blueprint_json='{"roles": [], "channels": []}')
    assert i_val.followup.send.await_count == 1

    # Audit
    i_audit = _make_interaction()
    await cog.server_audit.callback(cog, i_audit)
    assert i_audit.followup.send.await_count == 1
