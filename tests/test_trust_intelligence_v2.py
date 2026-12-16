"""Tests for KROVEX Advanced Reputation, Trust & Anti-Abuse Intelligence V2."""

from __future__ import annotations

from pathlib import Path

import pytest

from bot.services.trust_intelligence import TrustError, TrustIntelligenceService


def test_explainable_assessment_isolation_and_benign_user(tmp_path: Path) -> None:
    svc = TrustIntelligenceService(tmp_path / "trust.sqlite")

    # Benign user -> normal, auto_cleared
    benign = svc.assess_member("g1", 200, indicators=[], evidence_refs=[], explanation="Normal activity")
    assert benign["risk_level"] == "normal"
    assert svc.list_review_queue("g1") == []

    # Suspicious user -> elevated, queued in g1 only
    flagged = svc.assess_member("g1", 201, indicators=["spam_burst", "mention_flood"], evidence_refs=["msg:123"], explanation="2 indicators")
    assert flagged["risk_level"] == "elevated"
    assert len(svc.list_review_queue("g1")) == 1
    assert svc.list_review_queue("g2") == []


def test_reputation_protection_and_independent_appeal(tmp_path: Path) -> None:
    svc = TrustIntelligenceService(tmp_path / "trust.sqlite")

    # Self-reputation blocked
    assert svc.check_reputation_transfer("g1", 100, 100)["allowed"] is False

    # Reciprocal reputation detected
    assert svc.check_reputation_transfer("g1", 100, 200)["reciprocal_warning"] is False
    assert svc.check_reputation_transfer("g1", 200, 100)["reciprocal_warning"] is True

    # Independent appeal reviewer required
    ass = svc.assess_member("g1", 300, indicators=["xp_farm"], evidence_refs=["ev:1"], explanation="XP farm")
    svc.review_assessment("g1", ass["assessment_id"], reviewer_id=900, outcome="confirmed")
    apl_id = svc.submit_appeal("g1", ass["assessment_id"], user_id=300, reason="False positive")

    with pytest.raises(TrustError):
        svc.decide_appeal("g1", apl_id, decider_id=900, approve=True)

    res = svc.decide_appeal("g1", apl_id, decider_id=901, approve=True)
    assert res["status"] == "approved"
