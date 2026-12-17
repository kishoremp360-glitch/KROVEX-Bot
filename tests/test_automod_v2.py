"""Tests for KROVEX AutoMod V2."""

from __future__ import annotations

from pathlib import Path

from bot.services.automod_v2 import AutoModV2Service


def test_automod_v2_toggle_config_whitelist_and_dry_run(tmp_path: Path) -> None:
    svc = AutoModV2Service(tmp_path / "automod_v2.sqlite")

    cfg = svc.get_config("g1")
    assert cfg["rules"]["anti_invites"]["enabled"] is True

    svc.toggle_rule("g1", "anti_links", True)
    svc.configure_rule("g1", "anti_links", threshold=2, action="timeout")
    assert svc.get_config("g1")["rules"]["anti_links"]["action"] == "timeout"

    wl = svc.update_whitelist("g1", "role", "r123", add=True)
    assert "r123" in wl

    hits = svc.dry_run_test("g1", "Join https://discord.gg/abc")
    assert any(h["rule"] == "anti_invites" for h in hits)
    assert any(h["rule"] == "anti_links" for h in hits)
