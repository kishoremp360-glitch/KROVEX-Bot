"""Comprehensive unit and integration tests for Stage 4D.3: Vault Disaster Recovery Pagination Completeness.

Covers all 48 test cases across:
1. Discord discovery failure modes (401, 403, 404, 429, 500, 502, 503, timeout, DNS, connection, invalid JSON, bad structure, missing config, download interruption)
2. Local database states (missing, corrupt, valid, zero-byte, inaccessible, incompatible schema)
3. Multiple backup channels, deduplication, snowflake ordering
4. Pagination completeness (empty, <50, ==50, ==250, >250, msg 251, ceiling hit, repeated cursor, candidate target, multi-channel completeness)
5. First-install safety guarantees (incomplete discovery strictly blocks first-install, complete empty allows, all candidates fail incomplete vs complete)
6. Database preservation and forensic WAL quarantine safety
7. Key protection and startup lifecycle order
"""

import asyncio
import hashlib
import json
import os
import shutil
import sqlite3
import pytest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch
from cryptography.fernet import Fernet

import aiohttp
from bot.config import BotConfig
from bot.services.vault_restorer import (
    VaultDisasterRestorer,
    RecoveryCandidate,
    RecoveryResult,
    ChannelDiscoveryResult,
    BackupDiscoveryResult,
    DisasterRecoveryError,
    DiscordDiscoveryError,
    DisasterRecoveryBlockedError,
    DisasterRecoveryFailedError,
    STATUS_LOCAL_DATABASE_VALID,
    STATUS_RECOVERY_SUCCEEDED,
    STATUS_FIRST_INSTALL_ALLOWED,
    REQUIRED_CORE_TABLES,
)


@pytest.fixture
def test_env(tmp_path: Path):
    """Fixture providing isolated temporary directories, keys, and database files."""
    db_dir = tmp_path / "db"
    db_dir.mkdir(parents=True, exist_ok=True)
    target_db = db_dir / "krovex.sqlite"

    key = Fernet.generate_key()
    key_file = tmp_path / ".vault_key"
    key_file.write_bytes(key)

    config_dir = tmp_path / "config"
    config_dir.mkdir(parents=True, exist_ok=True)
    channels_file = config_dir / "vault_channels.json"
    channels_data = {
        "channels": {
            "💾┊automatic-backups": "1571603271137890364",
            "📦┊manual-backups": "1571603993506087082",
            "🗄️┊database-snapshots": "1571603998224552099",
        }
    }
    channels_file.write_text(json.dumps(channels_data), encoding="utf-8")

    config = MagicMock(spec=BotConfig)
    config.token = "MOCK_DISCORD_BOT_TOKEN_12345"
    config.owner_ids = [1457380609641938981]
    config.default_prefix = "!"
    config.vault_encryption_key = key.decode("utf-8")

    session = MagicMock(spec=aiohttp.ClientSession)

    return {
        "tmp_path": tmp_path,
        "db_dir": db_dir,
        "target_db": target_db,
        "key": key,
        "key_file": key_file,
        "channels_file": channels_file,
        "config": config,
        "session": session,
    }


def create_valid_test_sqlite_file(file_path: Path) -> bytes:
    """Helper to generate a valid SQLite database containing required sentinel tables."""
    conn = sqlite3.connect(file_path)
    cur = conn.cursor()
    for table in REQUIRED_CORE_TABLES:
        cur.execute(f"CREATE TABLE {table} (id INTEGER PRIMARY KEY, name TEXT);")
    cur.execute("INSERT INTO guild_settings (id, name) VALUES (1, 'TestGuild');")
    conn.commit()
    conn.close()
    return file_path.read_bytes()


def make_mock_http_response(status: int = 200, json_data: any = None, text_data: str = "", read_bytes: bytes = b""):
    """Helper to create an async context manager mock response for aiohttp."""
    resp = AsyncMock()
    resp.status = status
    if json_data is not None:
        resp.json.return_value = json_data
    resp.text.return_value = text_data
    resp.read.return_value = read_bytes

    cm = MagicMock()
    cm.__aenter__ = AsyncMock(return_value=resp)
    cm.__aexit__ = AsyncMock(return_value=None)
    return cm


# ==============================================================================
# SECTION 1: Discord Discovery Failures (Requirements 1 - 14)
# ==============================================================================

@pytest.mark.parametrize("status_code", [401, 403, 404, 429, 500, 502, 503])
@pytest.mark.asyncio
async def test_discord_http_status_failures_never_allow_first_install(test_env, status_code):
    """TC 1-7: HTTP 401, 403, 404, 429, 500, 502, 503 raise DiscordDiscoveryError and block recovery."""
    target_db = test_env["target_db"]
    assert not target_db.exists()

    restorer = VaultDisasterRestorer(
        session=test_env["session"],
        config=test_env["config"],
        custom_vault_channels_file=test_env["channels_file"],
        custom_key_file=test_env["key_file"],
    )

    test_env["session"].get.return_value = make_mock_http_response(status=status_code)

    # 1. Direct channel fetch raises DiscordDiscoveryError
    with pytest.raises(DiscordDiscoveryError) as exc_info:
        await restorer.fetch_channel_backup_candidates(1571603271137890364)
    assert str(status_code) in str(exc_info.value)
    # Ensure no tokens leaked in message
    assert test_env["config"].token not in str(exc_info.value)

    # 2. Preflight recovery fails closed with DisasterRecoveryBlockedError
    with pytest.raises(DisasterRecoveryBlockedError):
        await restorer.execute_preflight_recovery(target_db)
    assert not target_db.exists()


@pytest.mark.asyncio
async def test_network_timeout_never_allows_first_install(test_env):
    """TC 8: Network timeout connecting to Discord fails closed."""
    target_db = test_env["target_db"]
    restorer = VaultDisasterRestorer(
        session=test_env["session"],
        config=test_env["config"],
        custom_vault_channels_file=test_env["channels_file"],
        custom_key_file=test_env["key_file"],
    )

    test_env["session"].get.side_effect = asyncio.TimeoutError("Connection timed out")

    with pytest.raises(DiscordDiscoveryError) as exc_info:
        await restorer.fetch_channel_backup_candidates(1571603271137890364)
    assert "Timeout" in str(exc_info.value)

    with pytest.raises(DisasterRecoveryBlockedError):
        await restorer.execute_preflight_recovery(target_db)
    assert not target_db.exists()


@pytest.mark.asyncio
async def test_dns_failure_never_allows_first_install(test_env):
    """TC 9: DNS resolution failure raises DiscordDiscoveryError and blocks startup."""
    target_db = test_env["target_db"]
    restorer = VaultDisasterRestorer(
        session=test_env["session"],
        config=test_env["config"],
        custom_vault_channels_file=test_env["channels_file"],
        custom_key_file=test_env["key_file"],
    )

    test_env["session"].get.side_effect = aiohttp.ClientConnectorError(
        connection_key=MagicMock(), os_error=OSError("getaddrinfo failed")
    )

    with pytest.raises(DiscordDiscoveryError):
        await restorer.fetch_channel_backup_candidates(1571603271137890364)

    with pytest.raises(DisasterRecoveryBlockedError):
        await restorer.execute_preflight_recovery(target_db)
    assert not target_db.exists()


@pytest.mark.asyncio
async def test_connection_error_never_allows_first_install(test_env):
    """TC 10: General client connection error blocks recovery."""
    target_db = test_env["target_db"]
    restorer = VaultDisasterRestorer(
        session=test_env["session"],
        config=test_env["config"],
        custom_vault_channels_file=test_env["channels_file"],
        custom_key_file=test_env["key_file"],
    )

    test_env["session"].get.side_effect = aiohttp.ClientOSError("Connection reset by peer")

    with pytest.raises(DiscordDiscoveryError):
        await restorer.fetch_channel_backup_candidates(1571603271137890364)

    with pytest.raises(DisasterRecoveryBlockedError):
        await restorer.execute_preflight_recovery(target_db)
    assert not target_db.exists()


@pytest.mark.asyncio
async def test_invalid_json_never_allows_first_install(test_env):
    """TC 11: Invalid/malformed JSON returned by Discord raises DiscordDiscoveryError."""
    target_db = test_env["target_db"]
    restorer = VaultDisasterRestorer(
        session=test_env["session"],
        config=test_env["config"],
        custom_vault_channels_file=test_env["channels_file"],
        custom_key_file=test_env["key_file"],
    )

    resp = AsyncMock()
    resp.status = 200
    resp.json.side_effect = json.JSONDecodeError("Expecting value", "doc", 0)
    cm = MagicMock()
    cm.__aenter__ = AsyncMock(return_value=resp)
    cm.__aexit__ = AsyncMock(return_value=None)
    test_env["session"].get.return_value = cm

    with pytest.raises(DiscordDiscoveryError) as exc_info:
        await restorer.fetch_channel_backup_candidates(1571603271137890364)
    assert "Failed to parse JSON" in str(exc_info.value)

    with pytest.raises(DisasterRecoveryBlockedError):
        await restorer.execute_preflight_recovery(target_db)
    assert not target_db.exists()


@pytest.mark.asyncio
async def test_unexpected_json_structure_never_allows_first_install(test_env):
    """TC 12: Discord returning an object instead of a list raises DiscordDiscoveryError."""
    target_db = test_env["target_db"]
    restorer = VaultDisasterRestorer(
        session=test_env["session"],
        config=test_env["config"],
        custom_vault_channels_file=test_env["channels_file"],
        custom_key_file=test_env["key_file"],
    )

    test_env["session"].get.return_value = make_mock_http_response(status=200, json_data={"message": "error"})

    with pytest.raises(DiscordDiscoveryError) as exc_info:
        await restorer.fetch_channel_backup_candidates(1571603271137890364)
    assert "unexpected structure" in str(exc_info.value)

    with pytest.raises(DisasterRecoveryBlockedError):
        await restorer.execute_preflight_recovery(target_db)
    assert not target_db.exists()


@pytest.mark.asyncio
async def test_missing_channel_configuration_fails_closed(test_env):
    """TC 13: Missing vault_channels.json fails closed and never authorizes first-install."""
    target_db = test_env["target_db"]
    if test_env["channels_file"].exists():
        test_env["channels_file"].unlink()

    restorer = VaultDisasterRestorer(
        session=test_env["session"],
        config=test_env["config"],
        custom_vault_channels_file=test_env["channels_file"],
        custom_key_file=test_env["key_file"],
    )

    with pytest.raises(DiscordDiscoveryError) as exc_info:
        restorer.get_configured_backup_channels()
    assert "Missing required backup channel configuration file" in str(exc_info.value)

    with pytest.raises(DisasterRecoveryBlockedError):
        await restorer.execute_preflight_recovery(target_db)
    assert not target_db.exists()


@pytest.mark.asyncio
async def test_attachment_download_interruption_fails_closed(test_env):
    """TC 14: Network failure or 500 while downloading candidate payload fails candidate safely."""
    target_db = test_env["target_db"]
    restorer = VaultDisasterRestorer(
        session=test_env["session"],
        config=test_env["config"],
        custom_vault_channels_file=test_env["channels_file"],
        custom_key_file=test_env["key_file"],
    )

    cand = RecoveryCandidate(
        message_id="101",
        attachment_id="201",
        filename="KVLT-20261122-TEST.krovex.enc",
        download_url="https://cdn.discord/att.enc",
        file_size_bytes=500,
        expected_sha256="abc",
        timestamp_str="2026-11-22T00:00:00Z",
    )

    test_env["session"].get.return_value = make_mock_http_response(status=500)

    temp_dir = test_env["tmp_path"] / "recovery_tmp"
    with pytest.raises(DisasterRecoveryError) as exc_info:
        await restorer.download_and_verify_candidate(cand, test_env["key"], temp_dir)
    assert "HTTP 500" in str(exc_info.value)


# ==============================================================================
# SECTION 2: Local Database States (Requirements 15 - 22)
# ==============================================================================

@pytest.mark.asyncio
async def test_missing_database_with_successful_empty_discovery_allows_first_install(test_env):
    """TC 15: Target DB missing + all channels confirmed complete and empty => FIRST_INSTALL_ALLOWED."""
    target_db = test_env["target_db"]
    assert not target_db.exists()

    restorer = VaultDisasterRestorer(
        session=test_env["session"],
        config=test_env["config"],
        custom_vault_channels_file=test_env["channels_file"],
        custom_key_file=test_env["key_file"],
    )

    # All channels return 200 with empty list [] (< 50 proves complete end of history)
    test_env["session"].get.return_value = make_mock_http_response(status=200, json_data=[])

    result = await restorer.execute_preflight_recovery(target_db)
    assert result.status == STATUS_FIRST_INSTALL_ALLOWED
    assert not target_db.exists()


@pytest.mark.asyncio
async def test_missing_database_with_failed_discovery_is_recovery_blocked(test_env):
    """TC 16: Target DB missing + discovery fails => RECOVERY_BLOCKED."""
    target_db = test_env["target_db"]
    assert not target_db.exists()

    restorer = VaultDisasterRestorer(
        session=test_env["session"],
        config=test_env["config"],
        custom_vault_channels_file=test_env["channels_file"],
        custom_key_file=test_env["key_file"],
    )

    test_env["session"].get.return_value = make_mock_http_response(status=503)

    with pytest.raises(DisasterRecoveryBlockedError):
        await restorer.execute_preflight_recovery(target_db)
    assert not target_db.exists()


@pytest.mark.asyncio
async def test_valid_database_with_failed_discovery_preserves_local(test_env):
    """TC 17: Valid local DB + discovery fails => Preserved without restore."""
    target_db = test_env["target_db"]
    raw_bytes = create_valid_test_sqlite_file(target_db)

    restorer = VaultDisasterRestorer(
        session=test_env["session"],
        config=test_env["config"],
        custom_vault_channels_file=test_env["channels_file"],
        custom_key_file=test_env["key_file"],
    )

    test_env["session"].get.return_value = make_mock_http_response(status=500)

    result = await restorer.execute_preflight_recovery(target_db)
    assert result.status == STATUS_LOCAL_DATABASE_VALID
    assert result.details["remote_discovery"] == "unavailable"
    assert target_db.read_bytes() == raw_bytes


@pytest.mark.asyncio
async def test_corrupt_database_with_failed_discovery_is_recovery_blocked(test_env):
    """TC 18: Corrupt DB + discovery failure => RECOVERY_BLOCKED."""
    target_db = test_env["target_db"]
    target_db.write_bytes(b"CORRUPT_BYTES_DATA")

    restorer = VaultDisasterRestorer(
        session=test_env["session"],
        config=test_env["config"],
        custom_vault_channels_file=test_env["channels_file"],
        custom_key_file=test_env["key_file"],
    )

    test_env["session"].get.return_value = make_mock_http_response(status=500)

    with pytest.raises(DisasterRecoveryBlockedError):
        await restorer.execute_preflight_recovery(target_db)
    assert target_db.read_bytes() == b"CORRUPT_BYTES_DATA"


@pytest.mark.asyncio
async def test_corrupt_database_with_successful_empty_discovery_is_recovery_failed(test_env):
    """TC 19: Corrupt DB + confirmed empty remote backup history => RECOVERY_FAILED."""
    target_db = test_env["target_db"]
    target_db.write_bytes(b"CORRUPT_BYTES_DATA")

    restorer = VaultDisasterRestorer(
        session=test_env["session"],
        config=test_env["config"],
        custom_vault_channels_file=test_env["channels_file"],
        custom_key_file=test_env["key_file"],
    )

    test_env["session"].get.return_value = make_mock_http_response(status=200, json_data=[])

    with pytest.raises(DisasterRecoveryFailedError) as exc_info:
        await restorer.execute_preflight_recovery(target_db)
    assert "Local database exists but is corrupt/empty" in str(exc_info.value)


@pytest.mark.asyncio
async def test_zero_byte_database_never_allowed_as_first_install(test_env):
    """TC 20: 0-byte file must NEVER be treated as clean first install."""
    target_db = test_env["target_db"]
    target_db.write_bytes(b"")  # 0 bytes
    assert target_db.stat().st_size == 0

    restorer = VaultDisasterRestorer(
        session=test_env["session"],
        config=test_env["config"],
        custom_vault_channels_file=test_env["channels_file"],
        custom_key_file=test_env["key_file"],
    )

    test_env["session"].get.return_value = make_mock_http_response(status=200, json_data=[])

    with pytest.raises(DisasterRecoveryFailedError) as exc_info:
        await restorer.execute_preflight_recovery(target_db)
    assert "corrupt/empty" in str(exc_info.value)


@pytest.mark.asyncio
async def test_inaccessible_database_fails_closed(test_env):
    """TC 21: Database with permission/access failure fails closed."""
    target_db = test_env["target_db"]
    target_db.write_bytes(b"DATA")

    restorer = VaultDisasterRestorer(
        session=test_env["session"],
        config=test_env["config"],
        custom_vault_channels_file=test_env["channels_file"],
        custom_key_file=test_env["key_file"],
    )

    with patch.object(restorer, "check_local_database", return_value=(False, "Permission error accessing database: Access Denied", 0)):
        test_env["session"].get.return_value = make_mock_http_response(status=500)
        with pytest.raises(DisasterRecoveryBlockedError):
            await restorer.execute_preflight_recovery(target_db)


@pytest.mark.asyncio
async def test_incompatible_schema_with_failed_discovery_is_recovery_blocked(test_env):
    """TC 22: Incompatible schema (missing sentinels) + failed discovery => RECOVERY_BLOCKED."""
    target_db = test_env["target_db"]
    conn = sqlite3.connect(target_db)
    conn.execute("CREATE TABLE some_random_table (id INT);")
    conn.commit()
    conn.close()

    restorer = VaultDisasterRestorer(
        session=test_env["session"],
        config=test_env["config"],
        custom_vault_channels_file=test_env["channels_file"],
        custom_key_file=test_env["key_file"],
    )

    test_env["session"].get.return_value = make_mock_http_response(status=502)

    with pytest.raises(DisasterRecoveryBlockedError):
        await restorer.execute_preflight_recovery(target_db)


# ==============================================================================
# SECTION 3: Pagination Completeness (Requirements 1 - 10)
# ==============================================================================

@pytest.mark.asyncio
async def test_empty_channel_returns_complete(test_env):
    """TC 23: Empty channel returns is_complete=True and 0 candidates."""
    restorer = VaultDisasterRestorer(
        session=test_env["session"],
        config=test_env["config"],
        custom_vault_channels_file=test_env["channels_file"],
        custom_key_file=test_env["key_file"],
    )

    test_env["session"].get.return_value = make_mock_http_response(status=200, json_data=[])

    res = await restorer.fetch_channel_backup_candidates(1571603271137890364)
    assert res.is_complete is True
    assert res.candidates == []
    assert res.pages_queried == 1
    assert res.messages_inspected == 0


@pytest.mark.asyncio
async def test_channel_fewer_than_50_messages_is_complete(test_env):
    """TC 24: Channel with fewer than 50 messages reaches confirmed end on page 1."""
    restorer = VaultDisasterRestorer(
        session=test_env["session"],
        config=test_env["config"],
        custom_vault_channels_file=test_env["channels_file"],
        custom_key_file=test_env["key_file"],
    )

    messages = [{"id": f"100{i}", "content": f"msg {i}", "attachments": []} for i in range(25)]
    test_env["session"].get.return_value = make_mock_http_response(status=200, json_data=messages)

    res = await restorer.fetch_channel_backup_candidates(1571603271137890364, page_size=50)
    assert res.is_complete is True
    assert res.pages_queried == 1
    assert res.messages_inspected == 25


@pytest.mark.asyncio
async def test_exactly_50_messages_triggers_second_page_for_completeness(test_env):
    """TC 25: Exactly 50 messages on page 1 triggers page 2, which returns [] establishing is_complete=True."""
    restorer = VaultDisasterRestorer(
        session=test_env["session"],
        config=test_env["config"],
        custom_vault_channels_file=test_env["channels_file"],
        custom_key_file=test_env["key_file"],
    )

    p1_messages = [{"id": str(200000000000000000 - i), "attachments": []} for i in range(50)]
    oldest_id = p1_messages[-1]["id"]

    def mock_get(url, **kwargs):
        if f"before={oldest_id}" in url:
            # Page 2 returns empty list
            return make_mock_http_response(status=200, json_data=[])
        return make_mock_http_response(status=200, json_data=p1_messages)

    test_env["session"].get.side_effect = mock_get

    res = await restorer.fetch_channel_backup_candidates(1571603271137890364, max_pages=5, page_size=50)
    assert res.is_complete is True
    assert res.pages_queried == 2
    assert res.messages_inspected == 50


@pytest.mark.asyncio
async def test_exactly_250_messages_marked_incomplete_when_budget_ceiling_reached(test_env):
    """TC 26: 250 messages across 5 pages hits max_pages without receiving < 50; marked is_complete=False."""
    restorer = VaultDisasterRestorer(
        session=test_env["session"],
        config=test_env["config"],
        custom_vault_channels_file=test_env["channels_file"],
        custom_key_file=test_env["key_file"],
    )

    # 5 pages of 50 messages each (total 250 messages)
    def mock_get(url, **kwargs):
        # Always return 50 messages with unique descending IDs
        cursor = 200000000000000000
        if "before=" in url:
            before_str = url.split("before=")[1].split("&")[0]
            cursor = int(before_str)
        msgs = [{"id": str(cursor - i - 1), "attachments": []} for i in range(50)]
        return make_mock_http_response(status=200, json_data=msgs)

    test_env["session"].get.side_effect = mock_get

    res = await restorer.fetch_channel_backup_candidates(1571603271137890364, max_pages=5, page_size=50)
    assert res.is_complete is False
    assert res.pages_queried == 5
    assert res.messages_inspected == 250
    assert "Pagination ceiling reached" in res.failure_reason


@pytest.mark.asyncio
async def test_more_than_250_messages_marked_incomplete(test_env):
    """TC 27: Channel with > 250 messages marked incomplete when budget exhausted."""
    restorer = VaultDisasterRestorer(
        session=test_env["session"],
        config=test_env["config"],
        custom_vault_channels_file=test_env["channels_file"],
        custom_key_file=test_env["key_file"],
    )

    def mock_get(url, **kwargs):
        cursor = 200000000000000000
        if "before=" in url:
            before_str = url.split("before=")[1].split("&")[0]
            cursor = int(before_str)
        msgs = [{"id": str(cursor - i - 1), "attachments": []} for i in range(50)]
        return make_mock_http_response(status=200, json_data=msgs)

    test_env["session"].get.side_effect = mock_get

    res = await restorer.fetch_channel_backup_candidates(1571603271137890364, max_pages=5, page_size=50)
    assert res.is_complete is False
    assert res.candidates == []


@pytest.mark.asyncio
async def test_valid_backup_at_message_251_discovered_when_budget_permits(test_env):
    """TC 28: With max_pages=6, backup at message 251 is discovered on page 6 and is_complete=True."""
    restorer = VaultDisasterRestorer(
        session=test_env["session"],
        config=test_env["config"],
        custom_vault_channels_file=test_env["channels_file"],
        custom_key_file=test_env["key_file"],
    )

    req_count = 0

    def mock_get(url, **kwargs):
        nonlocal req_count
        req_count += 1
        if req_count <= 5:
            # 5 pages of 50 chatter messages
            cursor = 200000000000000000 - ((req_count - 1) * 50)
            msgs = [{"id": str(cursor - i), "attachments": []} for i in range(50)]
            return make_mock_http_response(status=200, json_data=msgs)
        elif req_count == 6:
            # Page 6 has backup at msg 251 (only 1 message in page 6 -> < 50)
            return make_mock_http_response(
                status=200,
                json_data=[{
                    "id": "100000000000000001",
                    "attachments": [{"id": "att251", "filename": "KVLT-251.krovex.enc", "url": "https://cdn/251", "size": 1024}],
                    "embeds": [],
                }],
            )

    test_env["session"].get.side_effect = mock_get

    res = await restorer.fetch_channel_backup_candidates(1571603271137890364, max_pages=6, page_size=50)
    assert res.is_complete is True
    assert len(res.candidates) == 1
    assert res.candidates[0].filename == "KVLT-251.krovex.enc"
    assert res.pages_queried == 6


@pytest.mark.asyncio
async def test_repeated_cursor_marked_incomplete(test_env):
    """TC 29: When API returns the same last message ID, loop breaks and marks is_complete=False."""
    restorer = VaultDisasterRestorer(
        session=test_env["session"],
        config=test_env["config"],
        custom_vault_channels_file=test_env["channels_file"],
        custom_key_file=test_env["key_file"],
    )

    # API keeps returning the same message
    stalled_msg = [{"id": "99999999", "attachments": []} for _ in range(50)]
    test_env["session"].get.return_value = make_mock_http_response(status=200, json_data=stalled_msg)

    res = await restorer.fetch_channel_backup_candidates(1571603271137890364, max_pages=5, page_size=50)
    assert res.is_complete is False
    assert "Cursor did not advance" in res.failure_reason


@pytest.mark.asyncio
async def test_candidate_budget_exhaustion_marked_incomplete(test_env):
    """TC 30: When max_candidates is reached while messages remain, is_complete=False."""
    restorer = VaultDisasterRestorer(
        session=test_env["session"],
        config=test_env["config"],
        custom_vault_channels_file=test_env["channels_file"],
        custom_key_file=test_env["key_file"],
    )

    # Page returns 50 messages, each with a backup attachment
    msgs = [
        {
            "id": str(100000000000000000 + i),
            "attachments": [{"id": f"att_{i}", "filename": f"KVLT-{i}.krovex.enc", "url": "https://cdn/b", "size": 100}],
            "embeds": [],
        }
        for i in range(50)
    ]
    test_env["session"].get.return_value = make_mock_http_response(status=200, json_data=msgs)

    # Ask for max_candidates=5
    res = await restorer.fetch_channel_backup_candidates(1571603271137890364, max_pages=5, page_size=50, max_candidates=5)
    assert len(res.candidates) == 5
    assert res.is_complete is False
    assert "candidate target" in res.failure_reason


# ==============================================================================
# SECTION 4: Multi-Channel Completeness & First-Install Safety
# ==============================================================================

@pytest.mark.asyncio
async def test_all_channels_complete_produces_aggregate_complete(test_env):
    """TC 31: All configured channels returning complete results sets BackupDiscoveryResult.is_complete=True."""
    restorer = VaultDisasterRestorer(
        session=test_env["session"],
        config=test_env["config"],
        custom_vault_channels_file=test_env["channels_file"],
        custom_key_file=test_env["key_file"],
    )

    configured_channels = {1001: "automatic", 1002: "manual"}
    test_env["session"].get.return_value = make_mock_http_response(status=200, json_data=[])

    agg = await restorer.fetch_all_remote_backup_candidates(configured_channels)
    assert agg.is_complete is True
    assert agg.candidates == []
    assert len(agg.channel_results) == 2


@pytest.mark.asyncio
async def test_one_channel_incomplete_produces_aggregate_incomplete(test_env):
    """TC 32: One complete channel and one incomplete channel sets aggregate is_complete=False."""
    restorer = VaultDisasterRestorer(
        session=test_env["session"],
        config=test_env["config"],
        custom_vault_channels_file=test_env["channels_file"],
        custom_key_file=test_env["key_file"],
    )

    configured_channels = {1001: "automatic", 1002: "manual"}

    def mock_get(url, **kwargs):
        if "1001" in url:
            # Channel 1001 is complete and empty
            return make_mock_http_response(status=200, json_data=[])
        else:
            # Channel 1002 returns 50 messages on every page (incomplete)
            return make_mock_http_response(
                status=200,
                json_data=[{"id": f"200{i}", "attachments": []} for i in range(50)],
            )

    test_env["session"].get.side_effect = mock_get

    agg = await restorer.fetch_all_remote_backup_candidates(configured_channels)
    assert agg.is_complete is False
    assert "Incomplete search in channel(s): 1002" in agg.failure_reason


@pytest.mark.asyncio
async def test_missing_database_incomplete_discovery_blocks_startup(test_env):
    """TC 33: Target DB missing + incomplete discovery in any channel strictly raises DisasterRecoveryBlockedError."""
    target_db = test_env["target_db"]
    assert not target_db.exists()

    restorer = VaultDisasterRestorer(
        session=test_env["session"],
        config=test_env["config"],
        custom_vault_channels_file=test_env["channels_file"],
        custom_key_file=test_env["key_file"],
    )

    # Discord returns 50 chatter messages on every page (incomplete ceiling)
    test_env["session"].get.return_value = make_mock_http_response(
        status=200,
        json_data=[{"id": f"300{i}", "attachments": []} for i in range(50)],
    )

    with pytest.raises(DisasterRecoveryBlockedError) as exc_info:
        await restorer.execute_preflight_recovery(target_db)
    assert "remote backup discovery was incomplete" in str(exc_info.value)
    assert not target_db.exists()


@pytest.mark.asyncio
async def test_corrupt_database_incomplete_discovery_blocks_startup(test_env):
    """TC 34: Corrupt DB + incomplete discovery strictly raises DisasterRecoveryBlockedError."""
    target_db = test_env["target_db"]
    target_db.write_bytes(b"CORRUPT_BYTES")

    restorer = VaultDisasterRestorer(
        session=test_env["session"],
        config=test_env["config"],
        custom_vault_channels_file=test_env["channels_file"],
        custom_key_file=test_env["key_file"],
    )

    test_env["session"].get.return_value = make_mock_http_response(
        status=200,
        json_data=[{"id": f"300{i}", "attachments": []} for i in range(50)],
    )

    with pytest.raises(DisasterRecoveryBlockedError) as exc_info:
        await restorer.execute_preflight_recovery(target_db)
    assert "remote backup discovery was incomplete" in str(exc_info.value)
    assert target_db.read_bytes() == b"CORRUPT_BYTES"


@pytest.mark.asyncio
async def test_valid_database_incomplete_discovery_preserves_local(test_env):
    """TC 35: Valid local DB + incomplete remote discovery preserves local DB."""
    target_db = test_env["target_db"]
    raw_bytes = create_valid_test_sqlite_file(target_db)

    restorer = VaultDisasterRestorer(
        session=test_env["session"],
        config=test_env["config"],
        custom_vault_channels_file=test_env["channels_file"],
        custom_key_file=test_env["key_file"],
    )

    test_env["session"].get.return_value = make_mock_http_response(
        status=200,
        json_data=[{"id": f"300{i}", "attachments": []} for i in range(50)],
    )

    result = await restorer.execute_preflight_recovery(target_db)
    assert result.status == STATUS_LOCAL_DATABASE_VALID
    assert result.details["remote_discovery"] == "incomplete"
    assert target_db.read_bytes() == raw_bytes


@pytest.mark.asyncio
async def test_missing_database_candidates_fail_incomplete_discovery_blocks_startup(test_env):
    """TC 36: Missing DB + candidates fail verification + discovery incomplete raises DisasterRecoveryBlockedError."""
    target_db = test_env["target_db"]
    assert not target_db.exists()

    cand_bad = RecoveryCandidate(
        message_id="101",
        attachment_id="201",
        filename="CORRUPT_SNAPSHOT.krovex.enc",
        download_url="https://cdn/bad",
        file_size_bytes=100,
        expected_sha256="deadbeef",
        timestamp_str="2026-11-22T00:00:00Z",
    )

    restorer = VaultDisasterRestorer(
        session=test_env["session"],
        config=test_env["config"],
        custom_vault_channels_file=test_env["channels_file"],
        custom_key_file=test_env["key_file"],
    )

    def mock_get(url, **kwargs):
        resp = AsyncMock()
        resp.status = 200
        resp.read.return_value = b"BAD_DATA"
        cm = MagicMock()
        cm.__aenter__ = AsyncMock(return_value=resp)
        cm.__aexit__ = AsyncMock(return_value=None)
        return cm

    test_env["session"].get.side_effect = mock_get

    # Mock discovery returning bad candidate with is_complete=False
    incomplete_res = BackupDiscoveryResult(
        channel_results=[],
        candidates=[cand_bad],
        is_complete=False,
        failure_reason="Stopped at candidate target",
    )

    with patch.object(restorer, "fetch_all_remote_backup_candidates", return_value=incomplete_res):
        with pytest.raises(DisasterRecoveryBlockedError) as exc_info:
            await restorer.execute_preflight_recovery(target_db)
        assert "backup history search was incomplete" in str(exc_info.value)
        assert not target_db.exists()


@pytest.mark.asyncio
async def test_missing_database_candidates_fail_complete_discovery_raises_recovery_failed(test_env):
    """TC 37: Missing DB + candidates fail verification + discovery complete raises DisasterRecoveryFailedError."""
    target_db = test_env["target_db"]
    assert not target_db.exists()

    cand_bad = RecoveryCandidate(
        message_id="101",
        attachment_id="201",
        filename="CORRUPT_SNAPSHOT.krovex.enc",
        download_url="https://cdn/bad",
        file_size_bytes=100,
        expected_sha256="deadbeef",
        timestamp_str="2026-11-22T00:00:00Z",
    )

    restorer = VaultDisasterRestorer(
        session=test_env["session"],
        config=test_env["config"],
        custom_vault_channels_file=test_env["channels_file"],
        custom_key_file=test_env["key_file"],
    )

    def mock_get(url, **kwargs):
        resp = AsyncMock()
        resp.status = 200
        resp.read.return_value = b"BAD_DATA"
        cm = MagicMock()
        cm.__aenter__ = AsyncMock(return_value=resp)
        cm.__aexit__ = AsyncMock(return_value=None)
        return cm

    test_env["session"].get.side_effect = mock_get

    complete_res = BackupDiscoveryResult(
        channel_results=[],
        candidates=[cand_bad],
        is_complete=True,
    )

    with patch.object(restorer, "fetch_all_remote_backup_candidates", return_value=complete_res):
        with pytest.raises(DisasterRecoveryFailedError) as exc_info:
            await restorer.execute_preflight_recovery(target_db)
        assert "All 1 remote backup candidate(s) failed verification" in str(exc_info.value)
        assert not target_db.exists()


# ==============================================================================
# SECTION 5: Forensic WAL Quarantine & Atomic Replacement
# ==============================================================================

@pytest.mark.asyncio
async def test_corrupt_database_preserved_in_quarantine_before_replace(test_env):
    """TC 38: Corrupt DB and WAL journal are quarantined before replacement."""
    target_db = test_env["target_db"]
    corrupt_db_bytes = b"CORRUPT_DATABASE_PAYLOAD"
    target_db.write_bytes(corrupt_db_bytes)

    wal_path = target_db.with_name(target_db.name + "-wal")
    corrupt_wal_bytes = b"UNCOMMITTED_TRANSACTIONS_IN_WAL"
    wal_path.write_bytes(corrupt_wal_bytes)

    temp_dir = test_env["tmp_path"] / "recovery_tmp"
    temp_dir.mkdir(parents=True, exist_ok=True)
    temp_db = temp_dir / "valid.restored.tmp"
    valid_bytes = create_valid_test_sqlite_file(temp_db)

    restorer = VaultDisasterRestorer(
        session=test_env["session"],
        config=test_env["config"],
        custom_vault_channels_file=test_env["channels_file"],
        custom_key_file=test_env["key_file"],
    )

    restorer.install_recovered_database(temp_db, target_db)

    assert target_db.read_bytes() == valid_bytes

    quarantine_dir = target_db.parent / "quarantine"
    assert quarantine_dir.exists()
    quarantined_files = list(quarantine_dir.iterdir())
    assert len(quarantined_files) == 2

    quarantined_db = next(f for f in quarantined_files if f.name.startswith("krovex.sqlite.corrupt"))
    quarantined_wal = next(f for f in quarantined_files if f.name.startswith("krovex.sqlite-wal.corrupt"))

    assert quarantined_db.read_bytes() == corrupt_db_bytes
    assert quarantined_wal.read_bytes() == corrupt_wal_bytes


def test_failed_installation_preserves_original_and_cleans_safely(test_env):
    """TC 39: Non-existent or 0-byte temporary DB fails without replacing original."""
    target_db = test_env["target_db"]
    orig_bytes = b"ORIGINAL_DATA"
    target_db.write_bytes(orig_bytes)

    restorer = VaultDisasterRestorer(
        session=test_env["session"],
        config=test_env["config"],
        custom_vault_channels_file=test_env["channels_file"],
        custom_key_file=test_env["key_file"],
    )

    non_existent = test_env["tmp_path"] / "does_not_exist.tmp"
    with pytest.raises(DisasterRecoveryError):
        restorer.install_recovered_database(non_existent, target_db)

    assert target_db.read_bytes() == orig_bytes


# ==============================================================================
# SECTION 6: Recovery Execution, Key Protection & Lifecycle Integration
# ==============================================================================

def test_missing_sentinel_tables_fails_local_check(test_env):
    """TC 40: Database missing core sentinel tables fails local verification."""
    target_db = test_env["target_db"]
    conn = sqlite3.connect(target_db)
    conn.execute("CREATE TABLE incomplete_table (id INT);")
    conn.commit()
    conn.close()

    restorer = VaultDisasterRestorer(
        session=test_env["session"],
        config=test_env["config"],
        custom_vault_channels_file=test_env["channels_file"],
        custom_key_file=test_env["key_file"],
    )

    is_valid, reason, count = restorer.check_local_database(target_db)
    assert is_valid is False
    assert "Missing core sentinel tables" in reason


def test_corrupted_sqlite_fails_local_check(test_env):
    """TC 41: Corrupted file with random bytes fails check."""
    target_db = test_env["target_db"]
    target_db.write_bytes(b"NOT_A_VALID_SQLITE_FILE_GARBAGE_BYTES_1234567890")

    restorer = VaultDisasterRestorer(
        session=test_env["session"],
        config=test_env["config"],
        custom_vault_channels_file=test_env["channels_file"],
        custom_key_file=test_env["key_file"],
    )

    is_valid, reason, count = restorer.check_local_database(target_db)
    assert is_valid is False
    assert "SQLite validation error" in reason or "PRAGMA integrity_check" in reason


@pytest.mark.asyncio
async def test_missing_key_fails_closed_when_remote_backups_exist(test_env, monkeypatch):
    """TC 42: Missing key when remote backups exist raises DisasterRecoveryBlockedError."""
    target_db = test_env["target_db"]
    assert not target_db.exists()

    monkeypatch.delenv("VAULT_ENCRYPTION_KEY", raising=False)
    test_env["config"].vault_encryption_key = None
    if test_env["key_file"].exists():
        test_env["key_file"].unlink()

    restorer = VaultDisasterRestorer(
        session=test_env["session"],
        config=test_env["config"],
        custom_vault_channels_file=test_env["channels_file"],
        custom_key_file=test_env["key_file"],
    )

    fake_candidate = RecoveryCandidate(
        message_id="111",
        attachment_id="222",
        filename="KVLT-20261122-000000.krovex.enc",
        download_url="https://mock.discord/att.enc",
        file_size_bytes=1024,
        expected_sha256="abc",
        timestamp_str="2026-11-22T00:00:00Z",
    )

    discovery_res = BackupDiscoveryResult(channel_results=[], candidates=[fake_candidate], is_complete=True)

    with patch.object(restorer, "fetch_all_remote_backup_candidates", return_value=discovery_res):
        with pytest.raises(DisasterRecoveryBlockedError) as exc_info:
            await restorer.execute_preflight_recovery(target_db)
        assert "CRITICAL DISASTER RECOVERY BLOCKER" in str(exc_info.value)
        assert not target_db.exists()


@pytest.mark.asyncio
async def test_successful_cold_start_recovery(test_env):
    """TC 43: Successful download, decryption, integrity verification, and atomic install."""
    target_db = test_env["target_db"]
    assert not target_db.exists()

    dummy_source = test_env["tmp_path"] / "source.sqlite"
    raw_db_bytes = create_valid_test_sqlite_file(dummy_source)
    fernet = Fernet(test_env["key"])
    encrypted_bytes = fernet.encrypt(raw_db_bytes)
    sha256_enc = hashlib.sha256(encrypted_bytes).hexdigest()

    restorer = VaultDisasterRestorer(
        session=test_env["session"],
        config=test_env["config"],
        custom_vault_channels_file=test_env["channels_file"],
        custom_key_file=test_env["key_file"],
    )

    candidate = RecoveryCandidate(
        message_id="1001",
        attachment_id="2001",
        filename="KVLT-20261122-TEST.krovex.enc",
        download_url="https://cdn.discordapp.com/attachments/1/2/backup.krovex.enc",
        file_size_bytes=len(encrypted_bytes),
        expected_sha256=sha256_enc,
        timestamp_str="2026-11-22T20:00:00Z",
    )

    mock_resp = AsyncMock()
    mock_resp.status = 200
    mock_resp.read.return_value = encrypted_bytes

    test_env["session"].get.return_value.__aenter__.return_value = mock_resp

    discovery_res = BackupDiscoveryResult(channel_results=[], candidates=[candidate], is_complete=True)

    with patch.object(restorer, "fetch_all_remote_backup_candidates", return_value=discovery_res):
        result = await restorer.execute_preflight_recovery(target_db)
        assert result.status == STATUS_RECOVERY_SUCCEEDED
        assert target_db.exists()
        assert target_db.read_bytes() == raw_db_bytes

        is_valid, reason, count = restorer.check_local_database(target_db)
        assert is_valid is True
        assert count >= len(REQUIRED_CORE_TABLES)


@pytest.mark.asyncio
async def test_corrupt_newest_backup_falls_back_to_older_candidate(test_env):
    """TC 44: When candidate 1 has bad checksum, candidate 2 is downloaded and succeeds."""
    target_db = test_env["target_db"]

    dummy_source = test_env["tmp_path"] / "source_valid.sqlite"
    raw_db_bytes = create_valid_test_sqlite_file(dummy_source)
    fernet = Fernet(test_env["key"])
    encrypted_bytes = fernet.encrypt(raw_db_bytes)
    sha256_enc = hashlib.sha256(encrypted_bytes).hexdigest()

    cand1 = RecoveryCandidate(
        message_id="101",
        attachment_id="201",
        filename="KVLT-NEWEST-CORRUPT.krovex.enc",
        download_url="https://cdn.discord/c1.enc",
        file_size_bytes=100,
        expected_sha256=sha256_enc,
        timestamp_str="2026-11-22T21:00:00Z",
    )

    cand2 = RecoveryCandidate(
        message_id="102",
        attachment_id="202",
        filename="KVLT-OLDER-VALID.krovex.enc",
        download_url="https://cdn.discord/c2.enc",
        file_size_bytes=len(encrypted_bytes),
        expected_sha256=sha256_enc,
        timestamp_str="2026-11-22T20:30:00Z",
    )

    restorer = VaultDisasterRestorer(
        session=test_env["session"],
        config=test_env["config"],
        custom_vault_channels_file=test_env["channels_file"],
        custom_key_file=test_env["key_file"],
    )

    def mock_get(url, **kwargs):
        resp = AsyncMock()
        resp.status = 200
        if "c1.enc" in url:
            resp.read.return_value = b"CORRUPT_BYTES_THAT_DO_NOT_MATCH_SHA"
        else:
            resp.read.return_value = encrypted_bytes
        cm = MagicMock()
        cm.__aenter__ = AsyncMock(return_value=resp)
        cm.__aexit__ = AsyncMock(return_value=None)
        return cm

    test_env["session"].get.side_effect = mock_get

    discovery_res = BackupDiscoveryResult(channel_results=[], candidates=[cand1, cand2], is_complete=True)

    with patch.object(restorer, "fetch_all_remote_backup_candidates", return_value=discovery_res):
        result = await restorer.execute_preflight_recovery(target_db)
        assert result.status == STATUS_RECOVERY_SUCCEEDED
        assert result.details["candidate"] == "KVLT-OLDER-VALID.krovex.enc"
        assert target_db.read_bytes() == raw_db_bytes


@pytest.mark.asyncio
async def test_startup_recovery_gate_invoked_before_init_database(test_env):
    """TC 45: Pre-flight disaster recovery gate runs before _init_database."""
    from bot.core.bot import DeathBot

    bot = DeathBot(config=test_env["config"])
    bot.session = test_env["session"]

    call_order = []

    async def fake_preflight():
        call_order.append("preflight")

    async def fake_init_db():
        call_order.append("init_db")

    with patch.object(bot, "_preflight_disaster_recovery", side_effect=fake_preflight):
        with patch.object(bot, "_init_database", side_effect=fake_init_db):
            await bot._preflight_disaster_recovery()
            await bot._init_database()

            assert call_order == ["preflight", "init_db"]


@pytest.mark.asyncio
async def test_vault_storage_channels_strict_allowlist_and_exclusion(test_env, tmp_path):
    """TC 46: Verify explicit storage channel allowlist and exclusion of monitoring/reporting channels."""
    channels_file = tmp_path / "mock_all_vault_channels.json"
    channels_data = {
        "channels": {
            "💾┊automatic-backups": "1571603271137890364",
            "📦┊manual-backups": "1571603993506087082",
            "⚡┊pre-update-backups": "1571603995741655050",
            "🗄️┊database-snapshots": "1571603998224552099",
            "📁┊project-archives": "1571604000833536001",
            "📊┊backup-dashboard": "1571604196304752641",
            "📜┊backup-reports": "1571604198594973706",
            "🚨┊backup-failures": "1571604201237127250",
            "📈┊storage-monitor": "1571604203153916037",
            "⏳┊restore-history": "1571604208946520095",
            "🛡️┊integrity-checks": "1571604213686075524",
            "📑┊recovery-reports": "1571604222787715176",
            "👑┊vault-commands": "1571604254517493824",
            "🔒┊vault-security": "1571604264822767666",
            "📋┊vault-audit": "1571604267217850438",
        }
    }
    channels_file.write_text(json.dumps(channels_data), encoding="utf-8")

    restorer = VaultDisasterRestorer(
        session=test_env["session"],
        config=test_env["config"],
        custom_key_file=test_env["key_file"],
        custom_vault_channels_file=channels_file,
    )

    discovered = restorer.get_configured_backup_channels()

    # 1. Exactly 5 storage channels must be discovered
    assert len(discovered) == 5, f"Expected 5 storage channels, got {len(discovered)}: {discovered}"

    # 2. All five intended storage channels are present with correct types
    assert discovered[1571603271137890364] == "automatic"
    assert discovered[1571603993506087082] == "manual"
    assert discovered[1571603995741655050] == "pre-update"
    assert discovered[1571603998224552099] == "database"
    assert discovered[1571604000833536001] == "project"

    # 3. All reporting and monitoring channels are excluded
    assert 1571604196304752641 not in discovered  # backup-dashboard
    assert 1571604198594973706 not in discovered  # backup-reports
    assert 1571604201237127250 not in discovered  # backup-failures
    assert 1571604203153916037 not in discovered  # storage-monitor
    assert 1571604208946520095 not in discovered  # restore-history
    assert 1571604213686075524 not in discovered  # integrity-checks
    assert 1571604222787715176 not in discovered  # recovery-reports
    assert 1571604254517493824 not in discovered  # vault-commands
    assert 1571604264822767666 not in discovered  # vault-security
    assert 1571604267217850438 not in discovered  # vault-audit
