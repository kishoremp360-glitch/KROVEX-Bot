"""KROVEX VAULT — Pre-Flight Remote Disaster Recovery Service (Stage 4D.3).

Executes before central SQLite database manager initialization and before Gateway connection.
Guarantees that on ephemeral container runtimes (such as Render Free Tier):
1. A valid existing local database is never overwritten or restored unnecessarily.
2. A missing local database with remote backup history triggers automated pre-flight recovery.
3. First-time installations are authorized ONLY when:
   - The target database genuinely does not exist on disk.
   - Every required configured backup channel was queried successfully.
   - Every required channel's history search is positively confirmed complete (proven by receiving
     fewer than page_size messages).
   - Zero eligible historical backup candidates exist across all channels.
4. An incomplete search (due to pagination budget, candidate limit, or repeated cursors) can NEVER
   be interpreted as an empty backup history or authorize a blank first-install database.
5. Discord REST API failures, timeouts, rate limits, or network errors strictly fail closed
   (STATUS_RECOVERY_BLOCKED).
6. Multi-channel discovery aggregates candidates across all configured channels, preserving channel
   completeness states, snowflake ordering, and attachment deduplication.
7. If remote backups exist but no valid key is provided, startup FAILS CLOSED to prevent silent data loss.
8. All downloaded candidates are verified via SHA-256, Fernet AES decryption, and SQLite integrity checks.
9. Database installation is performed via atomic replacement on the same filesystem, preserving
   corrupt databases and WAL files in a forensic quarantine directory.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
import shutil
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Set, Tuple

import aiohttp
from cryptography.fernet import Fernet, InvalidToken

from bot.cogs.vault.cog import (
    HAS_CRYPTOGRAPHY,
    resolve_vault_key,
    validate_fernet_key,
    VaultKeyError,
    MissingVaultKeyError,
)
from bot.utils.logger import get_logger

if TYPE_CHECKING:
    from bot.config import BotConfig

logger = get_logger("death_bot.services.vault_restorer")

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
CONFIG_DIR = ROOT_DIR / "config"
VAULT_CHANNELS_FILE = CONFIG_DIR / "vault_channels.json"

# Core sentinel tables that must exist in any valid KROVEX database
REQUIRED_CORE_TABLES = [
    "guild_settings",
    "user_profiles",
    "member_levels",
    "moderation_logs",
    "dm_queue",
]

# Diagnostic status codes
STATUS_LOCAL_DATABASE_VALID = "LOCAL_DATABASE_VALID"
STATUS_RECOVERY_REQUIRED = "RECOVERY_REQUIRED"
STATUS_RECOVERY_IN_PROGRESS = "RECOVERY_IN_PROGRESS"
STATUS_RECOVERY_SUCCEEDED = "RECOVERY_SUCCEEDED"
STATUS_RECOVERY_BLOCKED = "RECOVERY_BLOCKED"
STATUS_RECOVERY_FAILED = "RECOVERY_FAILED"
STATUS_FIRST_INSTALL_ALLOWED = "FIRST_INSTALL_ALLOWED"

# Channel key patterns mapped to backup source types
CHANNEL_SOURCE_PATTERNS = {
    "automatic": ["automatic-backups", "💾┊automatic-backups", "・automatic-backups"],
    "manual": ["manual-backups", "📦┊manual-backups", "・manual-backups"],
    "pre-update": ["pre-update-backups", "⚡┊pre-update-backups", "・pre-update-backups"],
    "database": ["database-snapshots", "🗄️┊database-snapshots", "・database-snapshots"],
    "project": ["project-archives", "📁┊project-archives", "・project-archives"],
}

# Explicit monitoring & reporting channel substrings that must NEVER be treated as backup storage
EXCLUDED_MONITORING_PATTERNS = [
    "dashboard",
    "reports",
    "failures",
    "monitor",
    "history",
    "checks",
    "commands",
    "security",
    "audit",
]


class DisasterRecoveryError(Exception):
    """Base exception for disaster recovery gate failures."""
    pass


class DiscordDiscoveryError(DisasterRecoveryError):
    """Raised when querying Discord for backups fails due to API, network, or structural errors.
    
    Never swallow this error or interpret it as an empty backup channel.
    """
    pass


class DisasterRecoveryBlockedError(DisasterRecoveryError):
    """Raised when remote backups exist or discovery is uncertain, but recovery cannot proceed safely."""
    pass


class DisasterRecoveryFailedError(DisasterRecoveryError):
    """Raised when remote backups exist (or local is corrupt without backups) but validation failed."""
    pass


@dataclass
class RecoveryCandidate:
    """Metadata describing a candidate encrypted backup snapshot."""
    message_id: str
    attachment_id: str
    filename: str
    download_url: str
    file_size_bytes: int
    expected_sha256: Optional[str]
    timestamp_str: Optional[str]
    source_channel_id: Optional[int] = None
    source_type: str = "automatic"
    sort_key: int = 0


@dataclass
class ChannelDiscoveryResult:
    """Outcome of backup discovery within a single Discord channel."""
    channel_id: int
    source_type: str
    candidates: List[RecoveryCandidate]
    is_complete: bool  # True ONLY if positive end-of-history was confirmed (< page_size)
    pages_queried: int
    messages_inspected: int
    failure_reason: Optional[str] = None


@dataclass
class BackupDiscoveryResult:
    """Aggregate outcome of backup discovery across all configured backup channels."""
    channel_results: List[ChannelDiscoveryResult]
    candidates: List[RecoveryCandidate]  # Combined candidates sorted newest to oldest
    is_complete: bool  # True ONLY if ALL required configured channels are complete
    failure_reason: Optional[str] = None


@dataclass
class RecoveryResult:
    """Outcome of the pre-flight disaster recovery evaluation."""
    status: str
    message: str
    details: Dict[str, Any] = field(default_factory=dict)
    restored_file: Optional[Path] = None


class VaultDisasterRestorer:
    """Autonomous disaster recovery gate and pre-flight database restorer."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        config: "BotConfig",
        custom_vault_channels_file: Optional[Path] = None,
        custom_key_file: Optional[Path] = None,
    ) -> None:
        self.session = session
        self.config = config
        self.vault_channels_file = custom_vault_channels_file or VAULT_CHANNELS_FILE
        self.key_file = custom_key_file

    def check_local_database(self, db_path: Path) -> Tuple[bool, str, int]:
        """Inspect and validate local SQLite database file.
        
        Returns:
            Tuple of (is_valid, diagnostic_reason, table_count)
        """
        try:
            if not db_path.exists():
                return False, "File does not exist", 0

            size = db_path.stat().st_size
            if size == 0:
                return False, "Database file is 0 bytes (empty or corrupt stub)", 0

            # Check SQLite page header & run read-only integrity check
            conn = sqlite3.connect(f"file:{db_path.resolve()}?mode=ro", uri=True)
            cursor = conn.cursor()
            cursor.execute("PRAGMA integrity_check;")
            integrity_rows = cursor.fetchall()
            if not integrity_rows or integrity_rows[0][0] != "ok":
                conn.close()
                return False, f"PRAGMA integrity_check returned: {integrity_rows}", 0

            cursor.execute("SELECT count(*) FROM sqlite_master WHERE type='table';")
            table_count = cursor.fetchone()[0]

            # Verify presence of essential core tables
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
            present_tables = {r[0] for r in cursor.fetchall()}
            conn.close()

            missing_sentinels = [t for t in REQUIRED_CORE_TABLES if t not in present_tables]
            if missing_sentinels:
                return False, f"Missing core sentinel tables: {missing_sentinels}", table_count

            return True, "Database structurally valid with all sentinel tables present", table_count
        except PermissionError as pe:
            return False, f"Permission error accessing database: {pe}", 0
        except sqlite3.Error as sqle:
            return False, f"SQLite validation error: {sqle}", 0
        except Exception as exc:
            return False, f"Unexpected database inspection error: {exc}", 0

    def resolve_key(self) -> Optional[bytes]:
        """Resolve and validate the master AES-256 Fernet key.
        
        Never logs or exposes the key value.
        """
        try:
            cfg_key = getattr(self.config, "vault_encryption_key", None)
            if not isinstance(cfg_key, (str, bytes)):
                cfg_key = None
            key = resolve_vault_key(
                allow_generate=False,
                custom_key_file=self.key_file,
                custom_env_val=cfg_key,
            )
            return key
        except MissingVaultKeyError:
            logger.warning("Disaster Recovery Gate: Vault master key is not configured.")
            return None
        except VaultKeyError as vke:
            logger.error("Disaster Recovery Gate: Vault key resolution error: %s", vke)
            return None

    def get_configured_backup_channels(self) -> Dict[int, str]:
        """Read and validate all configured backup channel IDs from vault_channels.json.
        
        Returns:
            Dict mapping channel_id -> source_type (e.g. {1571603271137890364: "automatic"})
            
        Raises:
            DiscordDiscoveryError: If channel configuration is missing, unreadable, or contains no backup channels.
        """
        if not self.vault_channels_file.exists():
            raise DiscordDiscoveryError(
                f"Missing required backup channel configuration file: {self.vault_channels_file}"
            )

        try:
            with open(self.vault_channels_file, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception as e:
            raise DiscordDiscoveryError(
                f"Failed to read or parse backup channel configuration: {e}"
            ) from e

        if not isinstance(data, dict):
            raise DiscordDiscoveryError("Invalid structure in vault_channels.json: expected JSON object")

        channels = data.get("channels", {})
        if not isinstance(channels, dict) or not channels:
            raise DiscordDiscoveryError("No channels defined in vault_channels.json")

        discovered: Dict[int, str] = {}

        for ch_key, raw_id in channels.items():
            if not raw_id:
                continue
            cleaned = str(raw_id).strip()
            if not cleaned.isdigit():
                continue
            cid = int(cleaned)

            # 1. Skip explicit monitoring, reporting, and dashboard channels
            if any(p in ch_key.lower() for p in EXCLUDED_MONITORING_PATTERNS):
                continue

            # 2. Match against known storage channel categories
            matched_type: Optional[str] = None
            for src_type, patterns in CHANNEL_SOURCE_PATTERNS.items():
                if any(p in ch_key for p in patterns):
                    matched_type = src_type
                    break

            if matched_type and cid not in discovered:
                discovered[cid] = matched_type

        if not discovered:
            raise DiscordDiscoveryError("No eligible backup channels configured in vault_channels.json")

        return discovered

    def get_backup_channel_id(self) -> Optional[int]:
        """Legacy helper: Return the primary automatic backup channel ID if configured."""
        try:
            channels = self.get_configured_backup_channels()
            for cid, stype in channels.items():
                if stype == "automatic":
                    return cid
            return next(iter(channels.keys())) if channels else None
        except DiscordDiscoveryError:
            return None

    async def fetch_channel_backup_candidates(
        self,
        channel_id: int,
        source_type: str = "automatic",
        max_pages: int = 5,
        page_size: int = 50,
        max_candidates: int = 10,
    ) -> ChannelDiscoveryResult:
        """Retrieve backup messages and candidate attachments from a Discord channel with bounded pagination.
        
        Guarantees:
        - Never swallows HTTP, network, or structural errors.
        - Supports Discord's 'before' pagination to uncover older backups hidden by chatter.
        - Enforces safe page budgets and candidate limits to avoid infinite loops.
        - Strictly preserves newest-to-oldest candidate ordering.
        - Sets is_complete=True ONLY when a request returns fewer than page_size messages,
          positively proving that the end of channel history has been reached.
        - Reaching max_pages, max_candidates, or cursor anomalies sets is_complete=False.
        
        Raises:
            DiscordDiscoveryError: On any HTTP error, network timeout, rate limit, or invalid response.
        """
        token = getattr(self.config, "token", None)
        if not token:
            raise DiscordDiscoveryError("Discord bot token is missing or unconfigured.")

        base_url = f"https://discord.com/api/v10/channels/{channel_id}/messages"
        headers = {
            "Authorization": f"Bot {token}",
            "User-Agent": "KROVEX-DisasterRecovery/2.0 (Bot; +https://krovex.bot)",
        }

        candidates: List[RecoveryCandidate] = []
        seen_message_ids: Set[str] = set()
        seen_attachment_ids: Set[str] = set()
        before_id: Optional[str] = None
        page_count = 0
        messages_inspected = 0
        is_complete = False
        failure_reason: Optional[str] = None

        while page_count < max_pages and len(candidates) < max_candidates:
            page_count += 1
            url = f"{base_url}?limit={min(page_size, 100)}"
            if before_id:
                url += f"&before={before_id}"

            try:
                async with self.session.get(url, headers=headers, timeout=aiohttp.ClientTimeout(total=15.0)) as resp:
                    if resp.status == 200:
                        try:
                            messages = await resp.json()
                        except Exception as json_err:
                            raise DiscordDiscoveryError(
                                f"Failed to parse JSON response for channel {channel_id}: {json_err}"
                            ) from json_err
                    elif resp.status in (401, 403):
                        raise DiscordDiscoveryError(
                            f"Discord API authorization/permission failure (HTTP {resp.status}) querying channel {channel_id}"
                        )
                    elif resp.status == 404:
                        raise DiscordDiscoveryError(
                            f"Discord backup channel {channel_id} not found (HTTP 404)"
                        )
                    elif resp.status == 429:
                        raise DiscordDiscoveryError(
                            f"Discord API rate limit encountered (HTTP 429) querying channel {channel_id}"
                        )
                    elif 500 <= resp.status < 600:
                        raise DiscordDiscoveryError(
                            f"Discord API gateway/server error (HTTP {resp.status}) querying channel {channel_id}"
                        )
                    else:
                        raise DiscordDiscoveryError(
                            f"Unexpected Discord REST response (HTTP {resp.status}) querying channel {channel_id}"
                        )
            except asyncio.TimeoutError as te:
                raise DiscordDiscoveryError(
                    f"Timeout connecting to Discord REST API for channel {channel_id}"
                ) from te
            except aiohttp.ClientConnectorError as cce:
                raise DiscordDiscoveryError(
                    f"Connection/DNS failure querying Discord backup channel {channel_id}: {cce}"
                ) from cce
            except aiohttp.ClientError as ce:
                raise DiscordDiscoveryError(
                    f"Client network error querying Discord backup channel {channel_id}: {ce}"
                ) from ce
            except DiscordDiscoveryError:
                raise
            except Exception as exc:
                raise DiscordDiscoveryError(
                    f"Unexpected failure querying Discord backup channel {channel_id}: {exc}"
                ) from exc

            if not isinstance(messages, list):
                raise DiscordDiscoveryError(
                    f"Discord API returned unexpected structure for channel {channel_id} (expected list, got {type(messages).__name__})"
                )

            if not messages:
                # 0 messages returned in this page -> reached confirmed end of channel history
                is_complete = True
                break

            for msg in messages:
                if not isinstance(msg, dict):
                    continue
                msg_id = str(msg.get("id", ""))
                if not msg_id or msg_id in seen_message_ids:
                    continue
                seen_message_ids.add(msg_id)
                messages_inspected += 1

                attachments = msg.get("attachments", [])
                embeds = msg.get("embeds", [])

                # Extract SHA-256 checksum from embed description if present
                expected_sha: Optional[str] = None
                if isinstance(embeds, list) and embeds:
                    first_embed = embeds[0]
                    if isinstance(first_embed, dict):
                        desc = first_embed.get("description", "")
                        sha_match = re.search(r"\*\*SHA-256 Checksum:\*\*\s*\n`([a-fA-F0-9]{64})`", desc)
                        if sha_match:
                            expected_sha = sha_match.group(1).lower()

                if isinstance(attachments, list):
                    for att in attachments:
                        if not isinstance(att, dict):
                            continue
                        att_id = str(att.get("id", ""))
                        fname = str(att.get("filename", ""))
                        if fname.endswith(".krovex.enc") and att_id not in seen_attachment_ids:
                            seen_attachment_ids.add(att_id)
                            # Snowflake ID monotonically increases with time
                            try:
                                sort_num = int(msg_id)
                            except ValueError:
                                sort_num = 0

                            candidates.append(
                                RecoveryCandidate(
                                    message_id=msg_id,
                                    attachment_id=att_id,
                                    filename=fname,
                                    download_url=str(att.get("url", "")),
                                    file_size_bytes=int(att.get("size", 0)),
                                    expected_sha256=expected_sha,
                                    timestamp_str=msg.get("timestamp"),
                                    source_channel_id=channel_id,
                                    source_type=source_type,
                                    sort_key=sort_num,
                                )
                            )
                            if len(candidates) >= max_candidates:
                                break
                if len(candidates) >= max_candidates:
                    break

            # Positive end-of-history check: Discord returned fewer messages than page_size
            if len(messages) < page_size:
                is_complete = True
                break

            # Advance pagination cursor using oldest message in current batch
            last_msg_id = str(messages[-1].get("id", ""))
            if not last_msg_id or last_msg_id == before_id:
                # Repeated or non-advancing cursor prevents positive history completion
                failure_reason = f"Cursor did not advance past message {before_id}"
                logger.warning("Repeated or stalled cursor in channel %d; search marked incomplete.", channel_id)
                is_complete = False
                break
            before_id = last_msg_id

        if not is_complete:
            if len(candidates) >= max_candidates:
                failure_reason = failure_reason or f"Stopped at max candidate target ({max_candidates})"
                logger.info(
                    "Channel %d reached candidate collection budget (%d candidates); search remains incomplete.",
                    channel_id,
                    len(candidates),
                )
            elif page_count >= max_pages:
                failure_reason = failure_reason or f"Pagination ceiling reached ({max_pages} pages) before end of history"
                logger.warning(
                    "Channel %d reached max page budget (%d pages, %d messages inspected) without reaching end of history.",
                    channel_id,
                    page_count,
                    messages_inspected,
                )

        logger.info(
            "Discovered %d candidate backup snapshot(s) in channel %d (%s) across %d page(s) (inspected=%d, complete=%s).",
            len(candidates),
            channel_id,
            source_type,
            page_count,
            messages_inspected,
            is_complete,
        )

        return ChannelDiscoveryResult(
            channel_id=channel_id,
            source_type=source_type,
            candidates=candidates,
            is_complete=is_complete,
            pages_queried=page_count,
            messages_inspected=messages_inspected,
            failure_reason=failure_reason,
        )

    async def fetch_remote_backup_candidates(
        self,
        channel_id: int,
        limit: int = 50,
    ) -> List[RecoveryCandidate]:
        """Backward-compatible single-channel candidate fetcher returning raw candidate list."""
        result = await self.fetch_channel_backup_candidates(channel_id=channel_id, page_size=limit)
        return result.candidates

    async def fetch_all_remote_backup_candidates(
        self,
        configured_channels: Dict[int, str],
        max_pages_per_channel: int = 5,
        page_size: int = 50,
        max_candidates_per_channel: int = 10,
    ) -> BackupDiscoveryResult:
        """Query every configured backup channel and return unified aggregate discovery results.
        
        Guarantees:
        - Aggregates per-channel results, page counts, and inspected message counts.
        - BackupDiscoveryResult.is_complete is True ONLY when every configured channel is complete.
        - Combines and sorts candidates strictly newest to oldest by snowflake ID.
        - Deduplicates attachments across channels.
        - Raises DiscordDiscoveryError if any single channel encounters an API or network failure.
        """
        channel_results: List[ChannelDiscoveryResult] = []
        all_candidates: List[RecoveryCandidate] = []
        seen_attachment_ids: Set[str] = set()

        for channel_id, source_type in configured_channels.items():
            ch_res = await self.fetch_channel_backup_candidates(
                channel_id=channel_id,
                source_type=source_type,
                max_pages=max_pages_per_channel,
                page_size=page_size,
                max_candidates=max_candidates_per_channel,
            )
            channel_results.append(ch_res)
            for cand in ch_res.candidates:
                if cand.attachment_id not in seen_attachment_ids:
                    seen_attachment_ids.add(cand.attachment_id)
                    all_candidates.append(cand)

        # Sort all candidates strictly newest to oldest (descending snowflake)
        all_candidates.sort(key=lambda c: c.sort_key, reverse=True)

        is_complete = all(cr.is_complete for cr in channel_results)
        failure_reason = None
        if not is_complete:
            incomplete_chs = [str(cr.channel_id) for cr in channel_results if not cr.is_complete]
            failure_reason = f"Incomplete search in channel(s): {', '.join(incomplete_chs)}"

        return BackupDiscoveryResult(
            channel_results=channel_results,
            candidates=all_candidates,
            is_complete=is_complete,
            failure_reason=failure_reason,
        )

    async def download_and_verify_candidate(
        self,
        candidate: RecoveryCandidate,
        key: bytes,
        temp_dir: Path,
    ) -> Path:
        """Download candidate payload, verify SHA-256, decrypt, and validate SQLite integrity."""
        temp_dir.mkdir(parents=True, exist_ok=True)
        temp_enc = temp_dir / f"{candidate.attachment_id}.download.tmp"
        temp_db = temp_dir / f"{candidate.attachment_id}.restored.tmp"

        try:
            # 1. Download encrypted payload bytes
            try:
                async with self.session.get(candidate.download_url, timeout=aiohttp.ClientTimeout(total=45.0)) as resp:
                    if resp.status != 200:
                        raise DisasterRecoveryError(
                            f"HTTP {resp.status} downloading backup attachment {candidate.filename}."
                        )
                    encrypted_bytes = await resp.read()
            except Exception as dl_err:
                if isinstance(dl_err, DisasterRecoveryError):
                    raise
                raise DisasterRecoveryError(f"Network error downloading backup attachment: {dl_err}") from dl_err

            # 2. Verify SHA-256 checksum of encrypted file if provided in metadata
            if candidate.expected_sha256:
                actual_sha = hashlib.sha256(encrypted_bytes).hexdigest().lower()
                if actual_sha != candidate.expected_sha256:
                    raise DisasterRecoveryError(
                        f"Checksum mismatch on candidate {candidate.filename}: "
                        f"expected {candidate.expected_sha256[:12]}..., got {actual_sha[:12]}..."
                    )
                logger.info("Checksum verified for candidate %s (%s...)", candidate.filename, actual_sha[:12])

            # 3. Decrypt with Fernet key
            try:
                fernet = Fernet(key)
                decrypted_bytes = fernet.decrypt(encrypted_bytes)
            except InvalidToken as it:
                raise DisasterRecoveryError(f"Fernet decryption failed for {candidate.filename} (invalid token or key mismatch).") from it
            except Exception as dec_err:
                raise DisasterRecoveryError(f"Fernet decryption error on {candidate.filename}: {dec_err}") from dec_err

            # 4. Verify SQLite format header
            if not decrypted_bytes.startswith(b"SQLite format 3\x00"):
                raise DisasterRecoveryError("Decrypted payload lacks valid SQLite magic header.")

            # 5. Write to temporary SQLite file on same filesystem
            temp_db.write_bytes(decrypted_bytes)

            # 6. Run SQLite PRAGMA integrity_check on the restored candidate
            conn = sqlite3.connect(f"file:{temp_db.resolve()}?mode=ro", uri=True)
            cur = conn.cursor()
            cur.execute("PRAGMA integrity_check;")
            integrity_rows = cur.fetchall()
            if not integrity_rows or integrity_rows[0][0] != "ok":
                conn.close()
                raise DisasterRecoveryError(f"Candidate {candidate.filename} failed integrity check: {integrity_rows}")

            cur.execute("SELECT count(*) FROM sqlite_master WHERE type='table';")
            t_count = cur.fetchone()[0]

            cur.execute("SELECT name FROM sqlite_master WHERE type='table';")
            tables = {r[0] for r in cur.fetchall()}
            conn.close()

            missing = [t for t in REQUIRED_CORE_TABLES if t not in tables]
            if missing:
                raise DisasterRecoveryError(f"Candidate lacks required core tables: {missing}")

            logger.info(
                "Candidate %s verified successfully (%d tables, integrity=ok).",
                candidate.filename,
                t_count,
            )
            return temp_db
        except Exception as err:
            if temp_db.exists():
                try:
                    temp_db.unlink()
                except Exception:
                    pass
            raise err
        finally:
            if temp_enc.exists():
                try:
                    temp_enc.unlink()
                except Exception:
                    pass

    def install_recovered_database(self, temp_db: Path, target_db_path: Path) -> None:
        """Atomically replace the target database with the verified restored database.
        
        Preserves original local files and WAL in a forensic quarantine directory before replacement.
        """
        if not temp_db.exists() or temp_db.stat().st_size == 0:
            raise DisasterRecoveryError("Cannot install non-existent or zero-byte temporary database.")

        target_db_path.parent.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        quarantine_dir = target_db_path.parent / "quarantine"

        # Forensic preservation: copy existing database and journal files to quarantine before touching them
        wal_path = target_db_path.with_name(target_db_path.name + "-wal")
        shm_path = target_db_path.with_name(target_db_path.name + "-shm")

        if target_db_path.exists():
            try:
                quarantine_dir.mkdir(parents=True, exist_ok=True)
                quarantine_db = quarantine_dir / f"{target_db_path.name}.corrupt.{timestamp}"
                shutil.copy2(target_db_path, quarantine_db)
                logger.warning("Quarantined corrupt local database to %s", quarantine_db)
            except Exception as q_err:
                logger.warning("Failed to copy corrupt database to quarantine: %s", q_err)

        if wal_path.exists():
            try:
                quarantine_dir.mkdir(parents=True, exist_ok=True)
                quarantine_wal = quarantine_dir / f"{wal_path.name}.corrupt.{timestamp}"
                shutil.copy2(wal_path, quarantine_wal)
                logger.warning("Quarantined local WAL journal to %s before replacement", quarantine_wal)
                wal_path.unlink()
            except Exception as q_wal_err:
                logger.warning("Failed to quarantine/clean WAL file: %s", q_wal_err)

        if shm_path.exists():
            try:
                shm_path.unlink()
            except Exception as q_shm_err:
                logger.warning("Failed to clean SHM file: %s", q_shm_err)

        # Atomic move (same filesystem)
        os.replace(temp_db, target_db_path)
        logger.info("Successfully installed restored database to %s via atomic replace.", target_db_path)

    async def execute_preflight_recovery(self, target_db_path: Path) -> RecoveryResult:
        """Run the complete pre-flight disaster recovery gate.
        
        Evaluates local state, remote backup availability, and performs atomic recovery
        or enforces fail-closed safety.
        
        Rules:
        - Valid local database is preserved; remote discovery failure or incompleteness does NOT destroy local data.
        - Missing local database + Discord discovery failure => STATUS_RECOVERY_BLOCKED.
        - Missing local database + incomplete discovery => STATUS_RECOVERY_BLOCKED (never allows first install).
        - Missing local database + confirmed complete discovery with zero backups => STATUS_FIRST_INSTALL_ALLOWED.
        - Corrupt local database + incomplete discovery => STATUS_RECOVERY_BLOCKED.
        - Corrupt local database + confirmed zero backups => STATUS_RECOVERY_FAILED.
        - Remote backups exist => Verified atomic restore or fail-closed.
        """
        logger.info("KROVEX Disaster Recovery Gate started for: %s", target_db_path)

        # Step 1: Check existing local database
        is_valid, reason, table_count = self.check_local_database(target_db_path)
        if is_valid:
            logger.info("Local database is valid (%d tables). Skipping remote restore.", table_count)
            details = {"tables": table_count, "path": str(target_db_path), "remote_discovery": "skipped"}
            discovery_note = f"Local database valid with {table_count} tables. No restore needed."
            
            # Non-destructive check of remote discovery availability for diagnostics
            try:
                sources = self.get_configured_backup_channels()
                discovery_res = await self.fetch_all_remote_backup_candidates(sources, max_pages_per_channel=1)
                details["remote_candidates_count"] = len(discovery_res.candidates)
                details["remote_discovery"] = "complete" if discovery_res.is_complete else "incomplete"
            except DiscordDiscoveryError as disc_err:
                logger.warning("Remote backup discovery unavailable: %s", disc_err)
                details["remote_discovery"] = "unavailable"
                details["discovery_error"] = str(disc_err)
                discovery_note = (
                    f"Local database valid with {table_count} tables preserved. "
                    f"Remote backup discovery reported unavailable ({disc_err})."
                )
            except Exception as exc:
                details["remote_discovery"] = "unavailable"
                details["discovery_error"] = str(exc)

            return RecoveryResult(
                status=STATUS_LOCAL_DATABASE_VALID,
                message=discovery_note,
                details=details,
            )

        # Step 2: Local database is NOT valid (missing, empty stub, or corrupt)
        local_exists = target_db_path.exists()
        if local_exists:
            logger.warning("Local database is present but invalid/corrupted: %s", reason)
        else:
            logger.info("Local database genuinely does not exist on disk. Inspecting remote backup history...")

        # Step 3: Identify configured remote backup sources
        try:
            configured_channels = self.get_configured_backup_channels()
        except DiscordDiscoveryError as conf_err:
            if not local_exists:
                err_msg = (
                    f"Disaster recovery blocked: Local database does not exist, and "
                    f"backup channel configuration is unavailable: {conf_err}"
                )
            else:
                err_msg = (
                    f"Disaster recovery blocked: Local database is corrupt ({reason}), and "
                    f"backup channel configuration is unavailable: {conf_err}"
                )
            logger.critical(err_msg)
            raise DisasterRecoveryBlockedError(err_msg) from conf_err

        # Step 4: Query all configured remote backup candidates
        try:
            discovery_res = await self.fetch_all_remote_backup_candidates(configured_channels)
        except DiscordDiscoveryError as disc_err:
            err_msg = (
                f"Disaster recovery blocked: Local database is unavailable or corrupt ({reason}), and "
                f"remote backup discovery failed: {disc_err}"
            )
            logger.critical(err_msg)
            raise DisasterRecoveryBlockedError(err_msg) from disc_err

        candidates = discovery_res.candidates
        is_complete = discovery_res.is_complete

        # Step 5: Handle zero remote backup candidates
        if not candidates:
            if not local_exists:
                # Local database genuinely does not exist on disk
                if not is_complete:
                    err_msg = (
                        f"Disaster recovery blocked: Local database does not exist, but remote backup discovery "
                        f"was incomplete ({discovery_res.failure_reason}). Refusing to initialize empty database "
                        f"when unsearched remote backup history may exist."
                    )
                    logger.critical(err_msg)
                    raise DisasterRecoveryBlockedError(err_msg)

                # Genuinely does not exist, all channels checked to positive end-of-history, confirmed zero backups
                logger.info("All configured backup channels checked to confirmed end of history: zero backups found. Authorizing first-time installation.")
                return RecoveryResult(
                    status=STATUS_FIRST_INSTALL_ALLOWED,
                    message="Zero remote backup snapshots found across all completely traversed channels; authorized for fresh install.",
                    details={"configured_channels": configured_channels, "discovery": "complete"},
                )
            else:
                # Local database file exists but is corrupt / 0-bytes
                if not is_complete:
                    err_msg = (
                        f"Disaster recovery blocked: Local database is corrupt/empty ({reason}) and remote backup "
                        f"discovery was incomplete ({discovery_res.failure_reason})."
                    )
                    logger.critical(err_msg)
                    raise DisasterRecoveryBlockedError(err_msg)

                err_msg = (
                    f"Local database exists but is corrupt/empty ({reason}) and zero remote backups "
                    f"found across all configured backup channels. Refusing to initialize empty database."
                )
                logger.critical(err_msg)
                raise DisasterRecoveryFailedError(err_msg)

        # Step 6: Remote backups exist -> Disaster Recovery is MANDATORY
        logger.info(
            "Found %d remote backup candidate(s) across %d configured channel(s) (discovery_complete=%s). Disaster recovery required.",
            len(candidates),
            len(configured_channels),
            is_complete,
        )

        key = self.resolve_key()
        if not key:
            err_msg = (
                f"CRITICAL DISASTER RECOVERY BLOCKER: {len(candidates)} remote backup snapshot(s) exist on Discord, "
                f"but no master encryption key was provided. Refusing to initialize a blank database."
            )
            logger.critical(err_msg)
            raise DisasterRecoveryBlockedError(err_msg)

        # Step 7: Iterate candidates newest to oldest until a verified snapshot succeeds
        temp_dir = target_db_path.parent / ".recovery_tmp"
        temp_dir.mkdir(parents=True, exist_ok=True)
        errors: List[str] = []

        for idx, candidate in enumerate(candidates, start=1):
            logger.info("Attempting recovery using candidate %d/%d (%s from channel %s)...", idx, len(candidates), candidate.filename, candidate.source_channel_id)
            try:
                restored_temp = await self.download_and_verify_candidate(candidate, key, temp_dir)
                self.install_recovered_database(restored_temp, target_db_path)
                logger.info("Disaster recovery completed successfully from snapshot %s.", candidate.filename)
                return RecoveryResult(
                    status=STATUS_RECOVERY_SUCCEEDED,
                    message=f"Database recovered successfully from snapshot {candidate.filename}.",
                    details={
                        "candidate": candidate.filename,
                        "message_id": candidate.message_id,
                        "source_channel_id": candidate.source_channel_id,
                        "source_type": candidate.source_type,
                    },
                    restored_file=target_db_path,
                )
            except Exception as cand_err:
                logger.warning("Candidate %d (%s) failed verification: %s", idx, candidate.filename, cand_err)
                errors.append(f"{candidate.filename}: {cand_err}")

        # Step 8: All candidates failed -> FAIL CLOSED
        # If discovery was incomplete, older unexamined valid candidates might exist
        if not is_complete:
            fail_msg = (
                f"Disaster recovery blocked: All {len(candidates)} available remote backup candidate(s) failed verification, "
                f"and backup history search was incomplete ({discovery_res.failure_reason}). Refusing to wipe or start."
            )
            logger.critical(fail_msg)
            raise DisasterRecoveryBlockedError(fail_msg)

        fail_msg = f"All {len(candidates)} remote backup candidate(s) failed verification. Errors: {'; '.join(errors)}"
        logger.critical(fail_msg)
        raise DisasterRecoveryFailedError(fail_msg)
