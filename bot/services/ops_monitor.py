from __future__ import annotations

import os
import secrets
from datetime import datetime, timezone
from typing import Any

from bot.config import get_ai_provider_api_keys


class OpsMonitor:
    """Centralized operational health, incident, and controlled recovery manager."""

    def __init__(self, bot: Any) -> None:
        self.bot = bot
        self._ready = False

    async def ensure_tables(self) -> None:
        if self._ready:
            return
        db = getattr(self.bot, "db", None)
        if db is None:
            return
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS ops_incidents (
                id TEXT PRIMARY KEY,
                component TEXT NOT NULL,
                severity TEXT NOT NULL,
                classification TEXT NOT NULL,
                evidence TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'open',
                recovery_attempts INTEGER NOT NULL DEFAULT 0,
                first_detected_at TEXT NOT NULL,
                last_observed_at TEXT NOT NULL
            )
            """
        )
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS ops_recovery_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                incident_id TEXT NOT NULL,
                action_id TEXT NOT NULL,
                level INTEGER NOT NULL,
                result TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        self._ready = True

    def collect_health(self) -> dict[str, Any]:
        gw_ready = bool(getattr(self.bot, "is_ready", lambda: False)())
        db_ok = getattr(self.bot, "db", None) is not None
        vault_ok = bool(os.getenv("VAULT_ENCRYPTION_KEY"))
        ai_ok = any(
            get_ai_provider_api_keys(provider)
            for provider in ("GEMINI", "GROQ", "OPENAI", "ANTHROPIC")
        )
        return {
            "gateway": "Healthy" if gw_ready else "Unavailable",
            "database": "Healthy" if db_ok else "Unavailable",
            "vault": "Healthy" if vault_ok else "Degraded",
            "ai": "Healthy" if ai_ok else "Unavailable",
            "latency_ms": round(float(getattr(self.bot, "latency", 0.0)) * 1000),
            "checked_at": datetime.now(timezone.utc).isoformat(),
        }

    async def list_incidents(self, limit: int = 15) -> list[dict[str, Any]]:
        await self.ensure_tables()
        db = getattr(self.bot, "db", None)
        if db is None:
            return []
        rows = await db.fetchall(
            "SELECT id, component, severity, classification, status, recovery_attempts, last_observed_at "
            "FROM ops_incidents ORDER BY last_observed_at DESC LIMIT ?",
            (limit,),
        )
        return [dict(r) for r in rows]

    async def record_incident(self, component: str, severity: str, classification: str, evidence: str) -> str:
        await self.ensure_tables()
        db = getattr(self.bot, "db", None)
        if db is None:
            return ""
        now = datetime.now(timezone.utc).isoformat()
        existing = await db.fetchone(
            "SELECT id FROM ops_incidents WHERE component = ? AND classification = ? AND status = 'open'",
            (component, classification),
        )
        if existing:
            await db.execute("UPDATE ops_incidents SET last_observed_at = ? WHERE id = ?", (now, existing["id"]))
            return existing["id"]
        inc_id = secrets.token_hex(6)
        await db.execute(
            """
            INSERT INTO ops_incidents (id, component, severity, classification, evidence, status, recovery_attempts, first_detected_at, last_observed_at)
            VALUES (?, ?, ?, ?, ?, 'open', 0, ?, ?)
            """,
            (inc_id, component, severity, classification, evidence[:500], now, now),
        )
        return inc_id
