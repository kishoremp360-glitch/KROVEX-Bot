"""KROVEX Advanced Knowledge Base & AI Help Center V2."""

from __future__ import annotations

import re
import secrets
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from bot.services.global_search import GlobalSearchService, SearchDocument

VALID_STATUSES = {"draft", "published", "archived"}
VALID_VISIBILITY = {"public", "staff", "owner_only"}


class KnowledgeError(Exception):
    """Base error for knowledge base operations."""


class KnowledgeBaseService:
    """Persistent, versioned, permission-aware knowledge base and grounded AI helper."""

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
                CREATE TABLE IF NOT EXISTS kb_articles (
                    article_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    category TEXT NOT NULL,
                    content TEXT NOT NULL,
                    visibility TEXT NOT NULL DEFAULT 'public',
                    status TEXT NOT NULL DEFAULT 'draft',
                    version INTEGER NOT NULL DEFAULT 1,
                    author_id TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS kb_versions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    article_id TEXT NOT NULL,
                    version INTEGER NOT NULL,
                    title TEXT NOT NULL,
                    content TEXT NOT NULL,
                    editor_id TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS kb_feedback (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    article_id TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    helpful INTEGER NOT NULL,
                    comment TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );
                """
            )

    @staticmethod
    def _sanitize_content(text: str) -> str:
        return re.sub(r"<script[^>]*>.*?</script>", "", text or "", flags=re.IGNORECASE | re.DOTALL).strip()

    def create_article(
        self,
        title: str,
        category: str,
        content: str,
        author_id: int | str,
        visibility: str = "public",
        status: str = "draft",
    ) -> dict[str, Any]:
        if visibility not in VALID_VISIBILITY:
            raise KnowledgeError(f"Invalid visibility: {visibility}")
        if status not in VALID_STATUSES:
            raise KnowledgeError(f"Invalid status: {status}")
        article_id = f"kb_{secrets.token_hex(5)}"
        now = datetime.now(timezone.utc).isoformat()
        clean_title = self._sanitize_content(title)[:160]
        clean_content = self._sanitize_content(content)[:10000]
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO kb_articles
                (article_id, title, category, content, visibility, status, version, author_id, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?, ?)
                """,
                (article_id, clean_title, category, clean_content, visibility, status, str(author_id), now, now),
            )
            conn.execute(
                "INSERT INTO kb_versions (article_id, version, title, content, editor_id, created_at) VALUES (?, 1, ?, ?, ?, ?)",
                (article_id, clean_title, clean_content, str(author_id), now),
            )
        return self.get_article(article_id, is_bot_owner=True)  # type: ignore[return-value]

    def publish_article(self, article_id: str, search_svc: Optional[GlobalSearchService] = None) -> dict[str, Any]:
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE kb_articles SET status = 'published', updated_at = ? WHERE article_id = ?",
                (datetime.now(timezone.utc).isoformat(), article_id),
            )
            if cur.rowcount == 0:
                raise KnowledgeError("Article not found.")
        art = self.get_article(article_id, is_bot_owner=True)
        if art and search_svc is not None:
            search_svc.index_document(
                SearchDocument(
                    doc_id=f"kb:{article_id}",
                    doc_type="doc",
                    title=art["title"],
                    description=art["content"][:200],
                    category=art["category"],
                    destination=f"/help/{article_id}",
                    owner_only=(art["visibility"] == "owner_only"),
                )
            )
        return art  # type: ignore[return-value]

    def archive_article(self, article_id: str, search_svc: Optional[GlobalSearchService] = None) -> None:
        with self._connect() as conn:
            conn.execute("UPDATE kb_articles SET status = 'archived', updated_at = ? WHERE article_id = ?", (datetime.now(timezone.utc).isoformat(), article_id))
        if search_svc is not None:
            search_svc.delete_document(f"kb:{article_id}")

    def get_article(self, article_id: str, is_bot_owner: bool = False, is_staff: bool = False) -> Optional[dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM kb_articles WHERE article_id = ?", (article_id,)).fetchone()
        if not row:
            return None
        if row["visibility"] == "owner_only" and not is_bot_owner:
            raise KnowledgeError("Owner-only documentation.")
        if row["visibility"] == "staff" and not (is_staff or is_bot_owner):
            raise KnowledgeError("Staff-only documentation.")
        return dict(row)

    def list_published(self, is_bot_owner: bool = False, is_staff: bool = False) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM kb_articles WHERE status = 'published' ORDER BY updated_at DESC").fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            if r["visibility"] == "owner_only" and not is_bot_owner:
                continue
            if r["visibility"] == "staff" and not (is_staff or is_bot_owner):
                continue
            out.append(dict(r))
        return out

    def record_feedback(self, article_id: str, user_id: int | str, helpful: bool, comment: str = "") -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO kb_feedback (article_id, user_id, helpful, comment, created_at) VALUES (?, ?, ?, ?, ?)",
                (article_id, str(user_id), 1 if helpful else 0, self._sanitize_content(comment)[:300], datetime.now(timezone.utc).isoformat()),
            )

    def answer_question(self, query: str, is_bot_owner: bool = False, is_staff: bool = False) -> dict[str, Any]:
        """Grounded retrieval: cites only published, authorized articles; never invents commands."""
        q_l = query.strip().lower()
        articles = self.list_published(is_bot_owner=is_bot_owner, is_staff=is_staff)
        matches = [a for a in articles if q_l in a["title"].lower() or q_l in a["content"].lower()]
        if not matches:
            return {"grounded": False, "answer": "No matching KROVEX documentation found for your query.", "citations": []}
        top = matches[0]
        return {"grounded": True, "answer": top["content"][:400], "citations": [top["article_id"]]}
