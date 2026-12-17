"""KROVEX UNO Multiplayer Game Engine."""

from __future__ import annotations

import json
import secrets
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

COLORS = ("Red", "Blue", "Green", "Yellow")
CARD_POINTS = {
    "Skip": 20,
    "Reverse": 20,
    "Draw Two": 20,
    "Wild": 50,
    "Wild Draw Four": 50,
}


class UnoError(Exception):
    """Base error for UNO gameplay and lobby validation."""


def build_standard_deck() -> list[dict[str, str]]:
    """Build the standard 108-card UNO deck with unique card IDs."""
    deck: list[dict[str, str]] = []
    idx = 0
    for color in COLORS:
        deck.append({"id": f"c_{idx}", "color": color, "value": "0"})
        idx += 1
        for num in [str(n) for n in range(1, 10)] + ["Skip", "Reverse", "Draw Two"]:
            for _ in range(2):
                deck.append({"id": f"c_{idx}", "color": color, "value": num})
                idx += 1
    for _ in range(4):
        deck.append({"id": f"c_{idx}", "color": "Wild", "value": "Wild"})
        idx += 1
        deck.append({"id": f"c_{idx}", "color": "Wild", "value": "Wild Draw Four"})
        idx += 1
    return deck


def score_hand(hand: list[dict[str, str]]) -> int:
    total = 0
    for c in hand:
        v = c["value"]
        total += CARD_POINTS[v] if v in CARD_POINTS else int(v)
    return total


class UnoEngineService:
    """SQLite-backed 2-6 player UNO game engine."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._rng = secrets.SystemRandom()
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
                CREATE TABLE IF NOT EXISTS uno_sessions (
                    session_id TEXT PRIMARY KEY,
                    guild_id TEXT NOT NULL,
                    host_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    state_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )

    def _save(self, session_id: str, guild_id: str, host_id: str, status: str, state: dict[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO uno_sessions (session_id, guild_id, host_id, status, state_json, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                (session_id, str(guild_id), str(host_id), status, json.dumps(state), datetime.now(timezone.utc).isoformat()),
            )

    def get_session(self, guild_id: str, session_id: str) -> dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM uno_sessions WHERE guild_id = ? AND session_id = ?", (str(guild_id), session_id)).fetchone()
        if not row:
            raise UnoError("UNO session not found in this server.")
        state = json.loads(row["state_json"])
        state["status"] = row["status"]
        return state

    def create_lobby(self, guild_id: str, host_id: int) -> dict[str, Any]:
        sid = f"uno_{secrets.token_hex(5)}"
        state: dict[str, Any] = {
            "session_id": sid,
            "guild_id": str(guild_id),
            "host_id": str(host_id),
            "players": [str(host_id)],
            "invited": [],
            "hands": {},
            "deck": [],
            "discard": [],
            "active_color": "",
            "turn_idx": 0,
            "direction": 1,
            "uno_declared": [],
            "winner_id": None,
            "winning_score": 0,
        }
        self._save(sid, guild_id, str(host_id), "WAITING", state)
        state["status"] = "WAITING"
        return state

    def join_lobby(self, guild_id: str, session_id: str, user_id: int) -> dict[str, Any]:
        st = self.get_session(guild_id, session_id)
        if st["status"] != "WAITING":
            raise UnoError("Game already started or closed.")
        uid = str(user_id)
        if uid in st["players"]:
            raise UnoError("Player already in lobby.")
        if len(st["players"]) >= 6:
            raise UnoError("Lobby is full (max 6 players).")
        st["players"].append(uid)
        self._save(session_id, guild_id, st["host_id"], "WAITING", st)
        return st

    def start_game(self, guild_id: str, session_id: str, actor_id: int) -> dict[str, Any]:
        st = self.get_session(guild_id, session_id)
        if str(actor_id) != st["host_id"]:
            raise UnoError("Only the host can start the game.")
        if len(st["players"]) < 2:
            raise UnoError("At least 2 players are required to start.")
        deck = build_standard_deck()
        self._rng.shuffle(deck)
        hands: dict[str, list[dict[str, str]]] = {p: [] for p in st["players"]}
        for _ in range(7):
            for p in st["players"]:
                hands[p].append(deck.pop())
        # Ensure starting discard is a numbered card
        top = deck.pop()
        while top["color"] == "Wild":
            deck.insert(0, top)
            top = deck.pop()
        st["deck"] = deck
        st["discard"] = [top]
        st["hands"] = hands
        st["active_color"] = top["color"]
        st["turn_idx"] = 0
        st["direction"] = 1
        self._save(session_id, guild_id, st["host_id"], "ACTIVE", st)
        st["status"] = "ACTIVE"
        return st

    def _draw_cards(self, st: dict[str, Any], player_id: str, count: int) -> None:
        for _ in range(count):
            if not st["deck"] and len(st["discard"]) > 1:
                top = st["discard"].pop()
                st["deck"] = st["discard"]
                self._rng.shuffle(st["deck"])
                st["discard"] = [top]
            if st["deck"]:
                st["hands"][player_id].append(st["deck"].pop())

    def _advance_turn(self, st: dict[str, Any], steps: int = 1) -> None:
        n = len(st["players"])
        st["turn_idx"] = (st["turn_idx"] + st["direction"] * steps) % n

    def play_card(self, guild_id: str, session_id: str, user_id: int, card_id: str, chosen_color: Optional[str] = None) -> dict[str, Any]:
        st = self.get_session(guild_id, session_id)
        if st["status"] != "ACTIVE":
            raise UnoError("Game is not active.")
        uid = str(user_id)
        if st["players"][st["turn_idx"]] != uid:
            raise UnoError("It is not your turn.")

        hand = st["hands"][uid]
        card = next((c for c in hand if c["id"] == card_id), None)
        if not card:
            raise UnoError("Card not in your hand.")

        top = st["discard"][-1]
        if card["color"] != "Wild" and card["color"] != st["active_color"] and card["value"] != top["value"]:
            raise UnoError("Card does not match active color or value.")

        hand.remove(card)
        st["discard"].append(card)
        st["active_color"] = chosen_color if (card["color"] == "Wild" and chosen_color in COLORS) else (st["active_color"] if card["color"] == "Wild" else card["color"])

        if len(hand) == 0:
            st["winner_id"] = uid
            st["winning_score"] = sum(score_hand(h) for pid, h in st["hands"].items() if pid != uid)
            self._save(session_id, guild_id, st["host_id"], "COMPLETED", st)
            st["status"] = "COMPLETED"
            return st

        val = card["value"]
        if val == "Reverse":
            if len(st["players"]) == 2:
                self._advance_turn(st, steps=2)
            else:
                st["direction"] *= -1
                self._advance_turn(st, steps=1)
        elif val == "Skip":
            self._advance_turn(st, steps=2)
        elif val == "Draw Two":
            self._advance_turn(st, steps=1)
            victim = st["players"][st["turn_idx"]]
            self._draw_cards(st, victim, 2)
            self._advance_turn(st, steps=1)
        elif val == "Wild Draw Four":
            self._advance_turn(st, steps=1)
            victim = st["players"][st["turn_idx"]]
            self._draw_cards(st, victim, 4)
            self._advance_turn(st, steps=1)
        else:
            self._advance_turn(st, steps=1)

        self._save(session_id, guild_id, st["host_id"], "ACTIVE", st)
        return st

    def declare_uno(self, guild_id: str, session_id: str, user_id: int) -> dict[str, Any]:
        st = self.get_session(guild_id, session_id)
        uid = str(user_id)
        if len(st["hands"].get(uid, [])) != 1:
            raise UnoError("You can only declare UNO with 1 card remaining.")
        if uid not in st["uno_declared"]:
            st["uno_declared"].append(uid)
        self._save(session_id, guild_id, st["host_id"], st["status"], st)
        return st

    def catch_missed_uno(self, guild_id: str, session_id: str, target_id: int) -> dict[str, Any]:
        st = self.get_session(guild_id, session_id)
        tid = str(target_id)
        if len(st["hands"].get(tid, [])) == 1 and tid not in st["uno_declared"]:
            self._draw_cards(st, tid, 2)
            self._save(session_id, guild_id, st["host_id"], st["status"], st)
            return {"caught": True, "penalty_cards": 2}
        return {"caught": False, "penalty_cards": 0}
