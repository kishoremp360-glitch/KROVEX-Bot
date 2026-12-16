"""KROVEX Advanced Plugin & Extension Ecosystem V2."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

TRUSTED_SOURCES = {"krovex-core", "krovex-official", "krovex-verified"}
VALID_CATEGORIES = {"core", "optional", "integration", "experimental"}


class ExtensionError(Exception):
    """Base error for extension lifecycle operations."""


class ExtensionSecurityError(ExtensionError):
    """Raised on untrusted source, integrity mismatch, or core protection violation."""


class ExtensionDependencyError(ExtensionError):
    """Raised on missing or circular dependencies."""


@dataclass(frozen=True)
class ExtensionManifest:
    ext_id: str
    name: str
    version: str
    category: str
    source: str
    sha256: str
    dependencies: tuple[str, ...] = ()
    permissions: tuple[str, ...] = ()
    entry_point: str = ""
    description: str = ""


class KrovexExtensionSDK:
    """Stable SDK interface for KROVEX extensions."""

    def __init__(self, manifest: ExtensionManifest) -> None:
        self.manifest = manifest

    async def on_load(self) -> None:
        return None

    async def on_unload(self) -> None:
        return None


class ExtensionManagerService:
    """Centralized extension registry, dependency resolver, and lifecycle manager."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS ext_registry (
                    ext_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    version TEXT NOT NULL,
                    category TEXT NOT NULL,
                    source TEXT NOT NULL,
                    sha256 TEXT NOT NULL,
                    dependencies_json TEXT NOT NULL,
                    permissions_json TEXT NOT NULL,
                    entry_point TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    enabled INTEGER NOT NULL DEFAULT 0,
                    health_status TEXT NOT NULL DEFAULT 'healthy',
                    last_error TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS ext_audit_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    actor_id TEXT NOT NULL,
                    ext_id TEXT NOT NULL,
                    action TEXT NOT NULL,
                    outcome TEXT NOT NULL,
                    details TEXT NOT NULL DEFAULT ''
                );
                """
            )

    def _audit(self, actor_id: int | str, ext_id: str, action: str, outcome: str, details: str = "") -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO ext_audit_log (timestamp, actor_id, ext_id, action, outcome, details) VALUES (?, ?, ?, ?, ?, ?)",
                (datetime.now(timezone.utc).isoformat(), str(actor_id), ext_id, action, outcome, details),
            )

    def register_extension(self, manifest: ExtensionManifest, actor_id: int | str = 0, artifact_bytes: Optional[bytes] = None) -> dict[str, Any]:
        if manifest.category not in VALID_CATEGORIES:
            raise ExtensionError(f"Invalid category: {manifest.category}")
        if manifest.source not in TRUSTED_SOURCES:
            self._audit(actor_id, manifest.ext_id, "EXT_REGISTER", "denied", f"untrusted_source={manifest.source}")
            raise ExtensionSecurityError(f"Untrusted extension source: {manifest.source}")
        if artifact_bytes is not None:
            actual_hash = hashlib.sha256(artifact_bytes).hexdigest()
            if actual_hash != manifest.sha256:
                self._audit(actor_id, manifest.ext_id, "EXT_REGISTER", "denied", "sha256_mismatch")
                raise ExtensionSecurityError("Extension artifact SHA-256 integrity check failed.")

        enabled_default = 1 if manifest.category == "core" else 0
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO ext_registry
                (ext_id, name, version, category, source, sha256, dependencies_json, permissions_json, entry_point, description, enabled, health_status, last_error, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'healthy', '', ?)
                """,
                (
                    manifest.ext_id,
                    manifest.name,
                    manifest.version,
                    manifest.category,
                    manifest.source,
                    manifest.sha256,
                    json.dumps(list(manifest.dependencies)),
                    json.dumps(list(manifest.permissions)),
                    manifest.entry_point,
                    manifest.description,
                    enabled_default,
                    now,
                ),
            )
        self._audit(actor_id, manifest.ext_id, "EXT_REGISTER", "success", f"version={manifest.version}")
        return {"ext_id": manifest.ext_id, "enabled": bool(enabled_default)}

    def _detect_cycle(self, start_id: str, visited: set[str], stack: set[str], all_exts: dict[str, list[str]]) -> None:
        visited.add(start_id)
        stack.add(start_id)
        for dep in all_exts.get(start_id, []):
            if dep not in all_exts:
                raise ExtensionDependencyError(f"Missing dependency '{dep}' required by '{start_id}'.")
            if dep not in visited:
                self._detect_cycle(dep, visited, stack, all_exts)
            elif dep in stack:
                raise ExtensionDependencyError(f"Circular dependency detected involving '{start_id}' -> '{dep}'.")
        stack.remove(start_id)

    def enable_extension(self, ext_id: str, actor_id: int | str = 0) -> dict[str, Any]:
        with self._connect() as conn:
            rows = conn.execute("SELECT ext_id, dependencies_json, enabled FROM ext_registry").fetchall()
            all_deps = {r["ext_id"]: json.loads(r["dependencies_json"]) for r in rows}
            if ext_id not in all_deps:
                raise ExtensionError(f"Extension not found: {ext_id}")
            self._detect_cycle(ext_id, set(), set(), all_deps)
            conn.execute(
                "UPDATE ext_registry SET enabled = 1, updated_at = ? WHERE ext_id = ?",
                (datetime.now(timezone.utc).isoformat(), ext_id),
            )
        self._audit(actor_id, ext_id, "EXT_ENABLE", "success")
        return {"ext_id": ext_id, "enabled": True}

    def disable_extension(self, ext_id: str, actor_id: int | str = 0) -> dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute("SELECT category FROM ext_registry WHERE ext_id = ?", (ext_id,)).fetchone()
            if not row:
                raise ExtensionError(f"Extension not found: {ext_id}")
            if row["category"] == "core":
                raise ExtensionSecurityError(f"Core extension '{ext_id}' cannot be disabled.")
            dependents = conn.execute("SELECT ext_id, dependencies_json FROM ext_registry WHERE enabled = 1 AND ext_id != ?", (ext_id,)).fetchall()
            for dep in dependents:
                if ext_id in json.loads(dep["dependencies_json"]):
                    raise ExtensionDependencyError(f"Cannot disable '{ext_id}': required by enabled extension '{dep['ext_id']}'.")
            conn.execute(
                "UPDATE ext_registry SET enabled = 0, updated_at = ? WHERE ext_id = ?",
                (datetime.now(timezone.utc).isoformat(), ext_id),
            )
        self._audit(actor_id, ext_id, "EXT_DISABLE", "success")
        return {"ext_id": ext_id, "enabled": False}

    def list_extensions(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM ext_registry ORDER BY category, name").fetchall()
        return [dict(r) for r in rows]
