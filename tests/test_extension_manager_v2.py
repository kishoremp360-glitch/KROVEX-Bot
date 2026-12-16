"""Tests for KROVEX Advanced Plugin & Extension Ecosystem V2."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from bot.services.extension_manager import (
    ExtensionDependencyError,
    ExtensionManagerService,
    ExtensionManifest,
    ExtensionSecurityError,
)


def test_extension_trust_integrity_and_core_protection(tmp_path: Path) -> None:
    svc = ExtensionManagerService(tmp_path / "ext.sqlite")
    payload = b"trusted-extension-code"
    digest = hashlib.sha256(payload).hexdigest()

    # Untrusted source rejected
    with pytest.raises(ExtensionSecurityError):
        svc.register_extension(
            ExtensionManifest("evil.ext", "Evil", "1.0.0", "optional", "random-github", digest),
            actor_id=100,
        )

    # SHA-256 mismatch rejected
    with pytest.raises(ExtensionSecurityError):
        svc.register_extension(
            ExtensionManifest("bad.hash", "Bad", "1.0.0", "optional", "krovex-official", "0" * 64),
            actor_id=100,
            artifact_bytes=payload,
        )

    # Core extension enabled by default and cannot be disabled
    core = ExtensionManifest("krovex.core", "Core", "2.0.0", "core", "krovex-core", digest)
    res = svc.register_extension(core, actor_id=100, artifact_bytes=payload)
    assert res["enabled"] is True
    with pytest.raises(ExtensionSecurityError):
        svc.disable_extension("krovex.core", actor_id=100)


def test_dependency_resolution_and_circular_rejection(tmp_path: Path) -> None:
    svc = ExtensionManagerService(tmp_path / "ext.sqlite")
    h = "a" * 64

    svc.register_extension(ExtensionManifest("ext.base", "Base", "1.0.0", "optional", "krovex-official", h))
    svc.register_extension(ExtensionManifest("ext.child", "Child", "1.0.0", "optional", "krovex-official", h, dependencies=("ext.base",)))

    svc.enable_extension("ext.base", actor_id=100)
    svc.enable_extension("ext.child", actor_id=100)

    # Cannot disable ext.base while ext.child is enabled
    with pytest.raises(ExtensionDependencyError):
        svc.disable_extension("ext.base", actor_id=100)

    # Circular dependency rejected
    svc.register_extension(ExtensionManifest("ext.a", "A", "1.0.0", "experimental", "krovex-official", h, dependencies=("ext.b",)))
    svc.register_extension(ExtensionManifest("ext.b", "B", "1.0.0", "experimental", "krovex-official", h, dependencies=("ext.a",)))
    with pytest.raises(ExtensionDependencyError):
        svc.enable_extension("ext.a", actor_id=100)
