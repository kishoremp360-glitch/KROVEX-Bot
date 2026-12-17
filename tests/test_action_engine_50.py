"""Tests for KROVEX 50 Action Commands Expansion & ActionEngineService."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from bot.cogs.arcade_actions.cog import ArcadeActionsCog
from bot.services.action_engine import ACTION_CATALOG, ActionCooldownError, ActionEngineService


def test_all_50_commands_registered_and_lifecycle(tmp_path: Path) -> None:
    assert len(ACTION_CATALOG) == 50
    cog = ArcadeActionsCog(SimpleNamespace())  # type: ignore[arg-type]
    assert len(cog.__cog_commands__) == 50

    eng = ActionEngineService(tmp_path / "action.sqlite")
    for idx, name in enumerate(ACTION_CATALOG):
        sess = eng.create_session("g1", name, host_id=100 + idx, now_ts=1000.0)
        assert sess["state"] == "ACTIVE"
        res1 = eng.complete_session("g1", sess["session_id"], winner_id=100 + idx, points=10)
        assert res1["reward_granted"] is True
        # Duplicate reward prevented
        res2 = eng.complete_session("g1", sess["session_id"], winner_id=100 + idx, points=10)
        assert res2["reward_granted"] is False

    # Cooldown enforced
    with pytest.raises(ActionCooldownError):
        eng.create_session("g1", "bonk", host_id=100, now_ts=1001.0)

    # Guild isolation
    with pytest.raises(ValueError):
        eng.complete_session("g2", sess["session_id"], winner_id=100)
