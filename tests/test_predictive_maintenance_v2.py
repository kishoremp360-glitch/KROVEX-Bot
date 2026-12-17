"""Tests for KROVEX Advanced System Intelligence & Predictive Maintenance V2."""

from __future__ import annotations

from pathlib import Path

from bot.services.predictive_maintenance import PredictiveMaintenanceService


def test_insufficient_data_anomaly_and_prediction_accuracy(tmp_path: Path) -> None:
    svc = PredictiveMaintenanceService(tmp_path / "pm.sqlite", min_samples=5)

    # Insufficient data handled honestly
    insuf = svc.predict_risk("command_latency_ms")
    assert insuf["status"] == "Insufficient data"

    # Ingest stable baseline with slight variance
    for v in (10.0, 12.0, 11.0, 13.0, 10.0, 12.0):
        assert svc.ingest_metric("command_latency_ms", v) is None

    # Spike triggers anomaly
    anom = svc.ingest_metric("command_latency_ms", 120.0)
    assert anom is not None
    assert anom["severity"] == "critical"

    # Prediction & outcome accuracy
    pred = svc.predict_risk("command_latency_ms", horizon_hours=24)
    assert pred["status"] == "ok"
    assert pred["method"] == "moving_average_trend"
    svc.record_outcome(pred["prediction_id"], occurred=True)

    acc = svc.get_accuracy_summary()
    assert acc["true_positives"] == 1
    assert acc["accuracy"] == 1.0
