import asyncio
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.getcwd())
import aiohttp
from aiohttp import web

class FakeDB:
    async def fetchall(self, *a, **k): return []
    async def fetchone(self, *a, **k): return None
    async def execute(self, *a, **k): return None

class FakeRepo:
    async def get_settings(self, guild_id):
        return {"anti_nuke":1,"anti_raid":1,"anti_spam":1,"anti_phishing":1,"anti_bot":0,"anti_webhook":0,"auto_lockdown_enabled":0,"response_level":3,"whitelist_users":[],"whitelist_roles":[],"log_channel_id":None}
    async def update_settings(self, guild_id, **updates): return updates
    async def update_incident_status(self, *a, **k): return True
    async def add_trusted_user(self, *a, **k): return None
    async def remove_trusted_user(self, *a, **k): return None

class FakeOAuth:
    client_id = "1"
    client_secret = "secret"
    async def fetch_user_guilds(self, access_token):
        return [{"id": "123", "name": "Test", "owner": True, "permissions": "0"}]
    async def exchange_code(self, code, code_verifier=None): return None
    async def fetch_user_profile(self, access_token): return None
    def get_authorization_url(self, state, code_challenge=None): return "https://discord.example/oauth"

class FakeBot:
    def __init__(self):
        self.config = SimpleNamespace(client_id="1", discord_client_secret="secret", dashboard_redirect_uri="http://localhost/callback", dashboard_frontend_url="http://localhost:3000", is_production=False)
        self.db = FakeDB()
        self.security_repo = FakeRepo()
        self.session = None
    def get_guild(self, guild_id):
        ch = SimpleNamespace(id=10, name="general")
        return SimpleNamespace(id=guild_id, text_channels=[ch], roles=[], channels=[ch])

async def _make_server():
    os.environ.setdefault("DASHBOARD_FRONTEND_URL", "http://localhost:3000")
    import bot.services.security_service as secsvc
    async def _ok_lock(*a, **k): return (1, 0)
    async def _ok_unlock(*a, **k): return (1, 0)
    secsvc.safe_lockdown_guild = _ok_lock
    secsvc.safe_unlockdown_guild = _ok_unlock

    from bot.dashboard.router import DashboardAPI
    async def _fake_data(self, guild_id):
        return {"guild_id": guild_id, "settings": {"anti_nuke":1,"anti_raid":1,"anti_spam":1,"anti_phishing":1,"response_level":3}, "incidents": [], "trusted_users": [], "automod_violations": [], "moderation_cases": []}
    DashboardAPI.get_security_dashboard_data = _fake_data

    from bot.dashboard.server import DashboardServer
    from bot.dashboard.session import SessionManager
    bot = FakeBot()
    return DashboardServer(bot, host="127.0.0.1", port=0, session_manager=SessionManager(), oauth_client=FakeOAuth())

async def _start_client(server):
    runner = web.AppRunner(server.app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]
    session = aiohttp.ClientSession()
    return runner, session, f"http://127.0.0.1:{port}"

async def main():
    server = await _make_server()
    sess = server.session_manager.create_session(user_id=42, username="owner", access_token="x")
    runner, client, base = await _start_client(server)
    try:
        auth = {"Authorization": f"Bearer {sess.session_id}"}

        r = await client.get(f"{base}/api/guilds/123/security", headers=auth)
        body = await r.json()
        assert r.status == 200, (r.status, body)
        print("PASS refresh/get without csrf")

        r = await client.post(f"{base}/api/guilds/123/security/lockdown", headers=auth, json={"action":"lock"})
        body = await r.json()
        assert r.status == 403 and ("CSRF" in body.get("message","") or body.get("error") == "Forbidden"), (r.status, body)
        print("PASS lockdown without csrf rejected")

        r = await client.post(f"{base}/api/guilds/123/security/lockdown", headers=auth, json={"action":"unlock"})
        body = await r.json()
        assert r.status == 403, (r.status, body)
        print("PASS unlockdown without csrf rejected")

        bad = {**auth, "X-CSRF-Token": "wrong"}
        r = await client.post(f"{base}/api/guilds/123/security/lockdown", headers=bad, json={"action":"lock"})
        assert r.status == 403
        print("PASS wrong csrf rejected")

        good = {**auth, "X-CSRF-Token": sess.csrf_token}
        r = await client.post(f"{base}/api/guilds/123/security/lockdown", headers=good, json={"action":"lock"})
        body = await r.json()
        assert r.status == 200, (r.status, body)
        assert body.get("action") == "lock"
        print("PASS lockdown with csrf accepted")

        r = await client.post(f"{base}/api/guilds/123/security/lockdown", headers=good, json={"action":"unlock"})
        body = await r.json()
        assert r.status == 200, (r.status, body)
        assert body.get("action") == "unlock"
        print("PASS unlockdown with csrf accepted")

        expired = server.session_manager.create_session(user_id=43, username="old", access_token="x")
        expired.max_age_seconds = -1
        r = await client.post(f"{base}/api/guilds/123/security/lockdown", headers={"Authorization": f"Bearer {expired.session_id}", "X-CSRF-Token": expired.csrf_token}, json={"action":"lock"})
        assert r.status == 401
        print("PASS expired session rejected")

        r = await client.post(f"{base}/api/guilds/123/security/lockdown", headers={"X-CSRF-Token": sess.csrf_token}, json={"action":"lock"})
        assert r.status == 401
        print("PASS missing session rejected")

        print("ALL TESTS PASSED")
    finally:
        await client.close()
        await runner.cleanup()

if __name__ == "__main__":
    asyncio.run(main())
