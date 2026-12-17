"""Tests for KROVEX Advanced Multi-Server Network Management V2."""

from __future__ import annotations

from pathlib import Path

from bot.services.network_manager import NetworkManagerService


def test_server_sync_departure_and_bulk_failure_isolation(tmp_path: Path) -> None:
    svc = NetworkManagerService(tmp_path / "net.sqlite")
    svc.sync_server("g1", "Alpha", member_count=50)
    svc.sync_server("g2", "Beta", member_count=120)
    svc.mark_departed("g1")

    active = svc.list_servers(status="active", sort_by_members=True)
    assert len(active) == 1
    assert active[0]["guild_id"] == "g2"

    # Dry-run
    dry = svc.execute_bulk_operation("diag", ["g1", "g2"], actor_id=100, handler=lambda g: None, dry_run=True)
    assert all(r["status"] == "dry_run_ok" for r in dry["results"])

    # Failure on g1 does not abort g2
    def _handler(gid: str) -> None:
        if gid == "g1":
            raise RuntimeError("Missing permissions")

    res = svc.execute_bulk_operation("diag", ["g1", "g2"], actor_id=100, handler=_handler, dry_run=False)
    assert res["results"][0]["status"] == "failed"
    assert res["results"][1]["status"] == "success"
