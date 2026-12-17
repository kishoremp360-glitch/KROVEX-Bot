"""KROVEX Advanced Multi-Server Network Management V2."""

from __future__ import annotations

import json
import secrets
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional


class NetworkManagerService:
    """Centralized multi-server registry, lifecycle sync, and failure-isolated bulk operations."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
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
                CREATE TABLE IF NOT EXISTS net_servers (
                    guild_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    member_count INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL DEFAULT 'active',
                    missing_perms_json TEXT NOT NULL DEFAULT '[]',
                    last_synced TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS net_bulk_ops (
                    op_id TEXT PRIMARY KEY,
                    operation TEXT NOT NULL,
                    actor_id TEXT NOT NULL,
                    dry_run INTEGER NOT NULL,
                    target_count INTEGER NOT NULL,
                    results_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )

    def sync_server(self, guild_id: str, name: str, member_count: int = 0, missing_perms: Optional[list[str]] = None) -> dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO net_servers (guild_id, name, member_count, status, missing_perms_json, last_synced)
                VALUES (?, ?, ?, 'active', ?, ?)
                """,
                (str(guild_id), name.strip()[:100], max(0, int(member_count)), json.dumps(missing_perms or []), now),
            )
        return {"guild_id": str(guild_id), "name": name, "status": "active"}

    def mark_departed(self, guild_id: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE net_servers SET status = 'departed', last_synced = ? WHERE guild_id = ?",
                (datetime.now(timezone.utc).isoformat(), str(guild_id)),
            )

    def list_servers(self, query: str = "", status: str = "", sort_by_members: bool = False) -> list[dict[str, Any]]:
        order = "member_count DESC" if sort_by_members else "name ASC"
        with self._connect() as conn:
            rows = conn.execute(f"SELECT * FROM net_servers ORDER BY {order}").fetchall()
        q_l = query.strip().lower()
        out: list[dict[str, Any]] = []
        for r in rows:
            if status and r["status"] != status:
                continue
            if q_l and q_l not in r["name"].lower() and q_l not in r["guild_id"].lower():
                continue
            out.append(dict(r))
        return out

    def execute_bulk_operation(
        self,
        operation: str,
        guild_ids: list[str],
        actor_id: int | str,
        handler: Callable[[str], Any],
        dry_run: bool = True,
    ) -> dict[str, Any]:
        op_id = f"bop_{secrets.token_hex(5)}"
        results: list[dict[str, Any]] = []
        for gid in guild_ids:
            if dry_run:
                results.append({"guild_id": gid, "status": "dry_run_ok"})
                continue
            try:
                handler(gid)
                results.append({"guild_id": gid, "status": "success"})
            except Exception as exc:
                # Failure isolation: one server error does not abort others
                results.append({"guild_id": gid, "status": "failed", "error": str(exc)})

        with self._connect() as conn:
            conn.execute(
                "INSERT INTO net_bulk_ops (op_id, operation, actor_id, dry_run, target_count, results_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (op_id, operation, str(actor_id), 1 if dry_run else 0, len(guild_ids), json.dumps(results), datetime.now(timezone.utc).isoformat()),
            )
        return {"op_id": op_id, "operation": operation, "dry_run": dry_run, "results": results}
