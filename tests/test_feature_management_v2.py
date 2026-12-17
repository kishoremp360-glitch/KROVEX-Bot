"""Tests for KROVEX Advanced Global Command & Feature Management V2."""

from __future__ import annotations

from pathlib import Path

import pytest

from bot.services.feature_management import (
    EssentialModuleError,
    FeatureDependencyError,
    FeatureManagementError,
    FeatureManagementService,
)


def test_essential_protection_dependency_and_precedence(tmp_path: Path) -> None:
    svc = FeatureManagementService(tmp_path / "fm.sqlite")

    # Essential module protected without confirmation
    with pytest.raises(EssentialModuleError):
        svc.set_global_enabled("vault", False, actor_id=100, confirm_essential=False)

    # Dependency protection: notifications required by tickets & automation
    with pytest.raises(FeatureDependencyError):
        svc.set_global_enabled("notifications", False, actor_id=100)

    # Global disable takes precedence over server override
    svc.set_global_enabled("music", False, actor_id=100)
    assert svc.is_enabled("music", "g1") is False
    with pytest.raises(FeatureManagementError):
        svc.set_server_enabled("g1", "music", True, actor_id=200)

    # Re-enable globally -> server can toggle independently
    svc.set_global_enabled("music", True, actor_id=100)
    svc.set_server_enabled("g1", "music", False, actor_id=200)
    assert svc.is_enabled("music", "g1") is False
    assert svc.is_enabled("music", "g2") is True
