"""KROVEX Advanced System Intelligence & Predictive Maintenance V2."""

from __future__ import annotations

import math
import secrets
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional


class PredictiveMaintenanceService:
    """Evidence-based anomaly detection, trend prediction, and outcome accuracy service."""

    def __init__(self, db_path: Path, min_samples: int = 5) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.min_samples = max(3, int(min_samples))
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
                CREATE TABLE IF NOT EXISTS pm_metrics (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    metric_name TEXT NOT NULL,
                    value REAL NOT NULL,
                    recorded_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_pm_metrics ON pm_metrics(metric_name, id DESC);

                CREATE TABLE IF NOT EXISTS pm_anomalies (
                    anomaly_id TEXT PRIMARY KEY,
                    metric_name TEXT NOT NULL,
                    observed_value REAL NOT NULL,
                    baseline_mean REAL NOT NULL,
                    z_score REAL NOT NULL,
                    severity TEXT NOT NULL,
                    detected_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS pm_predictions (
                    prediction_id TEXT PRIMARY KEY,
                    metric_name TEXT NOT NULL,
                    predicted_risk TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    horizon_hours INTEGER NOT NULL,
                    method TEXT NOT NULL,
                    outcome TEXT NOT NULL DEFAULT 'pending',
                    created_at TEXT NOT NULL
                );
                """
            )

    def ingest_metric(self, metric_name: str, value: float) -> Optional[dict[str, Any]]:
        now = datetime.now(timezone.utc).isoformat()
        val = float(value)
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT value FROM pm_metrics WHERE metric_name = ? ORDER BY id DESC LIMIT 30",
                (metric_name,),
            ).fetchall()
            conn.execute(
                "INSERT INTO pm_metrics (metric_name, value, recorded_at) VALUES (?, ?, ?)",
                (metric_name, val, now),
            )
            if len(rows) < self.min_samples:
                return None

            vals = [float(r["value"]) for r in rows]
            mean = sum(vals) / len(vals)
            variance = sum((x - mean) ** 2 for x in vals) / len(vals)
            std = math.sqrt(variance)
            if std <= 1e-9:
                return None
            z = (val - mean) / std
            if z >= 2.0:
                a_id = f"anom_{secrets.token_hex(5)}"
                sev = "critical" if z >= 3.0 else "warning"
                conn.execute(
                    "INSERT INTO pm_anomalies (anomaly_id, metric_name, observed_value, baseline_mean, z_score, severity, detected_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (a_id, metric_name, val, round(mean, 2), round(z, 2), sev, now),
                )
                return {"anomaly_id": a_id, "metric_name": metric_name, "observed": val, "baseline_mean": round(mean, 2), "z_score": round(z, 2), "severity": sev}
        return None

    def predict_risk(self, metric_name: str, horizon_hours: int = 24) -> dict[str, Any]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT value FROM pm_metrics WHERE metric_name = ? ORDER BY id ASC LIMIT 50",
                (metric_name,),
            ).fetchall()
        if len(rows) < self.min_samples:
            return {"status": "Insufficient data", "metric_name": metric_name, "samples": len(rows), "required": self.min_samples}

        vals = [float(r["value"]) for r in rows]
        half = len(vals) // 2
        early_avg = sum(vals[:half]) / max(1, half)
        recent_avg = sum(vals[half:]) / max(1, len(vals) - half)
        rising = recent_avg > early_avg * 1.15
        risk = "elevated" if rising else "normal"
        confidence = round(min(0.95, 0.5 + len(vals) / 100.0), 2)

        pred_id = f"prd_{secrets.token_hex(5)}"
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO pm_predictions (prediction_id, metric_name, predicted_risk, confidence, horizon_hours, method, created_at) VALUES (?, ?, ?, ?, ?, 'moving_average_trend', ?)",
                (pred_id, metric_name, risk, confidence, horizon_hours, datetime.now(timezone.utc).isoformat()),
            )
        return {
            "prediction_id": pred_id,
            "status": "ok",
            "metric_name": metric_name,
            "predicted_risk": risk,
            "confidence": confidence,
            "horizon_hours": horizon_hours,
            "method": "moving_average_trend",
        }

    def record_outcome(self, prediction_id: str, occurred: bool) -> dict[str, Any]:
        outcome = "true_positive" if occurred else "false_positive"
        with self._connect() as conn:
            conn.execute("UPDATE pm_predictions SET outcome = ? WHERE prediction_id = ?", (outcome, prediction_id))
        return {"prediction_id": prediction_id, "outcome": outcome}

    def get_accuracy_summary(self) -> dict[str, Any]:
        with self._connect() as conn:
            tp = conn.execute("SELECT COUNT(*) FROM pm_predictions WHERE outcome = 'true_positive'").fetchone()[0]
            fp = conn.execute("SELECT COUNT(*) FROM pm_predictions WHERE outcome = 'false_positive'").fetchone()[0]
            pending = conn.execute("SELECT COUNT(*) FROM pm_predictions WHERE outcome = 'pending'").fetchone()[0]
        evaluated = tp + fp
        return {
            "evaluated": evaluated,
            "true_positives": tp,
            "false_positives": fp,
            "pending": pending,
            "accuracy": round(tp / evaluated, 4) if evaluated > 0 else None,
        }
