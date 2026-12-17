"""Tests for KROVEX Advanced Security Operations & Threat Intelligence V2."""

from __future__ import annotations

from pathlib import Path

import pytest

from bot.services.security_ops import SecurityOperationsService, SecurityOpsError


def test_soc_event_incident_lifecycle_and_dry_run(tmp_path: Path) -> None:
    svc = SecurityOperationsService(tmp_path / "soc.sqlite")

    evt = svc.record_event("anti_raid", "high", "security_service", "Join burst", guild_id="g1", evidence_refs=["ev:1"])
    assert evt["risk_score"] == 65

    inc = svc.create_incident("high", "Coordinated raid", guild_id="g1", actor_id=100)
    assert inc["status"] == "detected"

    upd = svc.update_incident_status(inc["incident_id"], "contained", actor_id=100, assigned_to="100", notes="Locked channels")
    assert upd["status"] == "contained"

    with pytest.raises(SecurityOpsError):
        svc.update_incident_status(inc["incident_id"], "invalid_status", actor_id=100)

    assert len(svc.list_incidents(guild_id="g1")) == 1
    assert svc.list_incidents(guild_id="g2") == []

    dry = svc.evaluate_protection("mass_role_guard", dry_run=True, actor_id=100)
    assert dry["outcome"] == "dry_run_simulated"
