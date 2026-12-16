"""Tests for KROVEX Advanced Notification & Communication Hub V2."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest

from bot.services.notification_hub import (
    NotificationHubService,
    NotificationSecurityError,
)


@pytest.mark.asyncio
async def test_notification_delivery_grouping_and_read(tmp_path: Path) -> None:
    svc = NotificationHubService(tmp_path / "notif.sqlite", cooldown_seconds=300)

    res1 = await svc.send_notification(
        guild_id="g1",
        recipient_id=100,
        category="security",
        priority="high",
        title="Raid Alert @everyone",
        body="Suspicious join burst; token=secret123",
        dedupe_key="raid_g1",
        channels=["dashboard", "discord_dm"],
        delivery_fn=lambda ch, payload: False if ch == "discord_dm" else True,
    )
    assert res1["status"] == "sent"
    assert res1["deliveries"][0]["status"] == "delivered"
    assert res1["deliveries"][1]["status"] == "failed"

    # Duplicate within cooldown -> grouped
    res2 = await svc.send_notification(
        guild_id="g1",
        recipient_id=100,
        category="security",
        priority="high",
        title="Raid Alert",
        body="Another burst",
        dedupe_key="raid_g1",
    )
    assert res2["status"] == "grouped"
    assert res2["grouped_count"] == 2

    items = svc.list_notifications("g1", 100, unread_only=True)
    assert len(items) == 1
    assert "@everyone" not in items[0]["title"]
    assert "secret123" not in items[0]["body"]
    assert "[REDACTED]" in items[0]["body"]

    # Cross-server isolation
    assert svc.list_notifications("g2", 100) == []

    assert svc.mark_read("g1", 100, res1["notif_id"]) is True
    assert svc.list_notifications("g1", 100, unread_only=True) == []


@pytest.mark.asyncio
async def test_quiet_hours_and_critical_bypass(tmp_path: Path) -> None:
    svc = NotificationHubService(tmp_path / "notif.sqlite")
    svc.set_preferences("g1", 200, min_priority="normal", quiet_start_hour=22, quiet_end_hour=7)

    quiet_time = datetime(2026, 12, 16, 23, 30, tzinfo=timezone.utc)
    suppressed = await svc.send_notification(
        guild_id="g1",
        recipient_id=200,
        category="community",
        priority="normal",
        title="Milestone",
        body="100 members",
        now=quiet_time,
    )
    assert suppressed["status"] == "suppressed"
    assert suppressed["reason"] == "quiet_hours"

    critical = await svc.send_notification(
        guild_id="g1",
        recipient_id=200,
        category="security",
        priority="critical",
        title="Emergency",
        body="Nuke attempt",
        now=quiet_time,
    )
    assert critical["status"] == "sent"


def test_webhook_ssrf_validation(tmp_path: Path) -> None:
    svc = NotificationHubService(tmp_path / "notif.sqlite")
    assert svc.validate_webhook_url("https://discord.com/api/webhooks/123/abc") == "https://discord.com/api/webhooks/123/abc"

    for bad in ("http://discord.com/hook", "https://localhost/hook", "https://127.0.0.1/hook", "https://169.254.169.254/latest"):
        with pytest.raises(NotificationSecurityError):
            svc.validate_webhook_url(bad)
