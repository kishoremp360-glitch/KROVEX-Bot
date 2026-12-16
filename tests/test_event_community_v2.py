"""Tests for KROVEX Advanced Event & Community Experience V2."""

from __future__ import annotations

from pathlib import Path

import pytest

from bot.services.event_community import EventCommunityService, EventError


def test_event_capacity_waitlist_promotion_and_checkin(tmp_path: Path) -> None:
    svc = EventCommunityService(tmp_path / "events.sqlite")
    evt = svc.create_event("g1", "Game Night", "gaming_session", "2026-12-20T20:00:00Z", organizer_id=100, capacity=1)
    eid = evt["event_id"]

    assert svc.register_user("g1", eid, 201)["status"] == "going"
    assert svc.register_user("g1", eid, 202)["status"] == "waitlist"

    # Duplicate registration prevented
    with pytest.raises(EventError):
        svc.register_user("g1", eid, 201)

    # Cross-server isolation
    with pytest.raises(EventError):
        svc.register_user("g2", eid, 203)

    # Leave promotes waitlisted user
    leave_res = svc.leave_event("g1", eid, 201)
    assert leave_res["promoted_user"] == "202"

    # Verified check-in
    assert svc.check_in("g1", eid, 202, checked_in_by=100)["checked_in"] is True


def test_tournament_bracket_generation(tmp_path: Path) -> None:
    svc = EventCommunityService(tmp_path / "events.sqlite")
    res = svc.create_tournament_bracket("g1", "Winter Cup", organizer_id=100, participants=["u1", "u2", "u3", "u4"])
    assert len(res["matches"]) == 2
