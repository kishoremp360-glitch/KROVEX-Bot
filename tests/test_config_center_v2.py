"""Tests for KROVEX Advanced Configuration & Control Center V2."""

from __future__ import annotations

from pathlib import Path

import pytest

from bot.services.config_center import (
    ConfigCenterService,
    ConfigScopeError,
    ConfigValidationError,
)


def test_typed_validation_inheritance_and_runtime_listener(tmp_path: Path) -> None:
    svc = ConfigCenterService(tmp_path / "cfg.sqlite")
    observed: list[tuple[str, object]] = []
    svc.register_listener("security.spam_threshold", lambda scope, val: observed.append((scope, val)))

    # Default
    assert svc.get("security.spam_threshold", scope="g1") == 5

    # Global update inherited by g1
    svc.set("security.spam_threshold", 8, scope="global", actor_id=100, is_bot_owner=True)
    assert svc.get("security.spam_threshold", scope="g1") == 8
    assert observed[-1] == ("global", 8)

    # Server override
    svc.set("security.spam_threshold", 3, scope="g1", actor_id=200, is_bot_owner=False)
    assert svc.get("security.spam_threshold", scope="g1") == 3
    assert svc.get("security.spam_threshold", scope="g2") == 8

    # Invalid bounds / type
    with pytest.raises(ConfigValidationError):
        svc.set("security.spam_threshold", 1, scope="g1")
    with pytest.raises(ConfigValidationError):
        svc.set("security.spam_threshold", "5", scope="g1")


def test_global_only_protection_and_rollback(tmp_path: Path) -> None:
    svc = ConfigCenterService(tmp_path / "cfg.sqlite")

    with pytest.raises(ConfigScopeError):
        svc.set("vault.retention_days", 7, scope="g1", actor_id=200, is_bot_owner=False)

    svc.set("general.language", "ta", scope="g1", actor_id=200)
    svc.set("general.language", "es", scope="g1", actor_id=200)
    res = svc.rollback("general.language", target_version=1, scope="g1", actor_id=200)
    assert res["value"] == "ta"
    assert res["version"] == 3
    history = svc.get_history("general.language", scope="g1")
    assert len(history) == 3


def test_profile_preview(tmp_path: Path) -> None:
    svc = ConfigCenterService(tmp_path / "cfg.sqlite")
    preview = svc.preview_profile("strict_moderation", scope="g1")
    assert preview["profile"] == "strict_moderation"
    assert any(c["key"] == "security.spam_threshold" and c["proposed"] == 3 for c in preview["changes"])
