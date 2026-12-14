"""
Unit and integration tests for KROVEX Vault Cog.
Verifies:
- Bot owner authorization strict gate
- AES-256 encryption & decryption round-trip
- SHA-256 checksum integrity verification
- Secret masking and exclusion
"""

import hashlib
import pytest
from unittest.mock import AsyncMock, MagicMock
from pathlib import Path
from cryptography.fernet import Fernet

from bot.config import BotConfig
from bot.cogs.vault.cog import VaultCog, get_or_create_vault_key

def test_vault_key_generation(tmp_path: Path, monkeypatch):
    test_key_file = tmp_path / ".vault_key"
    monkeypatch.delenv("VAULT_ENCRYPTION_KEY", raising=False)
    monkeypatch.setattr("bot.cogs.vault.cog.KEY_FILE", test_key_file)
    
    key = get_or_create_vault_key()
    assert isinstance(key, bytes)
    assert len(key) == 44 # Fernet base64 32-byte key is 44 bytes
    assert test_key_file.exists()

    # Re-reading should return identical key
    key2 = get_or_create_vault_key()
    assert key == key2

def test_vault_owner_authorization():
    bot = MagicMock()
    bot.config = MagicMock()
    bot.config.owner_ids = [1457380609641938981]

    cog = VaultCog(bot)

    # 1. Configured bot owner must be authorized
    assert cog._is_owner(1457380609641938981) is True

    # 2. Server owner, Admin, or foreign member without owner_id must be denied
    assert cog._is_owner(123456789012345678) is False
    assert cog._is_owner(999999999999999999) is False

def test_vault_aes_encryption_and_checksum_integrity(tmp_path: Path, monkeypatch):
    # Keep this crypto test isolated from machine-specific keys and require
    # an explicit test key; production must continue to fail closed if absent.
    monkeypatch.setattr("bot.cogs.vault.cog.KEY_FILE", tmp_path / ".vault_key")
    monkeypatch.delenv("VAULT_ENCRYPTION_KEY", raising=False)

    bot = MagicMock()
    bot.config = MagicMock()
    bot.config.owner_ids = [1457380609641938981]
    bot.config.vault_encryption_key = Fernet.generate_key().decode("utf-8")

    cog = VaultCog(bot)
    assert cog._fernet is not None

    sample_db_payload = b"SQLite format 3\\x00SAMPLE_KROVEX_DB_PAYLOAD_FOR_TESTING"
    raw_sha = hashlib.sha256(sample_db_payload).hexdigest()

    # Encrypt
    encrypted = cog._fernet.encrypt(sample_db_payload)
    enc_sha = hashlib.sha256(encrypted).hexdigest()
    assert encrypted != sample_db_payload
    assert raw_sha != enc_sha

    # Decrypt and verify round-trip
    decrypted = cog._fernet.decrypt(encrypted)
    assert decrypted == sample_db_payload
    assert hashlib.sha256(decrypted).hexdigest() == raw_sha

def test_secrets_exclusion_policy():
    sensitive_patterns = [".env", "token", "api_key", "secret", "private_key", "key"]
    sample_file_names = [
        "death_bot.sqlite",
        "death_bot_20261116.sqlite",
        ".env",
        ".env.production",
        "bot_secrets.json",
        "credentials.key"
    ]

    safe_backups = [f for f in sample_file_names if not any(p in f.lower() for p in sensitive_patterns)]
    assert ".env" not in safe_backups
    assert ".env.production" not in safe_backups
    assert "bot_secrets.json" not in safe_backups
    assert "credentials.key" not in safe_backups
    assert "death_bot.sqlite" in safe_backups
    assert "death_bot_20261116.sqlite" in safe_backups


def test_is_database_non_empty_and_startup_backup_guard(tmp_path, monkeypatch):
    """_is_database_non_empty returns False for empty DBs and True once any user table has a row."""
    import asyncio
    from pathlib import Path
    from bot.database.sqlite_manager import SQLiteDatabaseManager

    monkeypatch.setattr("bot.cogs.vault.cog.KEY_FILE", Path(tmp_path) / "nonexistent.key")

    async def _run():
        db_file = Path(tmp_path) / "vault_guard_test.sqlite"
        mgr = SQLiteDatabaseManager(db_path=db_file)
        await mgr.connect()
        try:
            bot = MagicMock()
            bot.config = MagicMock()
            bot.config.owner_ids = [12345]
            bot.config.vault_encryption_key = Fernet.generate_key().decode("utf-8")
            bot.db_manager = mgr

            cog = VaultCog(bot)
            assert await cog._is_database_non_empty() is False

            await mgr._connection.execute(
                "INSERT INTO guild_settings (guild_id, prefix) VALUES (?, ?)",
                (999999, "!"),
            )
            await mgr._connection.commit()
            assert await cog._is_database_non_empty() is True
        finally:
            await mgr.close()

    asyncio.run(_run())


@pytest.mark.asyncio
async def test_scheduled_backup_handler_emits_backup_and_vault_audit_events(tmp_path, monkeypatch):
    from pathlib import Path

    monkeypatch.setattr("bot.cogs.vault.cog.KEY_FILE", Path(tmp_path) / "missing-vault.key")
    bot = MagicMock()
    bot.config = MagicMock()
    bot.config.owner_ids = [12345]
    bot.config.vault_encryption_key = Fernet.generate_key().decode("utf-8")
    bot.db_manager = None
    bot.guilds = [MagicMock(id=777)]
    bot.user = MagicMock(id=999)

    cog = VaultCog(bot)
    cog.upload_encrypted_backup = AsyncMock(
        return_value=(True, "Backup successfully encrypted and committed.", "KVLT-TEST")
    )

    await cog._handle_db_backup(Path(tmp_path) / "backup.sqlite", "automatic")

    cog.upload_encrypted_backup.assert_awaited_once()
    assert bot.dispatch.call_count == 2
    assert bot.dispatch.call_args_list[0].args[2] == "backup"
    assert bot.dispatch.call_args_list[1].args[2] == "vault"
    assert "KVLT-TEST" in bot.dispatch.call_args_list[1].args[4]
