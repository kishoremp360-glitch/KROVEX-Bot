"""Tests for KROVEX ECHO Server Memory Engine."""

from __future__ import annotations

from pathlib import Path

import pytest

from bot.services.echo_memory import EchoMemoryError, EchoMemoryService


def test_echo_remember_recall_isolation_and_forget(tmp_path: Path) -> None:
    svc = EchoMemoryService(tmp_path / "echo.sqlite")

    m1 = svc.remember("g1", "Raid Mitigated", "Locked general channel", category="security", actor_id=100)
    m2 = svc.remember("g1", "Audit Record", "Immutable log", category="audit", actor_id=100, audit_protected=True)
    svc.remember("g2", "Other Guild", "Secret", category="security", actor_id=200)

    # Guild isolation & keyword recall
    hits = svc.recall("g1", keyword="Raid")
    assert len(hits) == 1
    assert hits[0]["event_id"] == m1["event_id"]
    assert svc.recall("g2", keyword="Raid") == []

    # Audit-protected record cannot be forgotten
    with pytest.raises(EchoMemoryError):
        svc.forget("g1", m2["event_id"])
    assert svc.forget("g1", m1["event_id"]) is True


def test_echo_snapshots_and_patterns(tmp_path: Path) -> None:
    svc = EchoMemoryService(tmp_path / "echo.sqlite")
    sa = svc.save_snapshot("g1", {"automod": True, "spam_limit": 5})
    sb = svc.save_snapshot("g1", {"automod": True, "spam_limit": 3, "anti_raid": True})
    diff = svc.compare_snapshots("g1", sa, sb)
    assert diff["added"] == {"anti_raid": True}
    assert diff["modified"] == {"spam_limit": {"old": 5, "new": 3}}

    for i in range(3):
        svc.remember("g1", f"Mod {i}", "Warned user", category="moderation")
    patterns = svc.detect_patterns("g1")
    assert len(patterns) == 1
    assert patterns[0]["category"] == "moderation"
