"""Tests for KROVEX Advanced Identity, Permissions & Access Governance V2."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from bot.services.access_governance import (
    AccessGovernanceService,
    ApprovalError,
    EscalationDeniedError,
)


def test_rbac_explicit_deny_and_cross_server_isolation(tmp_path: Path) -> None:
    svc = AccessGovernanceService(tmp_path / "gov.sqlite", bot_owner_ids={100})
    svc.assign_staff(
        actor_id=100,
        guild_id="g1",
        user_id=200,
        role_name="Moderator",
        deny=["moderation.members.timeout"],
    )

    assert svc.check_permission(200, "g1", "moderation.cases.view") is True
    assert svc.check_permission(200, "g1", "moderation.members.timeout") is False
    # Cross-server isolation: g1 staff has no access in g2
    assert svc.check_permission(200, "g2", "moderation.cases.view") is False
    # Bot owner always has access
    assert svc.check_permission(100, "g2", "vault.restore.execute") is True


def test_suspension_and_temporary_access_expiration(tmp_path: Path) -> None:
    svc = AccessGovernanceService(tmp_path / "gov.sqlite", bot_owner_ids={100})
    svc.assign_staff(actor_id=100, guild_id="g1", user_id=201, role_name="Support Staff")

    assert svc.check_permission(201, "g1", "tickets.view") is True
    assert svc.check_permission(201, "g1", "security.incidents.view") is False

    svc.grant_temporary_permission(actor_id=100, guild_id="g1", user_id=201, permission="security.incidents.view", ttl_seconds=60)
    assert svc.check_permission(201, "g1", "security.incidents.view") is True

    # Suspend staff -> all permissions denied
    svc.suspend_staff(actor_id=100, guild_id="g1", user_id=201, reason="audit")
    assert svc.check_permission(201, "g1", "tickets.view") is False
    assert svc.check_permission(201, "g1", "security.incidents.view") is False


def test_escalation_protection_and_approval_workflow(tmp_path: Path) -> None:
    svc = AccessGovernanceService(tmp_path / "gov.sqlite", bot_owner_ids={100})

    with pytest.raises(EscalationDeniedError):
        svc.assign_staff(actor_id=200, guild_id="g1", user_id=200, role_name="Bot Owner")

    req_id = svc.create_approval_request(requester_id=200, guild_id="g1", action="vault.restore", reason="recovery")
    with pytest.raises(ApprovalError):
        svc.decide_approval(approver_id=200, request_id=req_id, approve=True)

    res = svc.decide_approval(approver_id=100, request_id=req_id, approve=True)
    assert res["status"] == "approved"


def test_session_revocation_and_audit_log(tmp_path: Path) -> None:
    svc = AccessGovernanceService(tmp_path / "gov.sqlite", bot_owner_ids={100})
    assert svc.is_session_revoked("sess_1") is False
    svc.revoke_session(actor_id=100, session_id="sess_1", reason="suspicious_ip")
    assert svc.is_session_revoked("sess_1") is True
    events = svc.get_audit_log(limit=10)
    assert any(e["action"] == "SESSION_REVOKE" and e["target_id"] == "sess_1" for e in events)
