"""KROVEX Advanced Backup, Disaster Recovery & Data Protection V2."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import secrets
import shutil
import sqlite3
import tempfile
import zipfile
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

from cryptography.fernet import Fernet, InvalidToken

logger = logging.getLogger("death_bot.backup_recovery")

VALID_RECOVERY_MODES = {
    "database_only",
    "config_only",
    "selected_data",
    "full_application",
    "point_in_time",
    "emergency_corruption",
}


class BackupSecurityError(Exception):
    """Raised when archive path traversal, tampering, or unauthorized access is detected."""


class BackupConcurrencyError(Exception):
    """Raised when a backup or restore operation is already in progress."""


@dataclass
class BackupRecord:
    backup_id: str
    created_at: str
    backup_type: str
    scope: str
    schema_version: str
    file_size: int
    encrypted: bool
    integrity_status: str
    storage_location: str
    result: str
    sha256: str = ""
    error_details: str = ""
    expires_at: Optional[str] = None


class BackupRecoveryManager:
    """Centralized backup, integrity verification, health monitoring, and isolated disaster recovery."""

    def __init__(
        self,
        db_path: Path,
        backups_dir: Path,
        metadata_db_path: Optional[Path] = None,
        fernet_key: Optional[bytes] = None,
        retention_days: int = 30,
        max_backups: int = 50,
    ) -> None:
        self.db_path = Path(db_path)
        self.backups_dir = Path(backups_dir)
        self.backups_dir.mkdir(parents=True, exist_ok=True)
        self.metadata_db_path = Path(metadata_db_path) if metadata_db_path else self.backups_dir / "backup_metadata.sqlite"
        self._fernet_key = fernet_key
        self.retention_days = max(1, int(retention_days))
        self.max_backups = max(1, int(max_backups))
        self._op_lock = asyncio.Lock()
        self._confirmation_tokens: dict[str, dict[str, Any]] = {}
        self._init_metadata_db()

    def _get_fernet(self) -> Optional[Fernet]:
        if not self._fernet_key:
            return None
        return Fernet(self._fernet_key)

    def _connect_meta(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.metadata_db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_metadata_db(self) -> None:
        with self._connect_meta() as conn:
            conn.executescript(
                """
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS backup_inventory (
                    backup_id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    backup_type TEXT NOT NULL,
                    scope TEXT NOT NULL,
                    schema_version TEXT NOT NULL,
                    file_size INTEGER NOT NULL,
                    encrypted INTEGER NOT NULL,
                    integrity_status TEXT NOT NULL,
                    storage_location TEXT NOT NULL,
                    result TEXT NOT NULL,
                    sha256 TEXT NOT NULL DEFAULT '',
                    error_details TEXT NOT NULL DEFAULT '',
                    expires_at TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_backup_created ON backup_inventory(created_at DESC);

                CREATE TABLE IF NOT EXISTS backup_verifications (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    backup_id TEXT NOT NULL,
                    verified_at TEXT NOT NULL,
                    passed INTEGER NOT NULL,
                    details TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS recovery_operations (
                    operation_id TEXT PRIMARY KEY,
                    backup_id TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    requested_by INTEGER NOT NULL,
                    confirmed_by INTEGER,
                    status TEXT NOT NULL,
                    safety_snapshot_id TEXT,
                    started_at TEXT NOT NULL,
                    completed_at TEXT,
                    details TEXT NOT NULL DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS recovery_drills (
                    drill_id TEXT PRIMARY KEY,
                    backup_id TEXT NOT NULL,
                    executed_at TEXT NOT NULL,
                    passed INTEGER NOT NULL,
                    schema_valid INTEGER NOT NULL,
                    integrity_result TEXT NOT NULL,
                    details TEXT NOT NULL DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS backup_audit_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    actor_id INTEGER NOT NULL,
                    action TEXT NOT NULL,
                    target TEXT NOT NULL,
                    outcome TEXT NOT NULL,
                    details TEXT NOT NULL DEFAULT ''
                );
                """
            )

    def _record_audit(self, actor_id: int, action: str, target: str, outcome: str, details: str = "") -> None:
        with self._connect_meta() as conn:
            conn.execute(
                "INSERT INTO backup_audit_log (timestamp, actor_id, action, target, outcome, details) VALUES (?, ?, ?, ?, ?, ?)",
                (datetime.now(timezone.utc).isoformat(), actor_id, action, target, outcome, details),
            )

    @staticmethod
    def _sqlite_backup_sync(src_path: Path, dst_path: Path) -> str:
        """Use SQLite's online backup API (WAL-safe) and return schema version."""
        src = sqlite3.connect(f"file:{src_path}?mode=ro", uri=True)
        dst = sqlite3.connect(dst_path)
        try:
            src.backup(dst)
            row = dst.execute("PRAGMA user_version").fetchone()
            schema_version = str(row[0] if row else 0)
            integrity = dst.execute("PRAGMA integrity_check").fetchone()
            if not integrity or integrity[0] != "ok":
                raise RuntimeError(f"SQLite integrity check failed: {integrity}")
            return schema_version
        finally:
            dst.close()
            src.close()

    @staticmethod
    def _validate_archive_members(zf: zipfile.ZipFile) -> None:
        """Prevent path traversal and unexpected archive entries."""
        for info in zf.infolist():
            name = info.filename
            if name.startswith("/") or name.startswith("\\") or ".." in Path(name).parts:
                raise BackupSecurityError(f"Unsafe archive entry rejected: {name}")

    async def create_backup(
        self,
        backup_type: str = "manual",
        scope: str = "database",
        actor_id: int = 0,
        encrypt: bool = True,
    ) -> BackupRecord:
        if self._op_lock.locked():
            raise BackupConcurrencyError("Another backup or restore operation is currently in progress.")

        async with self._op_lock:
            now = datetime.now(timezone.utc)
            backup_id = f"bkp_{now.strftime('%Y%m%d_%H%M%S')}_{secrets.token_hex(4)}"
            expires_at = (now + timedelta(days=self.retention_days)).isoformat()

            if not self.db_path.exists():
                rec = BackupRecord(
                    backup_id=backup_id,
                    created_at=now.isoformat(),
                    backup_type=backup_type,
                    scope=scope,
                    schema_version="0",
                    file_size=0,
                    encrypted=False,
                    integrity_status="failed",
                    storage_location="",
                    result="failed",
                    error_details=f"Source database not found: {self.db_path}",
                    expires_at=expires_at,
                )
                self._save_record(rec)
                self._record_audit(actor_id, "BACKUP_CREATE", backup_id, "failed", rec.error_details)
                return rec

            fernet = self._get_fernet() if encrypt else None
            if encrypt and fernet is None:
                rec = BackupRecord(
                    backup_id=backup_id,
                    created_at=now.isoformat(),
                    backup_type=backup_type,
                    scope=scope,
                    schema_version="0",
                    file_size=0,
                    encrypted=False,
                    integrity_status="failed",
                    storage_location="",
                    result="failed",
                    error_details="Encryption requested but VAULT_ENCRYPTION_KEY is missing.",
                    expires_at=expires_at,
                )
                self._save_record(rec)
                self._record_audit(actor_id, "BACKUP_CREATE", backup_id, "failed", rec.error_details)
                return rec

            with tempfile.TemporaryDirectory() as tmpdir:
                tmp_sqlite = Path(tmpdir) / "database.sqlite"
                schema_version = await asyncio.to_thread(self._sqlite_backup_sync, self.db_path, tmp_sqlite)
                raw_bytes = tmp_sqlite.read_bytes()

            if fernet is not None:
                payload = fernet.encrypt(raw_bytes)
                out_path = self.backups_dir / f"{backup_id}.sqlite.enc"
                encrypted_flag = True
            else:
                payload = raw_bytes
                out_path = self.backups_dir / f"{backup_id}.sqlite"
                encrypted_flag = False

            out_path.write_bytes(payload)
            sha256 = hashlib.sha256(payload).hexdigest()

            rec = BackupRecord(
                backup_id=backup_id,
                created_at=now.isoformat(),
                backup_type=backup_type,
                scope=scope,
                schema_version=schema_version,
                file_size=len(payload),
                encrypted=encrypted_flag,
                integrity_status="verified",
                storage_location=str(out_path),
                result="success",
                sha256=sha256,
                expires_at=expires_at,
            )
            self._save_record(rec)
            self._record_audit(actor_id, "BACKUP_CREATE", backup_id, "success", f"size={len(payload)}")
            return rec

    def _save_record(self, rec: BackupRecord) -> None:
        with self._connect_meta() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO backup_inventory
                (backup_id, created_at, backup_type, scope, schema_version, file_size, encrypted,
                 integrity_status, storage_location, result, sha256, error_details, expires_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rec.backup_id,
                    rec.created_at,
                    rec.backup_type,
                    rec.scope,
                    rec.schema_version,
                    rec.file_size,
                    1 if rec.encrypted else 0,
                    rec.integrity_status,
                    rec.storage_location,
                    rec.result,
                    rec.sha256,
                    rec.error_details,
                    rec.expires_at,
                ),
            )

    def list_backups(self, query: str = "", limit: int = 50) -> list[dict[str, Any]]:
        with self._connect_meta() as conn:
            if query:
                like = f"%{query}%"
                rows = conn.execute(
                    "SELECT * FROM backup_inventory WHERE backup_id LIKE ? OR backup_type LIKE ? OR scope LIKE ? ORDER BY created_at DESC LIMIT ?",
                    (like, like, like, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM backup_inventory ORDER BY created_at DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        return [dict(r) for r in rows]

    def get_backup(self, backup_id: str) -> Optional[dict[str, Any]]:
        with self._connect_meta() as conn:
            row = conn.execute("SELECT * FROM backup_inventory WHERE backup_id = ?", (backup_id,)).fetchone()
        return dict(row) if row else None

    async def verify_backup(self, backup_id: str, actor_id: int = 0) -> dict[str, Any]:
        rec = self.get_backup(backup_id)
        if not rec:
            return {"passed": False, "backup_id": backup_id, "details": "Backup record not found."}

        path = Path(rec["storage_location"])
        if not path.exists():
            self._update_integrity(backup_id, "missing")
            return {"passed": False, "backup_id": backup_id, "details": "Backup file missing on disk."}

        payload = path.read_bytes()
        if rec["sha256"] and hashlib.sha256(payload).hexdigest() != rec["sha256"]:
            self._update_integrity(backup_id, "corrupted")
            return {"passed": False, "backup_id": backup_id, "details": "SHA-256 checksum mismatch."}

        if rec["encrypted"]:
            fernet = self._get_fernet()
            if not fernet:
                return {"passed": False, "backup_id": backup_id, "details": "Missing VAULT_ENCRYPTION_KEY."}
            try:
                raw_bytes = fernet.decrypt(payload)
            except InvalidToken:
                self._update_integrity(backup_id, "corrupted")
                return {"passed": False, "backup_id": backup_id, "details": "Fernet decryption failed (invalid token/key)."}
        else:
            raw_bytes = payload

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_db = Path(tmpdir) / "verify.sqlite"
            tmp_db.write_bytes(raw_bytes)
            try:
                conn = sqlite3.connect(tmp_db)
                res = conn.execute("PRAGMA integrity_check").fetchone()
                conn.close()
                if not res or res[0] != "ok":
                    self._update_integrity(backup_id, "corrupted")
                    return {"passed": False, "backup_id": backup_id, "details": f"SQLite integrity failed: {res}"}
            except Exception as exc:
                self._update_integrity(backup_id, "corrupted")
                return {"passed": False, "backup_id": backup_id, "details": str(exc)}

        self._update_integrity(backup_id, "verified")
        with self._connect_meta() as conn:
            conn.execute(
                "INSERT INTO backup_verifications (backup_id, verified_at, passed, details) VALUES (?, ?, ?, ?)",
                (backup_id, datetime.now(timezone.utc).isoformat(), 1, "SHA-256 + SQLite PRAGMA integrity_check ok"),
            )
        self._record_audit(actor_id, "BACKUP_VERIFY", backup_id, "passed", "integrity_check ok")
        return {"passed": True, "backup_id": backup_id, "details": "Verified successfully."}

    def _update_integrity(self, backup_id: str, status: str) -> None:
        with self._connect_meta() as conn:
            conn.execute("UPDATE backup_inventory SET integrity_status = ? WHERE backup_id = ?", (status, backup_id))

    async def run_recovery_drill(self, backup_id: Optional[str] = None, actor_id: int = 0) -> dict[str, Any]:
        if not backup_id:
            backups = self.list_backups(limit=1)
            if not backups:
                return {"passed": False, "details": "No backups available for drill."}
            backup_id = backups[0]["backup_id"]

        verify_res = await self.verify_backup(backup_id, actor_id=actor_id)
        drill_id = f"drill_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{secrets.token_hex(3)}"
        passed = bool(verify_res.get("passed"))
        with self._connect_meta() as conn:
            conn.execute(
                "INSERT INTO recovery_drills (drill_id, backup_id, executed_at, passed, schema_valid, integrity_result, details) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (drill_id, backup_id, datetime.now(timezone.utc).isoformat(), 1 if passed else 0, 1 if passed else 0, "ok" if passed else "failed", verify_res.get("details", "")),
            )
        self._record_audit(actor_id, "RECOVERY_DRILL", backup_id, "passed" if passed else "failed", verify_res.get("details", ""))
        return {"drill_id": drill_id, "backup_id": backup_id, "passed": passed, "details": verify_res.get("details", "")}

    def generate_restore_preview(self, backup_id: str, mode: str = "database_only") -> dict[str, Any]:
        if mode not in VALID_RECOVERY_MODES:
            return {"valid": False, "error": f"Unsupported recovery mode: {mode}"}
        rec = self.get_backup(backup_id)
        if not rec:
            return {"valid": False, "error": "Backup not found."}
        return {
            "valid": True,
            "backup_id": backup_id,
            "mode": mode,
            "target_db": str(self.db_path),
            "created_at": rec["created_at"],
            "schema_version": rec["schema_version"],
            "encrypted": bool(rec["encrypted"]),
            "integrity_status": rec["integrity_status"],
            "pre_restore_snapshot_required": True,
        }

    def issue_confirmation_token(self, backup_id: str, mode: str, owner_id: int, ttl_seconds: int = 300) -> str:
        token = secrets.token_urlsafe(24)
        self._confirmation_tokens[token] = {
            "backup_id": backup_id,
            "mode": mode,
            "owner_id": owner_id,
            "expires_at": datetime.now(timezone.utc) + timedelta(seconds=ttl_seconds),
        }
        return token

    async def execute_restore(
        self,
        backup_id: str,
        mode: str,
        owner_id: int,
        confirmation_token: str,
    ) -> dict[str, Any]:
        token_data = self._confirmation_tokens.get(confirmation_token)
        if not token_data:
            raise BackupSecurityError("Invalid or missing restore confirmation token.")
        if token_data["owner_id"] != owner_id:
            raise BackupSecurityError("Confirmation token belongs to a different owner.")
        if token_data["backup_id"] != backup_id or token_data["mode"] != mode:
            raise BackupSecurityError("Confirmation token does not match backup_id or mode.")
        if datetime.now(timezone.utc) > token_data["expires_at"]:
            self._confirmation_tokens.pop(confirmation_token, None)
            raise BackupSecurityError("Restore confirmation token has expired.")

        if self._op_lock.locked():
            raise BackupConcurrencyError("Another backup or restore operation is in progress.")

        verify_res = await self.verify_backup(backup_id, actor_id=owner_id)
        if not verify_res.get("passed"):
            return {"success": False, "error": f"Pre-restore verification failed: {verify_res.get('details')}"}

        # Create pre-restore safety snapshot before touching target DB
        safety = await self.create_backup(backup_type="pre_restore_safety", scope="database", actor_id=owner_id, encrypt=bool(self._fernet_key))
        if safety.result != "success":
            return {"success": False, "error": f"Pre-restore safety snapshot failed: {safety.error_details}"}

        async with self._op_lock:
            self._confirmation_tokens.pop(confirmation_token, None)
            op_id = f"rst_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{secrets.token_hex(4)}"
            rec = self.get_backup(backup_id)
            assert rec is not None
            payload = Path(rec["storage_location"]).read_bytes()
            raw_bytes = self._get_fernet().decrypt(payload) if rec["encrypted"] else payload

            with tempfile.TemporaryDirectory() as tmpdir:
                tmp_db = Path(tmpdir) / "restore_stage.sqlite"
                tmp_db.write_bytes(raw_bytes)
                # Clean stale WAL/SHM files before atomic replace
                for suffix in ("-wal", "-shm"):
                    stale = Path(str(self.db_path) + suffix)
                    if stale.exists():
                        stale.unlink()
                shutil.copy2(tmp_db, self.db_path)

            with self._connect_meta() as conn:
                conn.execute(
                    "INSERT INTO recovery_operations (operation_id, backup_id, mode, requested_by, confirmed_by, status, safety_snapshot_id, started_at, completed_at, details) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (op_id, backup_id, mode, owner_id, owner_id, "completed", safety.backup_id, datetime.now(timezone.utc).isoformat(), datetime.now(timezone.utc).isoformat(), "Restored safely with pre-restore snapshot."),
                )
            self._record_audit(owner_id, "RESTORE_EXECUTE", backup_id, "completed", f"op_id={op_id}, safety={safety.backup_id}")
            return {"success": True, "operation_id": op_id, "safety_snapshot_id": safety.backup_id, "backup_id": backup_id}

    def get_health_summary(self) -> dict[str, Any]:
        backups = self.list_backups(limit=100)
        successful = [b for b in backups if b["result"] == "success"]
        failed = [b for b in backups if b["result"] != "success"]
        latest = successful[0] if successful else None
        warnings: list[str] = []
        if not latest:
            warnings.append("No successful backup recorded.")
        if not self._fernet_key:
            warnings.append("VAULT_ENCRYPTION_KEY is not configured.")
        if failed and (not latest or failed[0]["created_at"] > latest["created_at"]):
            warnings.append("Most recent backup attempt failed.")
        return {
            "total_backups": len(backups),
            "successful_backups": len(successful),
            "failed_backups": len(failed),
            "latest_backup": latest,
            "encryption_configured": bool(self._fernet_key),
            "retention_days": self.retention_days,
            "warnings": warnings,
            "healthy": len(warnings) == 0,
        }
