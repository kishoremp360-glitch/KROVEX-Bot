"""Tests for KROVEX Advanced Backup, Disaster Recovery & Data Protection V2."""

from __future__ import annotations

import asyncio
import sqlite3
import zipfile
from pathlib import Path

import pytest
from cryptography.fernet import Fernet

from bot.services.backup_recovery import (
    BackupConcurrencyError,
    BackupRecoveryManager,
    BackupSecurityError,
)


def _create_sample_db(path: Path, value: str = "initial") -> None:
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA user_version=7")
    conn.execute("CREATE TABLE IF NOT EXISTS items (id INTEGER PRIMARY KEY, name TEXT)")
    conn.execute("INSERT INTO items (name) VALUES (?)", (value,))
    conn.commit()
    conn.close()


@pytest.mark.asyncio
async def test_backup_encrypt_verify_and_restore_cycle(tmp_path: Path) -> None:
    db_path = tmp_path / "death_bot.sqlite"
    backups_dir = tmp_path / "backups"
    _create_sample_db(db_path, "v1")

    key = Fernet.generate_key()
    mgr = BackupRecoveryManager(db_path=db_path, backups_dir=backups_dir, fernet_key=key)

    rec = await mgr.create_backup(backup_type="manual", scope="database", actor_id=1001, encrypt=True)
    assert rec.result == "success"
    assert rec.encrypted is True
    assert rec.schema_version == "7"
    assert Path(rec.storage_location).exists()

    verify = await mgr.verify_backup(rec.backup_id, actor_id=1001)
    assert verify["passed"] is True

    drill = await mgr.run_recovery_drill(rec.backup_id, actor_id=1001)
    assert drill["passed"] is True

    # Mutate DB, then restore using confirmation token
    _create_sample_db(db_path, "v2_corrupted")
    preview = mgr.generate_restore_preview(rec.backup_id, mode="database_only")
    assert preview["valid"] is True
    token = mgr.issue_confirmation_token(rec.backup_id, "database_only", owner_id=1001)

    res = await mgr.execute_restore(rec.backup_id, "database_only", owner_id=1001, confirmation_token=token)
    assert res["success"] is True
    assert res["safety_snapshot_id"].startswith("bkp_")

    conn = sqlite3.connect(db_path)
    rows = conn.execute("SELECT name FROM items").fetchall()
    conn.close()
    assert rows == [("v1",)]


@pytest.mark.asyncio
async def test_missing_encryption_key_fails_gracefully(tmp_path: Path) -> None:
    db_path = tmp_path / "death_bot.sqlite"
    _create_sample_db(db_path)
    mgr = BackupRecoveryManager(db_path=db_path, backups_dir=tmp_path / "backups", fernet_key=None)

    rec = await mgr.create_backup(encrypt=True, actor_id=1)
    assert rec.result == "failed"
    assert "VAULT_ENCRYPTION_KEY" in rec.error_details
    health = mgr.get_health_summary()
    assert health["healthy"] is False


@pytest.mark.asyncio
async def test_corrupted_backup_detection(tmp_path: Path) -> None:
    db_path = tmp_path / "death_bot.sqlite"
    _create_sample_db(db_path)
    key = Fernet.generate_key()
    mgr = BackupRecoveryManager(db_path=db_path, backups_dir=tmp_path / "backups", fernet_key=key)

    rec = await mgr.create_backup(encrypt=True, actor_id=1)
    Path(rec.storage_location).write_bytes(b"corrupted-bytes")

    verify = await mgr.verify_backup(rec.backup_id, actor_id=1)
    assert verify["passed"] is False
    assert "mismatch" in verify["details"].lower()


@pytest.mark.asyncio
async def test_restore_authorization_and_path_traversal_protection(tmp_path: Path) -> None:
    db_path = tmp_path / "death_bot.sqlite"
    _create_sample_db(db_path)
    key = Fernet.generate_key()
    mgr = BackupRecoveryManager(db_path=db_path, backups_dir=tmp_path / "backups", fernet_key=key)

    rec = await mgr.create_backup(encrypt=True, actor_id=1001)
    token = mgr.issue_confirmation_token(rec.backup_id, "database_only", owner_id=1001)

    with pytest.raises(BackupSecurityError):
        await mgr.execute_restore(rec.backup_id, "database_only", owner_id=9999, confirmation_token=token)

    bad_zip = tmp_path / "evil.zip"
    with zipfile.ZipFile(bad_zip, "w") as zf:
        zf.writestr("../../etc/passwd", "root:x:0:0")
    with zipfile.ZipFile(bad_zip, "r") as zf:
        with pytest.raises(BackupSecurityError):
            mgr._validate_archive_members(zf)


@pytest.mark.asyncio
async def test_concurrent_backup_prevention(tmp_path: Path) -> None:
    db_path = tmp_path / "death_bot.sqlite"
    _create_sample_db(db_path)
    mgr = BackupRecoveryManager(db_path=db_path, backups_dir=tmp_path / "backups", fernet_key=Fernet.generate_key())

    await mgr._op_lock.acquire()
    try:
        with pytest.raises(BackupConcurrencyError):
            await mgr.create_backup(actor_id=1)
    finally:
        mgr._op_lock.release()
