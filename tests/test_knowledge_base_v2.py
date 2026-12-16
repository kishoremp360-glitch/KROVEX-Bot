"""Tests for KROVEX Advanced Knowledge Base & AI Help Center V2."""

from __future__ import annotations

from pathlib import Path

import pytest

from bot.services.global_search import GlobalSearchService
from bot.services.knowledge_base import KnowledgeBaseService, KnowledgeError


def test_kb_lifecycle_xss_and_search_sync(tmp_path: Path) -> None:
    kb = KnowledgeBaseService(tmp_path / "kb.sqlite")
    search = GlobalSearchService(tmp_path / "search.sqlite")

    art = kb.create_article(
        title="Vault Setup",
        category="Security",
        content="<script>alert(1)</script>Use /vault status to check Vault.",
        author_id=100,
        visibility="owner_only",
        status="draft",
    )
    assert "<script>" not in art["content"]
    assert kb.list_published(is_bot_owner=True) == []

    kb.publish_article(art["article_id"], search_svc=search)
    assert len(kb.list_published(is_bot_owner=True)) == 1
    assert len(kb.list_published(is_bot_owner=False)) == 0
    assert search.search("Vault Setup", is_bot_owner=True)["total"] == 1
    assert search.search("Vault Setup", is_bot_owner=False)["total"] == 0

    with pytest.raises(KnowledgeError):
        kb.get_article(art["article_id"], is_bot_owner=False)

    kb.archive_article(art["article_id"], search_svc=search)
    assert search.search("Vault Setup", is_bot_owner=True)["total"] == 0


def test_ai_grounding_and_missing_docs(tmp_path: Path) -> None:
    kb = KnowledgeBaseService(tmp_path / "kb.sqlite")
    art = kb.create_article("Moderation Guide", "Moderation", "Use /mod ban to ban a member.", author_id=100)
    kb.publish_article(art["article_id"])

    ans = kb.answer_question("Moderation")
    assert ans["grounded"] is True
    assert art["article_id"] in ans["citations"]

    missing = kb.answer_question("NonexistentQuantumFeature")
    assert missing["grounded"] is False
    assert missing["citations"] == []
