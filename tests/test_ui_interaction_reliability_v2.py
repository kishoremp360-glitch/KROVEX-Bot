"""Tests for KROVEX Global Discord UI & Interaction Reliability V2."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock

import discord
import pytest

from bot.utils.ui_reliability import (
    InteractionDebounce,
    safe_defer,
    safe_respond,
    validate_button_spec,
    validate_select_options,
)


def test_select_options_and_button_limits() -> None:
    opts = [
        discord.SelectOption(label="A" * 150, value="v" * 150, description="d" * 150, emoji="invalid_ascii")
        for _ in range(30)
    ]
    validated = validate_select_options(opts)
    assert len(validated) == 25
    assert len(validated[0].label) == 100
    assert len(validated[0].value) == 100
    assert len(validated[0].description or "") == 100
    assert validated[0].emoji is None

    assert validate_select_options([])[0].value == "none"
    lbl, cid = validate_button_spec("B" * 100, "C" * 120)
    assert len(lbl or "") == 80
    assert len(cid or "") == 100


@pytest.mark.asyncio
async def test_safe_respond_double_ack_and_debounce() -> None:
    # Already done -> uses followup
    inter_done = SimpleNamespace(
        id=1,
        response=SimpleNamespace(is_done=lambda: True, send_message=AsyncMock()),
        followup=SimpleNamespace(send=AsyncMock()),
    )
    assert await safe_respond(inter_done, "hi") is True  # type: ignore[arg-type]
    inter_done.followup.send.assert_awaited_once()
    inter_done.response.send_message.assert_not_awaited()

    # Expired NotFound -> returns False gracefully
    inter_expired = SimpleNamespace(
        id=2,
        response=SimpleNamespace(is_done=lambda: False, defer=AsyncMock(side_effect=discord.NotFound(SimpleNamespace(status=404, reason="Not Found"), "Unknown interaction"))),
    )
    assert await safe_defer(inter_expired) is False  # type: ignore[arg-type]

    # Debounce
    deb = InteractionDebounce(cooldown_seconds=2.0)
    assert deb.allow(100, "btn_1", now_ts=10.0) is True
    assert deb.allow(100, "btn_1", now_ts=11.0) is False
    assert deb.allow(100, "btn_1", now_ts=12.5) is True
