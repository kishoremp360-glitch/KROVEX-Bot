"""KROVEX Advanced Global Search & Command Discovery V2."""

from __future__ import annotations

import difflib
import sqlite3
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional


@dataclass(frozen=True)
class SearchDocument:
    doc_id: str
    doc_type: str  # command | dashboard_page | setting | doc | ticket | mod_case | workflow | incident
    title: str
    description: str
    category: str
    keywords: str = ""
    destination: str = ""
    guild_id: str = "global"
    required_permission: str = ""
    owner_only: bool = False


class GlobalSearchService:
    """Centralized, permission-aware global search and command discovery engine."""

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
                CREATE TABLE IF NOT EXISTS search_docs (
                    doc_id TEXT PRIMARY KEY,
                    doc_type TEXT NOT NULL,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL,
                    category TEXT NOT NULL,
                    keywords TEXT NOT NULL DEFAULT '',
                    destination TEXT NOT NULL DEFAULT '',
                    guild_id TEXT NOT NULL DEFAULT 'global',
                    required_permission TEXT NOT NULL DEFAULT '',
                    owner_only INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_search_guild ON search_docs(guild_id, doc_type);

                CREATE TABLE IF NOT EXISTS search_analytics (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    query TEXT NOT NULL,
                    result_count INTEGER NOT NULL,
                    latency_ms REAL NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )

    def index_document(self, doc: SearchDocument) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO search_docs
                (doc_id, doc_type, title, description, category, keywords, destination, guild_id, required_permission, owner_only, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    doc.doc_id,
                    doc.doc_type,
                    doc.title,
                    doc.description,
                    doc.category,
                    doc.keywords,
                    doc.destination,
                    doc.guild_id,
                    doc.required_permission,
                    1 if doc.owner_only else 0,
                    datetime.now(timezone.utc).isoformat(),
                ),
            )

    def delete_document(self, doc_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM search_docs WHERE doc_id = ?", (doc_id,))
            return cur.rowcount > 0

    def search(
        self,
        query: str,
        user_id: int = 0,
        guild_id: str = "global",
        is_bot_owner: bool = False,
        permission_checker: Optional[Callable[[int, str, str], bool]] = None,
        category: str = "",
        page: int = 1,
        page_size: int = 20,
    ) -> dict[str, Any]:
        t0 = time.perf_counter()
        q = query.strip()[:120]
        if not q:
            return {"results": [], "total": 0, "suggestions": [], "page": page, "page_size": page_size}

        q_lower = q.lower()
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM search_docs WHERE guild_id IN ('global', ?)",
                (str(guild_id),),
            ).fetchall()

        authorized: list[sqlite3.Row] = []
        for r in rows:
            if r["owner_only"] and not is_bot_owner:
                continue
            if category and r["category"].lower() != category.lower():
                continue
            req_perm = r["required_permission"]
            if req_perm and not is_bot_owner:
                if not permission_checker or not permission_checker(user_id, guild_id, req_perm):
                    continue
            authorized.append(r)

        scored: list[tuple[int, dict[str, Any]]] = []
        for r in authorized:
            title_l = r["title"].lower()
            desc_l = r["description"].lower()
            kw_l = r["keywords"].lower()
            score = 0
            if q_lower == title_l:
                score = 100
            elif title_l.startswith(q_lower):
                score = 80
            elif q_lower in title_l:
                score = 60
            elif q_lower in kw_l:
                score = 50
            elif q_lower in desc_l:
                score = 30
            if score > 0:
                scored.append((score, dict(r)))

        scored.sort(key=lambda x: (-x[0], x[1]["title"]))
        results = [item for _, item in scored]

        suggestions: list[str] = []
        if not results and authorized:
            titles = [r["title"] for r in authorized]
            suggestions = difflib.get_close_matches(q, titles, n=3, cutoff=0.45)

        total = len(results)
        start = max(0, (page - 1) * page_size)
        paged = results[start : start + page_size]

        latency_ms = round((time.perf_counter() - t0) * 1000, 2)
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO search_analytics (query, result_count, latency_ms, created_at) VALUES (?, ?, ?, ?)",
                (q, total, latency_ms, datetime.now(timezone.utc).isoformat()),
            )

        return {
            "results": paged,
            "total": total,
            "suggestions": suggestions,
            "page": page,
            "page_size": page_size,
            "latency_ms": latency_ms,
        }

    def get_analytics_summary(self) -> dict[str, Any]:
        with self._connect() as conn:
            total_searches = conn.execute("SELECT COUNT(*) FROM search_analytics").fetchone()[0]
            no_results = conn.execute("SELECT COUNT(*) FROM search_analytics WHERE result_count = 0").fetchone()[0]
            avg_latency = conn.execute("SELECT AVG(latency_ms) FROM search_analytics").fetchone()[0] or 0.0
        return {
            "total_searches": total_searches,
            "no_result_searches": no_results,
            "avg_latency_ms": round(float(avg_latency), 2),
        }
