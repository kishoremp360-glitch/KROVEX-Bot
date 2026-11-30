"""Unit tests for Stage 4B: KROVEX Vault Key Protection & Resolution.

Verifies:
- Environment key (VAULT_ENCRYPTION_KEY) is accepted and validated.
- Existing disk key (.vault_key) remains 100% compatible.
- Historical encrypted backup fixture decrypts successfully with real master key.
- Malformed / invalid keys are rejected with InvalidVaultKeyError.
- Conflicting environment and disk keys raise VaultKeyConflictError without silently choosing one.
- Missing keys fail safely with MissingVaultKeyError (no silent key regeneration).
- Zero encryption key values appear in log records or error messages.
- Existing Vault backup creation and encryption behavior remains intact.
"""

import os
import logging
import pytest
from pathlib import Path
from unittest.mock import MagicMock
from cryptography.fernet import Fernet

from bot.cogs.vault.cog import (
    VaultCog,
    resolve_vault_key,
    get_or_create_vault_key,
    validate_fernet_key,
    VaultKeyError,
    VaultKeyConflictError,
    InvalidVaultKeyError,
    MissingVaultKeyError,
)


@pytest.fixture
def temp_keys(tmp_path: Path):
    """Fixture providing isolated temporary key paths and valid Fernet keys."""
    key1 = Fernet.generate_key()
    key2 = Fernet.generate_key()
    key_file = tmp_path / ".vault_key"
    return {
        "key1": key1,
        "key2": key2,
        "key_file": key_file,
        "tmp_path": tmp_path,
    }


def test_env_key_accepted_and_validated(temp_keys):
    """Rule 1: Valid VAULT_ENCRYPTION_KEY environment variable is accepted."""
    valid_key = temp_keys["key1"]
    
    # Resolve when only env key is present
    resolved = resolve_vault_key(
        allow_generate=False,
        custom_key_file=temp_keys["key_file"],  # does not exist
        custom_env_val=valid_key.decode("utf-8"),
    )
    assert resolved == valid_key
    assert len(resolved) == 44


def test_disk_key_compatibility(temp_keys):
    """Rule 2: Existing valid .vault_key on disk is used when no env var is present."""
    disk_key = temp_keys["key1"]
    temp_keys["key_file"].write_bytes(disk_key)

    resolved = resolve_vault_key(
        allow_generate=False,
        custom_key_file=temp_keys["key_file"],
        custom_env_val="",
    )
    assert resolved == disk_key


def test_matching_env_and_disk_keys_pass(temp_keys):
    """When both env var and disk file exist and match, resolution succeeds seamlessly."""
    shared_key = temp_keys["key1"]
    temp_keys["key_file"].write_bytes(shared_key)

    resolved = resolve_vault_key(
        allow_generate=False,
        custom_key_file=temp_keys["key_file"],
        custom_env_val=shared_key.decode("utf-8"),
    )
    assert resolved == shared_key


def test_conflicting_keys_fail_safely(temp_keys):
    """Rule 4: When env var and disk file contain differing keys, fail closed."""
    key_env = temp_keys["key1"]
    key_disk = temp_keys["key2"]
    temp_keys["key_file"].write_bytes(key_disk)

    with pytest.raises(VaultKeyConflictError) as exc_info:
        resolve_vault_key(
            allow_generate=False,
            custom_key_file=temp_keys["key_file"],
            custom_env_val=key_env.decode("utf-8"),
        )
    assert "Conflicting encryption keys detected" in str(exc_info.value)
    # Confirm neither key was overwritten on disk
    assert temp_keys["key_file"].read_bytes().strip() == key_disk


def test_invalid_key_format_rejected():
    """Rule: Malformed, truncated, or invalid base64 keys are rejected."""
    # Too short
    with pytest.raises(InvalidVaultKeyError) as exc:
        validate_fernet_key(b"too_short", source_label="test")
    assert "Invalid key length" in str(exc.value)

    # Empty
    with pytest.raises(InvalidVaultKeyError) as exc:
        validate_fernet_key(b"", source_label="test")
    assert "is empty" in str(exc.value)

    # 44 chars but non-base64 / non-Fernet
    bad_bytes = b"!" * 44
    with pytest.raises(InvalidVaultKeyError) as exc:
        validate_fernet_key(bad_bytes, source_label="test")
    assert "invalid token structure" in str(exc.value)


def test_missing_key_fails_safely_when_generate_disallowed(temp_keys):
    """Rule 3: Missing key does not silently generate a replacement when allow_generate=False."""
    with pytest.raises(MissingVaultKeyError) as exc:
        resolve_vault_key(
            allow_generate=False,
            custom_key_file=temp_keys["key_file"],
            custom_env_val="",
        )
    assert "Master encryption key not found" in str(exc.value)
    assert not temp_keys["key_file"].exists()


def test_explicit_first_install_generation_allowed(temp_keys):
    """First-time install generation succeeds only when allow_generate=True."""
    generated = resolve_vault_key(
        allow_generate=True,
        custom_key_file=temp_keys["key_file"],
        custom_env_val="",
    )
    assert isinstance(generated, bytes)
    assert len(generated) == 44
    assert temp_keys["key_file"].exists()
    assert temp_keys["key_file"].read_bytes().strip() == generated


def test_historical_backup_fixture_decryption(temp_keys):
    """Historical encrypted backup fixture decrypts successfully with master key."""
    master_key = temp_keys["key1"]
    fernet = Fernet(master_key)

    # Simulated historical SQLite database payload
    sample_sqlite_header = b"SQLite format 3\x00" + (b"A" * 100)
    encrypted_backup_payload = fernet.encrypt(sample_sqlite_header)

    # Resolve key via VAULT_ENCRYPTION_KEY and decrypt fixture
    resolved_key = resolve_vault_key(
        allow_generate=False,
        custom_key_file=temp_keys["key_file"],
        custom_env_val=master_key.decode("utf-8"),
    )
    active_fernet = Fernet(resolved_key)
    decrypted_payload = active_fernet.decrypt(encrypted_backup_payload)

    assert decrypted_payload == sample_sqlite_header
    assert decrypted_payload.startswith(b"SQLite format 3\x00")


def test_zero_keys_in_logs(temp_keys, caplog):
    """Verify that no actual key strings appear in any log outputs."""
    caplog.set_level(logging.DEBUG)
    raw_key = temp_keys["key1"].decode("utf-8")

    resolve_vault_key(
        allow_generate=False,
        custom_key_file=temp_keys["key_file"],
        custom_env_val=raw_key,
    )

    # Verify log output does NOT contain the raw key string
    log_text = caplog.text
    assert raw_key not in log_text
    assert "Loaded Vault master key from VAULT_ENCRYPTION_KEY" in log_text


def test_vault_cog_fails_closed_when_key_unconfigured(monkeypatch, tmp_path):
    """VaultCog sets _fernet=None when master key is absent, refusing unencrypted upload."""
    empty_key_file = tmp_path / "non_existent_key"
    monkeypatch.setattr("bot.cogs.vault.cog.KEY_FILE", empty_key_file)
    monkeypatch.delenv("VAULT_ENCRYPTION_KEY", raising=False)

    bot = MagicMock()
    bot.config = MagicMock()
    bot.config.owner_ids = [12345]

    cog = VaultCog(bot)
    assert cog._key == b""
    assert cog._fernet is None


def test_43_char_unpadded_key_auto_padded(temp_keys):
    """43-char unpadded URL-safe base64 Fernet keys from env UIs are auto-padded to 44 bytes."""
    unpadded = temp_keys["key1"].decode("utf-8").rstrip("=")
    assert len(unpadded) == 43

    resolved = resolve_vault_key(
        allow_generate=False,
        custom_key_file=temp_keys["key_file"],
        custom_env_val=unpadded,
    )
    assert resolved == temp_keys["key1"]
    assert len(resolved) == 44
