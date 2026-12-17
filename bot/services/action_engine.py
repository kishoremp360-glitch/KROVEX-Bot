"""KROVEX Action Engine — Shared Session, Cooldown, Inventory, and Progression Service."""

from __future__ import annotations

import json
import random
import secrets
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

ACTION_CATALOG: dict[str, dict[str, Any]] = {
    # Category A — Interactive Member Actions
    "bonk": {"category": "Interactive", "desc": "Send a playful cartoon bonk card.", "cooldown": 5},
    "highfive": {"category": "Interactive", "desc": "Send a high-five request.", "cooldown": 5},
    "mirror": {"category": "Interactive", "desc": "Two-player copycat sequence challenge.", "cooldown": 10},
    "bodyguard": {"category": "Interactive", "desc": "VIP & bodyguard protection challenge.", "cooldown": 10},
    "clone": {"category": "Interactive", "desc": "Generate and collect a fictional clone.", "cooldown": 15},
    "duetdance": {"category": "Interactive", "desc": "Synchronized button dance challenge.", "cooldown": 10},
    # Category B — Arcade & Competitive Games
    "pinball": {"category": "Arcade", "desc": "Simulated pinball with button bumpers.", "cooldown": 5},
    "stack": {"category": "Arcade", "desc": "Timing-based block stacking game.", "cooldown": 5},
    "maze": {"category": "Arcade", "desc": "Navigate a randomized directional maze.", "cooldown": 10},
    "tower": {"category": "Arcade", "desc": "Build a tower with timed reactions.", "cooldown": 5},
    "minigolf": {"category": "Arcade", "desc": "Turn-based randomized mini-golf.", "cooldown": 10},
    "basket": {"category": "Arcade", "desc": "Basketball shooting accuracy challenge.", "cooldown": 5},
    "penalty": {"category": "Arcade", "desc": "Two-player penalty shootout.", "cooldown": 10},
    "dodge": {"category": "Arcade", "desc": "Obstacle-dodging timed button game.", "cooldown": 5},
    "memoryrace": {"category": "Arcade", "desc": "Symbol sequence memory race.", "cooldown": 10},
    "combo": {"category": "Arcade", "desc": "Reaction combo multiplier challenge.", "cooldown": 5},
    # Category C — Server-Wide Action Events
    "blackoutgame": {"category": "ServerEvent", "desc": "Timed blackout system-restore puzzle.", "cooldown": 20},
    "supplydrop": {"category": "ServerEvent", "desc": "Race to claim a temporary supply drop.", "cooldown": 15},
    "airdrop": {"category": "ServerEvent", "desc": "Team-based resource collection event.", "cooldown": 20},
    "evacuation": {"category": "ServerEvent", "desc": "Select safe zones before countdown ends.", "cooldown": 20},
    "meteorfall": {"category": "ServerEvent", "desc": "Multi-round meteor-avoidance challenge.", "cooldown": 20},
    "poweroutage": {"category": "ServerEvent", "desc": "Cooperative power station puzzle.", "cooldown": 20},
    "infectionround": {"category": "ServerEvent", "desc": "Multiplayer voluntary tag rounds.", "cooldown": 20},
    "capture": {"category": "ServerEvent", "desc": "Team capture-point scoring game.", "cooldown": 20},
    "payload": {"category": "ServerEvent", "desc": "Escort or defend a fictional payload.", "cooldown": 20},
    "treasuredrop": {"category": "ServerEvent", "desc": "Clue-based temporary treasure event.", "cooldown": 20},
    # Category D — Chaos & Random Interactions
    "gravity": {"category": "Chaos", "desc": "Timed gravity-shift survival choice.", "cooldown": 10},
    "reverseworld": {"category": "Chaos", "desc": "Reversed controls & scoring round.", "cooldown": 10},
    "mimic": {"category": "Chaos", "desc": "Fictional mimic copies your last action.", "cooldown": 10},
    "dimensionrift": {"category": "Chaos", "desc": "Randomized rules & rift challenge.", "cooldown": 15},
    "mutationevent": {"category": "Chaos", "desc": "Group fictional trait mutation.", "cooldown": 15},
    "spellbattle": {"category": "Chaos", "desc": "Turn-based magical spell duel.", "cooldown": 10},
    "traproom": {"category": "Chaos", "desc": "Choose among doors, traps, and loot.", "cooldown": 10},
    "meteorescape": {"category": "Chaos", "desc": "Timed choices to escape a meteor.", "cooldown": 10},
    "powerup": {"category": "Chaos", "desc": "Activate a temporary game ability.", "cooldown": 10},
    "randomizer": {"category": "Chaos", "desc": "Random action challenge.", "cooldown": 10},
    # Category E — Virtual World & Pet Actions
    "adventure": {"category": "VirtualWorld", "desc": "Persistent text-based adventure.", "cooldown": 10},
    "battlepet": {"category": "VirtualWorld", "desc": "Challenge another player's virtual pet.", "cooldown": 10},
    "pettraining": {"category": "VirtualWorld", "desc": "Train your virtual pet attributes.", "cooldown": 10},
    "craft": {"category": "VirtualWorld", "desc": "Combine inventory items into gear.", "cooldown": 10},
    "upgrade": {"category": "VirtualWorld", "desc": "Upgrade virtual equipment.", "cooldown": 10},
    "dungeon": {"category": "VirtualWorld", "desc": "Cooperative multiplayer dungeon.", "cooldown": 15},
    # Category F — Social & Party Actions
    "truth": {"category": "Party", "desc": "Opt-in safe truth challenge.", "cooldown": 5},
    "dare": {"category": "Party", "desc": "Harmless opt-in dare challenge.", "cooldown": 5},
    "reactionbattle": {"category": "Party", "desc": "Fastest-button reaction battle.", "cooldown": 5},
    "secretvote": {"category": "Party", "desc": "Anonymous opt-in group vote.", "cooldown": 10},
    "partnerchallenge": {"category": "Party", "desc": "Cooperative two-player challenge.", "cooldown": 10},
    "guesswho": {"category": "Party", "desc": "Mystery identity guessing game.", "cooldown": 10},
    # Category G — Event Management & Launcher
    "eventarena": {"category": "Event", "desc": "Scheduled competition arena.", "cooldown": 15},
    "arcade": {"category": "Event", "desc": "Interactive KROVEX mini-game launcher.", "cooldown": 5},
}


class ActionCooldownError(Exception):
    """Raised when a user invokes an action within its cooldown."""


class ActionEngineService:
    """Centralized game session, cooldown, progression, and reward service."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._cooldowns: dict[tuple[str, int, str], float] = {}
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
                CREATE TABLE IF NOT EXISTS action_sessions (
                    session_id TEXT PRIMARY KEY,
                    guild_id TEXT NOT NULL,
                    action_name TEXT NOT NULL,
                    host_id TEXT NOT NULL,
                    state TEXT NOT NULL,
                    participants_json TEXT NOT NULL,
                    reward_claimed INTEGER NOT NULL DEFAULT 0,
                    score INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_action_guild ON action_sessions(guild_id, state);

                CREATE TABLE IF NOT EXISTS action_stats (
                    guild_id TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    wins INTEGER NOT NULL DEFAULT 0,
                    games_played INTEGER NOT NULL DEFAULT 0,
                    points INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (guild_id, user_id)
                );
                """
            )

    def create_session(
        self,
        guild_id: str,
        action_name: str,
        host_id: int,
        now_ts: Optional[float] = None,
    ) -> dict[str, Any]:
        if action_name not in ACTION_CATALOG:
            raise ValueError(f"Unknown action: {action_name}")
        cd = ACTION_CATALOG[action_name]["cooldown"]
        now = now_ts if now_ts is not None else time.monotonic()
        key = (str(guild_id), host_id, action_name)
        last = self._cooldowns.get(key)
        if last is not None and (now - last) < cd:
            raise ActionCooldownError(f"Cooldown active for /{action_name}.")
        self._cooldowns[key] = now

        sid = f"act_{secrets.token_hex(5)}"
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO action_sessions (session_id, guild_id, action_name, host_id, state, participants_json, created_at) VALUES (?, ?, ?, ?, 'ACTIVE', ?, ?)",
                (sid, str(guild_id), action_name, str(host_id), json.dumps([str(host_id)]), datetime.now(timezone.utc).isoformat()),
            )
        return {"session_id": sid, "guild_id": str(guild_id), "action_name": action_name, "state": "ACTIVE"}

    def complete_session(self, guild_id: str, session_id: str, winner_id: int, points: int = 10) -> dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM action_sessions WHERE guild_id = ? AND session_id = ?", (str(guild_id), session_id)).fetchone()
            if not row:
                raise ValueError("Session not found in this server.")
            if row["reward_claimed"]:
                return {"session_id": session_id, "state": row["state"], "reward_granted": False}
            conn.execute(
                "UPDATE action_sessions SET state = 'COMPLETED', reward_claimed = 1, score = ? WHERE session_id = ?",
                (points, session_id),
            )
            conn.execute(
                """
                INSERT INTO action_stats (guild_id, user_id, wins, games_played, points)
                VALUES (?, ?, 1, 1, ?)
                ON CONFLICT(guild_id, user_id) DO UPDATE SET
                    wins = wins + 1,
                    games_played = games_played + 1,
                    points = points + excluded.points
                """,
                (str(guild_id), str(winner_id), points),
            )
        return {"session_id": session_id, "state": "COMPLETED", "reward_granted": True, "points": points}

    def get_overview(self) -> dict[str, Any]:
        with self._connect() as conn:
            total = conn.execute("SELECT COUNT(*) FROM action_sessions").fetchone()[0]
            completed = conn.execute("SELECT COUNT(*) FROM action_sessions WHERE state = 'COMPLETED'").fetchone()[0]
        return {"total_actions": len(ACTION_CATALOG), "total_sessions": total, "completed_sessions": completed}
