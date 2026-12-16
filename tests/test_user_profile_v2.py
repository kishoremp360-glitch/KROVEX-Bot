"""Tests for KROVEX Advanced User Profile & Personalization V2."""

from __future__ import annotations

from pathlib import Path

import pytest

from bot.services.user_profile import (
    ProfilePrivacyError,
    ProfileValidationError,
    UserProfileService,
)


def test_profile_validation_sanitization_and_links(tmp_path: Path) -> None:
    svc = UserProfileService(tmp_path / "profiles.sqlite")

    prof = svc.update_profile(
        user_id=101,
        display_name="<b>Rai</b>",
        bio="<script>alert(1)</script>Hello KROVEX!",
        accent_color="#06B6D4",
        links=["https://krovex.gg"],
    )
    assert prof["display_name"] == "Rai"
    assert "<script>" not in prof["bio"]
    assert prof["bio"] == "alert(1)Hello KROVEX!"

    with pytest.raises(ProfileValidationError):
        svc.update_profile(user_id=101, accent_color="#000000")

    with pytest.raises(ProfileValidationError):
        svc.update_profile(user_id=101, links=["http://insecure.example.com"])


def test_privacy_visibility_search_export_and_reset(tmp_path: Path) -> None:
    svc = UserProfileService(tmp_path / "profiles.sqlite")
    svc.update_profile(user_id=101, display_name="HiddenUser", visibility="private")
    svc.update_profile(user_id=102, display_name="MemberUser", visibility="server_members")

    # Private profile blocked for others, allowed for self
    with pytest.raises(ProfilePrivacyError):
        svc.get_profile(101, viewer_id=102, same_server=True)
    assert svc.get_profile(101, viewer_id=101)["display_name"] == "HiddenUser"

    # server_members blocked when not same_server
    with pytest.raises(ProfilePrivacyError):
        svc.get_profile(102, viewer_id=999, same_server=False)
    assert svc.get_profile(102, viewer_id=101, same_server=True)["display_name"] == "MemberUser"

    # Search excludes private profiles
    assert svc.search_profiles("HiddenUser") == []
    assert len(svc.search_profiles("MemberUser")) == 1

    # Export and reset
    exported = svc.export_user_data(101)
    assert exported["profile"]["display_name"] == "HiddenUser"
    svc.reset_profile(101)
    assert svc.get_profile(101, viewer_id=101)["exists"] is False
