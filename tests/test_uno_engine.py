"""Tests for KROVEX UNO Multiplayer Game Engine."""

from __future__ import annotations

from pathlib import Path

import pytest

from bot.services.uno_engine import UnoEngineService, UnoError, build_standard_deck


def test_standard_108_deck_and_six_player_deal(tmp_path: Path) -> None:
    deck = build_standard_deck()
    assert len(deck) == 108

    svc = UnoEngineService(tmp_path / "uno.sqlite")
    st = svc.create_lobby("g1", host_id=1)
    sid = st["session_id"]
    for uid in range(2, 7):
        svc.join_lobby("g1", sid, uid)

    with pytest.raises(UnoError):
        svc.join_lobby("g1", sid, 7)

    started = svc.start_game("g1", sid, actor_id=1)
    assert started["status"] == "ACTIVE"
    assert all(len(started["hands"][str(u)]) == 7 for u in range(1, 7))


def test_uno_special_cards_turn_enforcement_and_win(tmp_path: Path) -> None:
    svc = UnoEngineService(tmp_path / "uno.sqlite")
    st = svc.create_lobby("g1", host_id=1)
    sid = st["session_id"]
    svc.join_lobby("g1", sid, 2)
    started = svc.start_game("g1", sid, actor_id=1)

    # Inject deterministic hands for testing special cards & win
    started["active_color"] = "Red"
    started["discard"] = [{"id": "top", "color": "Red", "value": "5"}]
    started["hands"]["1"] = [
        {"id": "p1_dt", "color": "Red", "value": "Draw Two"},
        {"id": "p1_win", "color": "Wild", "value": "Wild"},
    ]
    started["hands"]["2"] = [{"id": "p2_1", "color": "Blue", "value": "9"}]
    svc._save(sid, "g1", "1", "ACTIVE", started)

    # Unauthorized turn rejected
    with pytest.raises(UnoError):
        svc.play_card("g1", sid, user_id=2, card_id="p2_1")

    # Player 1 plays Draw Two -> Player 2 draws 2 cards and loses turn
    after_dt = svc.play_card("g1", sid, user_id=1, card_id="p1_dt")
    assert len(after_dt["hands"]["2"]) == 3
    assert after_dt["players"][after_dt["turn_idx"]] == "1"

    # Player 1 declares UNO with 1 card
    svc.declare_uno("g1", sid, user_id=1)
    assert svc.catch_missed_uno("g1", sid, target_id=1)["caught"] is False

    # Player 1 plays final Wild card and wins
    won = svc.play_card("g1", sid, user_id=1, card_id="p1_win", chosen_color="Green")
    assert won["status"] == "COMPLETED"
    assert won["winner_id"] == "1"
    assert won["winning_score"] > 0
