"""Tests for KROVEX Advanced Global Search & Command Discovery V2."""

from __future__ import annotations

from pathlib import Path

from bot.services.global_search import GlobalSearchService, SearchDocument


def test_exact_fuzzy_and_deleted_cleanup(tmp_path: Path) -> None:
    svc = GlobalSearchService(tmp_path / "search.sqlite")
    svc.index_document(SearchDocument("cmd.ban", "command", "ban member", "Ban a user from the server", "Moderation", keywords="/mod ban"))
    svc.index_document(SearchDocument("cmd.kick", "command", "kick member", "Kick a user from the server", "Moderation", keywords="/mod kick"))

    # Exact
    res = svc.search("ban member")
    assert res["total"] == 1
    assert res["results"][0]["doc_id"] == "cmd.ban"

    # Typo correction
    typo = svc.search("ban memebr")
    assert typo["total"] == 0
    assert "ban member" in typo["suggestions"]

    # Delete cleanup
    assert svc.delete_document("cmd.kick") is True
    assert svc.search("kick member")["total"] == 0


def test_permission_owner_and_cross_server_isolation(tmp_path: Path) -> None:
    svc = GlobalSearchService(tmp_path / "search.sqlite")
    svc.index_document(SearchDocument("owner.vault", "dashboard_page", "Vault Recovery", "Owner vault", "Owner", owner_only=True))
    svc.index_document(SearchDocument("ticket.g1", "ticket", "Ticket #101", "Billing issue", "Tickets", guild_id="g1", required_permission="tickets.view"))
    svc.index_document(SearchDocument("ticket.g2", "ticket", "Ticket #202", "Private g2", "Tickets", guild_id="g2", required_permission="tickets.view"))

    # Ordinary user without permission in g1 cannot see owner.vault, ticket.g1, or ticket.g2
    r1 = svc.search("Ticket", user_id=200, guild_id="g1", is_bot_owner=False, permission_checker=lambda u, g, p: False)
    assert r1["total"] == 0
    assert svc.search("Vault", user_id=200, guild_id="g1", is_bot_owner=False)["total"] == 0

    # User with tickets.view in g1 sees only g1's ticket
    r2 = svc.search("Ticket", user_id=200, guild_id="g1", is_bot_owner=False, permission_checker=lambda u, g, p: True)
    assert r2["total"] == 1
    assert r2["results"][0]["doc_id"] == "ticket.g1"

    # Bot owner sees owner.vault
    assert svc.search("Vault", user_id=100, guild_id="g1", is_bot_owner=True)["total"] == 1
    assert svc.get_analytics_summary()["total_searches"] >= 4
