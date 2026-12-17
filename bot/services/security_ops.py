"""KROVEX Advanced Security Operations & Threat Intelligence V2."""

from __future__ import annotations

import json
import secrets
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

INCIDENT_STATUSES = {"detected", "investigating", "acknowledged", "contained", "resolved", "dismissed"}
SEVERITY_WEIGHTS = {"informational": 5, "low": 15, "medium": 35, "high": 65, "critical": 90}


class SecurityOpsError(Exception):
    """Base error for Security Operations Center."""


class SecurityOperationsService:
    """Centralized SOC event ingestion, threat scoring, incident lifecycle, and dry-run protection."""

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
                CREATE TABLE IF NOT EXISTS soc_events (
                    event_id TEXT PRIMARY KEY,
                    category TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    source_module TEXT NOT NULL,
                    guild_id TEXT NOT NULL DEFAULT 'global',
                    actor_id TEXT NOT NULL DEFAULT '',
                    target_id TEXT NOT NULL DEFAULT '',
                    evidence_refs_json TEXT NOT NULL DEFAULT '[]',
                    reason TEXT NOT NULL,
                    incident_id TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_soc_events_guild ON soc_events(guild_id, created_at DESC);

                CREATE TABLE IF NOT EXISTS soc_incidents (
                    incident_id TEXT PRIMARY KEY,
                    guild_id TEXT NOT NULL DEFAULT 'global',
                    severity TEXT NOT NULL,
                    description TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'detected',
                    assigned_to TEXT NOT NULL DEFAULT '',
                    notes TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS soc_audit_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    actor_id TEXT NOT NULL,
                    action TEXT NOT NULL,
                    target_id TEXT NOT NULL,
                    details TEXT NOT NULL DEFAULT ''
                );
                """
            )

    def _audit(self, actor_id: int | str, action: str, target_id: str, details: str = "") -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO soc_audit_log (timestamp, actor_id, action, target_id, details) VALUES (?, ?, ?, ?, ?)",
                (datetime.now(timezone.utc).isoformat(), str(actor_id), action, target_id, details),
            )

    def record_event(
        self,
        category: str,
        severity: str,
        source_module: str,
        reason: str,
        guild_id: str = "global",
        actor_id: str = "",
        target_id: str = "",
        evidence_refs: Optional[list[str]] = None,
    ) -> dict[str, Any]:
        if severity not in SEVERITY_WEIGHTS:
            raise SecurityOpsError(f"Invalid severity: {severity}")
        event_id = f"sevt_{secrets.token_hex(6)}"
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO soc_events
                (event_id, category, severity, source_module, guild_id, actor_id, target_id, evidence_refs_json, reason, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (event_id, category, severity, source_module, str(guild_id), str(actor_id), str(target_id), json.dumps(evidence_refs or []), reason[:500], now),
            )
        return {"event_id": event_id, "severity": severity, "category": category, "risk_score": SEVERITY_WEIGHTS[severity]}

    def create_incident(self, severity: str, description: str, guild_id: str = "global", actor_id: int | str = 0) -> dict[str, Any]:
        if severity not in SEVERITY_WEIGHTS:
            raise SecurityOpsError(f"Invalid severity: {severity}")
        inc_id = f"sinc_{secrets.token_hex(5)}"
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO soc_incidents (incident_id, guild_id, severity, description, status, created_at, updated_at) VALUES (?, ?, ?, ?, 'detected', ?, ?)",
                (inc_id, str(guild_id), severity, description[:500], now, now),
            )
        self._audit(actor_id, "INCIDENT_CREATE", inc_id, f"severity={severity}")
        return {"incident_id": inc_id, "status": "detected", "severity": severity}

    def update_incident_status(self, incident_id: str, status: str, actor_id: int | str, assigned_to: str = "", notes: str = "") -> dict[str, Any]:
        if status not in INCIDENT_STATUSES:
            raise SecurityOpsError(f"Invalid incident status: {status}")
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE soc_incidents SET status = ?, assigned_to = COALESCE(NULLIF(?, ''), assigned_to), notes = COALESCE(NULLIF(?, ''), notes), updated_at = ? WHERE incident_id = ?",
                (status, assigned_to, notes, now, incident_id),
            )
            if cur.rowcount == 0:
                raise SecurityOpsError("Incident not found.")
        self._audit(actor_id, "INCIDENT_UPDATE", incident_id, f"status={status}")
        return {"incident_id": incident_id, "status": status}

    def list_incidents(self, guild_id: Optional[str] = None, limit: int = 50) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if guild_id:
                rows = conn.execute("SELECT * FROM soc_incidents WHERE guild_id = ? ORDER BY updated_at DESC LIMIT ?", (str(guild_id), limit)).fetchall()
            else:
                rows = conn.execute("SELECT * FROM soc_incidents ORDER BY updated_at DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    def evaluate_protection(self, rule_name: str, dry_run: bool = True, actor_id: int | str = 0) -> dict[str, Any]:
        action = "dry_run_simulated" if dry_run else "protection_executed"
        self._audit(actor_id, "PROTECTION_EVAL", rule_name, action)
        return {"rule": rule_name, "dry_run": dry_run, "outcome": action}
