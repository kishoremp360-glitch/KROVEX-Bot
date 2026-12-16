"""KROVEX Advanced Reputation, Trust & Anti-Abuse Intelligence V2."""

from __future__ import annotations

import json
import secrets
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

RISK_LEVELS = ("normal", "low_concern", "elevated", "high_concern", "critical_review_required")


class TrustError(Exception):
    """Base error for trust and anti-abuse operations."""


class TrustIntelligenceService:
    """Server-scoped, explainable trust assessment, anti-abuse, and human-review service."""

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
                CREATE TABLE IF NOT EXISTS trust_assessments (
                    assessment_id TEXT PRIMARY KEY,
                    guild_id TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    risk_level TEXT NOT NULL,
                    indicators_json TEXT NOT NULL,
                    evidence_refs_json TEXT NOT NULL,
                    explanation TEXT NOT NULL,
                    review_status TEXT NOT NULL DEFAULT 'pending',
                    reviewed_by TEXT NOT NULL DEFAULT '',
                    false_positive INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_trust_guild_user ON trust_assessments(guild_id, user_id, created_at DESC);

                CREATE TABLE IF NOT EXISTS trust_appeals (
                    appeal_id TEXT PRIMARY KEY,
                    assessment_id TEXT NOT NULL,
                    guild_id TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    decided_by TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS rep_transfers (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id TEXT NOT NULL,
                    from_user TEXT NOT NULL,
                    to_user TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )

    def assess_member(
        self,
        guild_id: str,
        user_id: int | str,
        indicators: list[str],
        evidence_refs: list[str],
        explanation: str,
    ) -> dict[str, Any]:
        """Record an explainable, server-scoped risk assessment (never auto-bans)."""
        if not indicators:
            risk_level = "normal"
        elif len(indicators) == 1:
            risk_level = "low_concern"
        elif len(indicators) == 2:
            risk_level = "elevated"
        elif len(indicators) == 3:
            risk_level = "high_concern"
        else:
            risk_level = "critical_review_required"

        a_id = f"trs_{secrets.token_hex(6)}"
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO trust_assessments
                (assessment_id, guild_id, user_id, risk_level, indicators_json, evidence_refs_json, explanation, review_status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    a_id,
                    str(guild_id),
                    str(user_id),
                    risk_level,
                    json.dumps(indicators),
                    json.dumps(evidence_refs),
                    explanation.strip()[:500],
                    "auto_cleared" if risk_level == "normal" else "pending",
                    now,
                ),
            )
        return {"assessment_id": a_id, "guild_id": str(guild_id), "user_id": str(user_id), "risk_level": risk_level, "explanation": explanation}

    def list_review_queue(self, guild_id: str, limit: int = 50) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM trust_assessments WHERE guild_id = ? AND review_status = 'pending' ORDER BY created_at DESC LIMIT ?",
                (str(guild_id), limit),
            ).fetchall()
        return [dict(r) for r in rows]

    def review_assessment(self, guild_id: str, assessment_id: str, reviewer_id: int | str, outcome: str, false_positive: bool = False) -> dict[str, Any]:
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE trust_assessments SET review_status = ?, reviewed_by = ?, false_positive = ? WHERE guild_id = ? AND assessment_id = ?",
                (outcome, str(reviewer_id), 1 if false_positive else 0, str(guild_id), assessment_id),
            )
            if cur.rowcount == 0:
                raise TrustError("Assessment not found in this server.")
        return {"assessment_id": assessment_id, "review_status": outcome, "false_positive": false_positive}

    def check_reputation_transfer(self, guild_id: str, from_user: int | str, to_user: int | str) -> dict[str, Any]:
        """Prevent self-reputation and detect reciprocal reputation farming."""
        f_uid, t_uid = str(from_user), str(to_user)
        if f_uid == t_uid:
            return {"allowed": False, "reason": "Self-reputation is not permitted."}
        with self._connect() as conn:
            reciprocal = conn.execute(
                "SELECT COUNT(*) FROM rep_transfers WHERE guild_id = ? AND from_user = ? AND to_user = ?",
                (str(guild_id), t_uid, f_uid),
            ).fetchone()[0]
            conn.execute(
                "INSERT INTO rep_transfers (guild_id, from_user, to_user, created_at) VALUES (?, ?, ?, ?)",
                (str(guild_id), f_uid, t_uid, datetime.now(timezone.utc).isoformat()),
            )
        return {"allowed": True, "reciprocal_warning": reciprocal > 0}

    def submit_appeal(self, guild_id: str, assessment_id: str, user_id: int | str, reason: str) -> str:
        appeal_id = f"apl_{secrets.token_hex(5)}"
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO trust_appeals (appeal_id, assessment_id, guild_id, user_id, reason, status, created_at) VALUES (?, ?, ?, ?, ?, 'pending', ?)",
                (appeal_id, assessment_id, str(guild_id), str(user_id), reason.strip()[:500], datetime.now(timezone.utc).isoformat()),
            )
        return appeal_id

    def decide_appeal(self, guild_id: str, appeal_id: str, decider_id: int | str, approve: bool) -> dict[str, Any]:
        with self._connect() as conn:
            apl = conn.execute("SELECT * FROM trust_appeals WHERE guild_id = ? AND appeal_id = ?", (str(guild_id), appeal_id)).fetchone()
            if not apl:
                raise TrustError("Appeal not found.")
            ass = conn.execute("SELECT reviewed_by FROM trust_assessments WHERE assessment_id = ?", (apl["assessment_id"],)).fetchone()
            if ass and ass["reviewed_by"] == str(decider_id):
                raise TrustError("Independent reviewer required: original reviewer cannot decide this appeal.")
            status = "approved" if approve else "rejected"
            conn.execute("UPDATE trust_appeals SET status = ?, decided_by = ? WHERE appeal_id = ?", (status, str(decider_id), appeal_id))
            if approve:
                conn.execute("UPDATE trust_assessments SET review_status = 'overturned', false_positive = 1 WHERE assessment_id = ?", (apl["assessment_id"],))
        return {"appeal_id": appeal_id, "status": status}
