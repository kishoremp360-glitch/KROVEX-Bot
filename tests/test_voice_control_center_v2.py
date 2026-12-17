"""Tests for KROVEX Premium Voice & Channel Control Center V2."""

from __future__ import annotations

from pathlib import Path

import pytest

from bot.services.voice_control_center import (
    VoiceAuthorizationError,
    VoiceControlCenterService,
    VoiceControlError,
)


def test_voice_staff_access_escalation_and_channel_controls(tmp_path: Path) -> None:
    svc = VoiceControlCenterService(tmp_path / "vc.sqlite")

    # Non-owner cannot assign staff groups
    with pytest.raises(VoiceAuthorizationError):
        svc.assign_staff_groups("g1", 200, ["voice_manager"], actor_id=200, is_owner=False)

    # Owner assigns voice_manager to 200
    svc.assign_staff_groups("g1", 200, ["voice_manager"], actor_id=100, is_owner=True)
    assert svc.has_permission("g1", 200, "channel.lock") is True
    assert svc.has_permission("g1", 200, "owner.24_7") is False
    # Cross-server isolation
    assert svc.has_permission("g2", 200, "channel.lock") is False

    # Authorized staff updates channel control
    res = svc.update_channel_control("g1", "vc1", actor_id=200, locked=True, ghost=True, user_limit=10, bitrate=96000)
    assert res["locked"] == 1
    assert res["user_limit"] == 10

    # Invalid bitrate rejected
    with pytest.raises(VoiceControlError):
        svc.update_channel_control("g1", "vc1", actor_id=200, bitrate=1000)
