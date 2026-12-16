"""Tests for KROVEX Mention Alert Anti-Spam & Smart Burst Grouping."""

from __future__ import annotations

from bot.services.mention_burst import MentionBurstDetector, MentionEventRecord


def _evt(msg_id: int, ts: float, guild_id: int = 1, recipient_id: int = 10) -> MentionEventRecord:
    return MentionEventRecord(
        message_id=msg_id,
        guild_id=guild_id,
        channel_id=100,
        recipient_id=recipient_id,
        author_id=200,
        author_name="Tester",
        guild_name="KROVEX Guild",
        channel_name="general",
        jump_url=f"https://discord.com/channels/{guild_id}/100/{msg_id}",
        timestamp=ts,
    )


def test_normal_and_eight_messages_do_not_trigger_burst() -> None:
    det = MentionBurstDetector(threshold=9, window_seconds=10.0, cooldown_seconds=10.0)
    for i in range(1, 9):
        res = det.record_and_evaluate(_evt(i, 1000.0 + i * 0.5))
        assert res["action"] == "normal"


def test_nine_and_twenty_messages_trigger_burst_and_group() -> None:
    det = MentionBurstDetector(threshold=9, window_seconds=10.0, cooldown_seconds=10.0, max_links=5)
    results = [det.record_and_evaluate(_evt(i, 1000.0 + i * 0.2))["action"] for i in range(1, 21)]
    assert results[:8] == ["normal"] * 8
    assert results[8] == "burst_summary"
    assert all(r == "burst_buffered" for r in results[9:])


def test_duplicate_message_id_and_isolation() -> None:
    det = MentionBurstDetector(threshold=9, window_seconds=10.0)
    assert det.record_and_evaluate(_evt(555, 1000.0))["action"] == "normal"
    assert det.record_and_evaluate(_evt(555, 1001.0))["action"] == "duplicate"

    # Different message IDs with identical content are preserved
    assert det.record_and_evaluate(_evt(556, 1002.0))["action"] == "normal"

    # Different server / recipient isolated
    assert det.record_and_evaluate(_evt(555, 1002.0, guild_id=2))["action"] == "normal"
    assert det.record_and_evaluate(_evt(555, 1002.0, recipient_id=20))["action"] == "normal"


def test_burst_embed_links_and_title() -> None:
    det = MentionBurstDetector(threshold=9, window_seconds=10.0, max_links=3)
    events = [_evt(i, 1000.0 + i) for i in range(1, 10)]
    embed = det.build_burst_embed(events)
    assert embed.title == "⚡ MENTION BURST DETECTED"
    assert "9" in (embed.description or "")
    assert "Msg #1" in embed.fields[0].value
    assert "and 6 more" in embed.fields[0].value
