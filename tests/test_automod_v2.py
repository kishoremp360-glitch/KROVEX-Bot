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


def test_automod_v2_dry_run_counts_user_role_and_mass_mentions(tmp_path: Path) -> None:
    svc = AutoModV2Service(tmp_path / "automod_v2_mentions.sqlite")
    svc.configure_rule("g1", "anti_mentions", threshold=2, action="timeout")

    exactly_at_limit = svc.dry_run_test(
        "g1",
        "<@123456789012345678> <@!223456789012345678>",
    )
    assert not any(hit["rule"] == "anti_mentions" for hit in exactly_at_limit)
    hits = svc.dry_run_test(
        "g1",
        "<@123456789012345678> <@!123456789012345678> <@&323456789012345678>",
    )

    assert hits == [{"rule": "anti_mentions", "action": "timeout"}]
    assert svc.count_mentions("@everyone @here") == 2


def test_automod_v2_kick_ban_incidents_and_reset(tmp_path: Path) -> None:
    svc = AutoModV2Service(tmp_path / "automod_v2.sqlite")
    svc.configure_rule("g1", "anti_spam", threshold=3, action="kick")
    assert svc.get_config("g1")["rules"]["anti_spam"]["action"] == "kick"
    svc.configure_rule("g1", "bad_words", threshold=1, action="ban")
    assert svc.get_config("g1")["rules"]["bad_words"]["action"] == "ban"

    svc.set_guild_enabled("g1", False)
    assert svc.get_config("g1")["enabled"] is False

    svc.record_incident("g1", 200, "anti_spam", "kick", "executed")
    incs = svc.list_incidents("g1")
    assert len(incs) == 1
    assert incs[0]["action"] == "kick"

    svc.reset_config("g1")
    assert svc.get_config("g1")["enabled"] is True
