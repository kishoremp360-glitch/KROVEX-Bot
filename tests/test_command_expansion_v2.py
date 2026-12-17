"""Tests for KROVEX V2SuiteCog command expansion."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from bot.cogs.v2_suite.cog import V2SuiteCog


@pytest.mark.asyncio
async def test_perf_owner_only_and_kb_lookup() -> None:
    bot = SimpleNamespace(config=SimpleNamespace(owner_ids=[100]), latency=0.042)
    cog = V2SuiteCog(bot)  # type: ignore[arg-type]

    # Non-owner denied
    ctx_user = SimpleNamespace(author=SimpleNamespace(id=999), send=AsyncMock())
    await cog.perf_status.callback(cog, ctx_user)  # type: ignore[arg-type]
    assert "Owner-only" in ctx_user.send.call_args.args[0]

    # Owner allowed
    ctx_owner = SimpleNamespace(author=SimpleNamespace(id=100), send=AsyncMock())
    await cog.perf_status.callback(cog, ctx_owner)  # type: ignore[arg-type]
    assert ctx_owner.send.call_args.kwargs["ephemeral"] is True

    # KB lookup
    await cog.kb_lookup.callback(cog, ctx_user, query="nonexistent_xyz")  # type: ignore[arg-type]
    assert ctx_user.send.call_count == 2
