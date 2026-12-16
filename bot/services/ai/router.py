from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any, Optional

DEFAULT_MODELS = [
    {"model_id": "llama-3.3-70b-versatile", "provider": "groq", "priority": 100, "context_limit": 32768, "timeout_s": 20, "enabled": 1},
    {"model_id": "llama-3.1-8b-instant", "provider": "groq", "priority": 80, "context_limit": 16384, "timeout_s": 12, "enabled": 1},
    {"model_id": "gemini-2.5-flash", "provider": "gemini", "priority": 70, "context_limit": 65536, "timeout_s": 20, "enabled": 1},
]


class MultiModelAIRouter:
    """Centralized multi-model AI router with SQLite registry, fallback, and usage tracking."""

    def __init__(self, db: Any = None) -> None:
        self.db = db
        self._ready = False
        self._failures: dict[str, int] = {}

    async def ensure_tables(self) -> None:
        if self._ready or self.db is None:
            return
        await self.db.execute(
            """
            CREATE TABLE IF NOT EXISTS ai_model_registry (
                model_id TEXT PRIMARY KEY,
                provider TEXT NOT NULL,
                priority INTEGER NOT NULL DEFAULT 50,
                context_limit INTEGER NOT NULL DEFAULT 16384,
                timeout_s INTEGER NOT NULL DEFAULT 20,
                enabled INTEGER NOT NULL DEFAULT 1
            )
            """
        )
        await self.db.execute(
            """
            CREATE TABLE IF NOT EXISTS ai_usage_metrics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                model_id TEXT NOT NULL,
                task TEXT NOT NULL,
                success INTEGER NOT NULL,
                latency_ms INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            )
            """
        )
        for m in DEFAULT_MODELS:
            await self.db.execute(
                """
                INSERT OR IGNORE INTO ai_model_registry (model_id, provider, priority, context_limit, timeout_s, enabled)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (m["model_id"], m["provider"], m["priority"], m["context_limit"], m["timeout_s"], m["enabled"]),
            )
        self._ready = True

    def _provider_configured(self, provider: str) -> bool:
        if provider == "groq":
            return bool(os.getenv("GROQ_API_KEY"))
        if provider == "gemini":
            return bool(os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY"))
        return False

    async def get_overview(self) -> dict[str, Any]:
        await self.ensure_tables()
        models = await self.db.fetchall("SELECT * FROM ai_model_registry ORDER BY priority DESC") if self.db else DEFAULT_MODELS
        stats = (
            await self.db.fetchall(
                "SELECT model_id, COUNT(*) AS requests, SUM(CASE WHEN success = 0 THEN 1 ELSE 0 END) AS failures, "
                "ROUND(AVG(latency_ms), 1) AS avg_latency_ms FROM ai_usage_metrics GROUP BY model_id"
            )
            if self.db
            else []
        )
        return {
            "models": [
                {
                    **dict(m),
                    "enabled": bool(m["enabled"]),
                    "provider_configured": self._provider_configured(m["provider"]),
                    "circuit_open": self._failures.get(m["model_id"], 0) >= 3,
                }
                for m in models
            ],
            "usage": [dict(s) for s in stats],
        }

    async def set_model_enabled(self, model_id: str, enabled: bool) -> None:
        await self.ensure_tables()
        if self.db is not None:
            await self.db.execute("UPDATE ai_model_registry SET enabled = ? WHERE model_id = ?", (1 if enabled else 0, model_id))

    async def select_candidates(self, task: str = "general") -> list[dict[str, Any]]:
        overview = await self.get_overview()
        return [
            m for m in overview["models"]
            if m["enabled"] and m["provider_configured"] and not m["circuit_open"]
        ]

    async def record_usage(self, model_id: str, task: str, success: bool, latency_ms: int) -> None:
        await self.ensure_tables()
        if success:
            self._failures[model_id] = 0
        else:
            self._failures[model_id] = self._failures.get(model_id, 0) + 1
        if self.db is not None:
            await self.db.execute(
                "INSERT INTO ai_usage_metrics (model_id, task, success, latency_ms, created_at) VALUES (?, ?, ?, ?, ?)",
                (model_id, task, 1 if success else 0, max(0, int(latency_ms)), datetime.now(timezone.utc).isoformat()),
            )
