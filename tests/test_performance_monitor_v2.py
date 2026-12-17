"""Tests for KROVEX Advanced System Performance & Resource Optimization V2."""

from __future__ import annotations

from pathlib import Path

from bot.services.performance_monitor import PerformanceMonitorService


def test_metric_collection_p95_and_slow_profiler(tmp_path: Path) -> None:
    svc = PerformanceMonitorService(tmp_path / "perf.sqlite", slow_threshold_ms=200.0, alert_cooldown_seconds=60)

    for d in (10.0, 20.0, 30.0, 40.0, 250.0):
        svc.record_timing("command", "ban", d, success=True)
    svc.record_timing("command", "ban", 50.0, success=False)

    stats = svc.get_operation_stats("command", "ban")
    assert stats["count"] == 6
    assert stats["p95_ms"] == 250.0
    assert stats["failure_rate"] == round(1 / 6, 4)

    recs = svc.get_recommendations()
    assert len(recs) == 1
    assert recs[0]["component"] == "command"
    assert recs[0]["operation"] == "ban"


def test_alert_cooldown_and_system_overview(tmp_path: Path) -> None:
    svc = PerformanceMonitorService(tmp_path / "perf.sqlite", alert_cooldown_seconds=60)
    assert svc.should_emit_alert("lag", now_ts=100.0) is True
    assert svc.should_emit_alert("lag", now_ts=120.0) is False
    assert svc.should_emit_alert("lag", now_ts=161.0) is True

    overview = svc.get_system_overview(gateway_latency_ms=42.5)
    assert overview["gateway_latency_ms"] == 42.5
    assert overview["uptime_seconds"] >= 0.0
