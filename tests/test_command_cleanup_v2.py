"""Tests for KROVEX Complete Command Naming Cleanup & Missing Command Registry V2."""

from __future__ import annotations

from pathlib import Path

import pytest

from bot.services.command_cleanup import CommandCleanupService, CommandCollisionError


def test_canonical_mapping_collision_and_help_visibility(tmp_path: Path) -> None:
    svc = CommandCleanupService(tmp_path / "cmd_cleanup.sqlite")

    public_help = svc.get_help_entries(is_bot_owner=False)
    owner_help = svc.get_help_entries(is_bot_owner=True)
    assert len(owner_help) == len(public_help) + 1
    assert any(e["new_name"] == "automod" and "adminautomod" in e["aliases"] for e in public_help)
    assert not any(e["new_name"] == "commands" for e in public_help)

    # Alias collision rejected
    with pytest.raises(CommandCollisionError):
        svc.register_or_rename("old", "newcmd", "Utility", aliases=["am"])
