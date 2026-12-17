"""KROVEX Advanced System Performance & Resource Optimization V2."""

from __future__ import annotations

import math
import os
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional


class PerformanceMonitorService:
    """Centralized, bounded-storage performance monitor, profiler, and optimization engine."""

    def __init__(
        self,
        db_path: Path,
        slow_threshold_ms: float = 500.0,
        alert_cooldown_seconds: int = 300,
    ) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.slow_threshold_ms = float(slow_threshold_ms)
        self.alert_cooldown_seconds = max(1, int(alert_cooldown_seconds))
        self._start_time = time.monotonic()
        self._last_alert_at: dict[str, float] = {}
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
                CREATE TABLE IF NOT EXISTS perf_samples (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    component TEXT NOT NULL,
                    operation TEXT NOT NULL,
                    duration_ms REAL NOT NULL,
                    success INTEGER NOT NULL DEFAULT 1,
                    recorded_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_perf_comp ON perf_samples(component, operation, recorded_at DESC);

                CREATE TABLE IF NOT EXISTS perf_findings (
                    finding_key TEXT PRIMARY KEY,
                    component TEXT NOT NULL,
                    operation TEXT NOT NULL,
                    max_ms REAL NOT NULL,
                    threshold_ms REAL NOT NULL,
                    severity TEXT NOT NULL,
                    occurrence_count INTEGER NOT NULL DEFAULT 1,
                    recommended_action TEXT NOT NULL,
                    first_observed TEXT NOT NULL,
                    last_observed TEXT NOT NULL
                );
                """
            )

    def record_timing(self, component: str, operation: str, duration_ms: float, success: bool = True) -> None:
        now = datetime.now(timezone.utc).isoformat()
        dur = max(0.0, float(duration_ms))
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO perf_samples (component, operation, duration_ms, success, recorded_at) VALUES (?, ?, ?, ?, ?)",
                (component, operation, dur, 1 if success else 0, now),
            )
            if dur >= self.slow_threshold_ms:
                key = f"{component}:{operation}"
                sev = "critical" if dur >= self.slow_threshold_ms * 3 else "warning"
                rec = f"Investigate {component}.{operation}; consider caching, indexing, or async offloading."
                existing = conn.execute("SELECT occurrence_count, max_ms FROM perf_findings WHERE finding_key = ?", (key,)).fetchone()
                if existing:
                    conn.execute(
                        "UPDATE perf_findings SET occurrence_count = occurrence_count + 1, max_ms = ?, severity = ?, last_observed = ? WHERE finding_key = ?",
                        (max(float(existing["max_ms"]), dur), sev, now, key),
                    )
                else:
                    conn.execute(
                        """
                        INSERT INTO perf_findings
                        (finding_key, component, operation, max_ms, threshold_ms, severity, occurrence_count, recommended_action, first_observed, last_observed)
                        VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?, ?)
                        """,
                        (key, component, operation, dur, self.slow_threshold_ms, sev, rec, now, now),
                    )

    def get_operation_stats(self, component: str, operation: Optional[str] = None) -> dict[str, Any]:
        with self._connect() as conn:
            if operation:
                rows = conn.execute(
                    "SELECT duration_ms, success FROM perf_samples WHERE component = ? AND operation = ? ORDER BY duration_ms ASC",
                    (component, operation),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT duration_ms, success FROM perf_samples WHERE component = ? ORDER BY duration_ms ASC",
                    (component,),
                ).fetchall()
        if not rows:
            return {"count": 0, "avg_ms": 0.0, "median_ms": 0.0, "p95_ms": 0.0, "failure_rate": 0.0}
        durs = [float(r["duration_ms"]) for r in rows]
        n = len(durs)
        failures = sum(1 for r in rows if not r["success"])
        p95_idx = min(n - 1, max(0, math.ceil(0.95 * n) - 1))
        return {
            "count": n,
            "avg_ms": round(sum(durs) / n, 2),
            "median_ms": round(durs[n // 2], 2),
            "p95_ms": round(durs[p95_idx], 2),
            "failure_rate": round(failures / n, 4),
        }

    def get_system_overview(self, gateway_latency_ms: Optional[float] = None) -> dict[str, Any]:
        cpu_pct: Any = "Unavailable"
        mem_mb: Any = "Unavailable"
        try:
            import psutil  # type: ignore
            proc = psutil.Process(os.getpid())
            cpu_pct = round(proc.cpu_percent(interval=None), 2)
            mem_mb = round(proc.memory_info().rss / (1024 * 1024), 2)
        except Exception:
            pass
        return {
            "uptime_seconds": round(time.monotonic() - self._start_time, 1),
            "gateway_latency_ms": gateway_latency_ms if gateway_latency_ms is not None else "Unavailable",
            "process_cpu_percent": cpu_pct,
            "process_memory_mb": mem_mb,
        }

    def get_recommendations(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM perf_findings ORDER BY occurrence_count DESC, max_ms DESC LIMIT 20").fetchall()
        return [dict(r) for r in rows]

    def should_emit_alert(self, alert_key: str, now_ts: Optional[float] = None) -> bool:
        now = now_ts if now_ts is not None else time.monotonic()
        last = self._last_alert_at.get(alert_key)
        if last is not None and (now - last) < self.alert_cooldown_seconds:
            return False
        self._last_alert_at[alert_key] = now
        return True
