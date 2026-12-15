"""Tests for Phase 9 Owner & Guild Command Center Dashboard API Expansion."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock

from aiohttp.test_utils import TestClient, TestServer
import pytest

from bot.core.event_bus import EventBus
from bot.core.module_registry import ModuleRegistry
from bot.core.task_registry import TaskRegistry
from bot.dashboard.server import SESSION_COOKIE_NAME, DashboardServer
from bot.dashboard.session import SessionManager
from bot.database.repositories.sqlite_repos import ModerationRepository, WorkflowRepository
from bot.database.sqlite_manager import SQLiteDatabaseManager


class _FakeOAuth:
    client_id = "1"
    client_secret = "secret"

    async def fetch_user_guilds(self, access_token: str):
        return [{"id": "123", "name": "Test Guild", "owner": True, "permissions": "8"}]

    async def exchange_code(self, code: str, code_verifier=None):
        return None

    async def fetch_user_profile(self, access_token: str):
        return None

    def get_authorization_url(self, state: str, code_challenge=None):
        return "https://discord.example/oauth"


@pytest.mark.asyncio
async def test_phase9_dashboard_endpoints_auth_csrf_and_owner_controls(tmp_path, monkeypatch) -> None:
    db = SQLiteDatabaseManager(tmp_path / "phase9.db")
    await db.connect()
    try:
        wf_repo = WorkflowRepository(db)
        mod_repo = ModerationRepository(db)
        wf_id = await wf_repo.create_workflow(
            123,
            name="Test Flow",
            trigger_event="member.join",
            conditions=[],
            actions=[{"type": "log_audit", "params": {}}],
        )

        bot = SimpleNamespace(
            config=SimpleNamespace(
                client_id="1",
                discord_client_secret="secret",
                dashboard_redirect_uri="http://localhost/callback",
                dashboard_frontend_url="http://localhost:3000",
                is_production=False,
                owner_ids=[999],
            ),
            db_manager=db,
            db=db,
            workflow_repo=wf_repo,
            mod_repo=mod_repo,
            module_registry=ModuleRegistry(),
            event_bus=EventBus(),
            task_registry=TaskRegistry(),
            guilds=[SimpleNamespace(id=123, name="Test Guild")],
            get_guild=lambda gid: SimpleNamespace(id=gid, name="Test Guild", text_channels=[], roles=[], channels=[]),
        )
        monkeypatch.setattr("bot.core.checks.is_bot_owner", lambda uid: int(uid) == 999)

        sessions = SessionManager()
        server = DashboardServer(bot, host="127.0.0.1", port=0, session_manager=sessions, oauth_client=_FakeOAuth())
        async with TestClient(TestServer(server.app)) as client:
            # 1. Unauthenticated blocked
            r_unauth = await client.get("/api/guilds/123/workflows")
            assert r_unauth.status == 401

            # 2. Regular guild owner session
            user_sess = sessions.create_session(user_id=500, username="GuildOwner", avatar=None, access_token="tok")
            user_cookies = {SESSION_COOKIE_NAME: user_sess.session_id}

            r_wf = await client.get("/api/guilds/123/workflows", cookies=user_cookies)
            assert r_wf.status == 200
            data_wf = await r_wf.json()
            assert len(data_wf["workflows"]) == 1

            r_mc = await client.get("/api/guilds/123/modcases", cookies=user_cookies)
            assert r_mc.status == 200

            r_soul = await client.get("/api/guilds/123/soul", cookies=user_cookies)
            assert r_soul.status == 200
            assert "config" in await r_soul.json()

            # Missing CSRF rejected
            r_nocsrf = await client.post(f"/api/guilds/123/workflows/{wf_id}/toggle", json={"enabled": False}, cookies=user_cookies)
            assert r_nocsrf.status == 403

            # Valid CSRF toggles workflow
            r_toggle = await client.post(
                f"/api/guilds/123/workflows/{wf_id}/toggle",
                json={"enabled": False},
                headers={"X-CSRF-Token": user_sess.csrf_token},
                cookies=user_cookies,
            )
            assert r_toggle.status == 200
            assert (await wf_repo.get_workflow(123, wf_id))["enabled"] is False

            # Non-owner rejected from /api/owner/platform/*
            r_owner_denied = await client.get("/api/owner/platform/overview", cookies=user_cookies)
            assert r_owner_denied.status == 403

            # 3. Bot owner session
            owner_sess = sessions.create_session(user_id=999, username="BotOwner", avatar=None, access_token="tok2")
            owner_cookies = {SESSION_COOKIE_NAME: owner_sess.session_id}

            r_ov = await client.get("/api/owner/platform/overview", cookies=owner_cookies)
            assert r_ov.status == 200
            ov = await r_ov.json()
            assert len(ov["modules"]) >= 10
            assert ov["db_connected"] is True

            # Core protected
            r_core = await client.post(
                "/api/owner/platform/modules/core/toggle",
                json={"enabled": False},
                headers={"X-CSRF-Token": owner_sess.csrf_token},
                cookies=owner_cookies,
            )
            assert r_core.status == 400

            # Toggle economy
            r_econ = await client.post(
                "/api/owner/platform/modules/economy/toggle",
                json={"enabled": False},
                headers={"X-CSRF-Token": owner_sess.csrf_token},
                cookies=owner_cookies,
            )
            assert r_econ.status == 200
            assert bot.module_registry.get("economy").enabled is False
    finally:
        await db.close()
