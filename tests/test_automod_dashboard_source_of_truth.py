"""AutoMod dashboard API must read/write the live legacy AutoMod settings."""

import json
import os
import sys
from unittest.mock import AsyncMock, MagicMock

sys.path.insert(0, os.getcwd())

import pytest

from bot.dashboard.server import DashboardServer


LEGACY_ROW = {
    "guild_id": 123,
    "enabled": 1,
    "bad_words_enabled": 1,
    "invites_blocked": 1,
    "links_blocked": 0,
    "caps_enabled": 1,
    "caps_percentage": 70,
    "emojis_enabled": 1,
    "mentions_enabled": 1,
    "mention_limit": 5,
    "repeat_enabled": 1,
    "flood_enabled": 1,
    "flood_messages": 5,
    "flood_interval_seconds": 1.0,
    "exempt_roles": "[10]",
    "exempt_channels": "[20]",
}


def _server_with_db() -> DashboardServer:
    bot = MagicMock()
    bot.automod_repo = None
    bot.owner_dashboard_audit_repo = None
    bot.db = MagicMock()
    bot.db.fetchone = AsyncMock(return_value=dict(LEGACY_ROW))
    bot.db.execute = AsyncMock()
    server = DashboardServer.__new__(DashboardServer)
    server.bot = bot
    server._authorize_guild_request = AsyncMock(return_value=(123, None))
    server._invalidate_automod_runtime_cache = MagicMock()
    return server


def test_automod_dashboard_config_reflects_live_enforcement():
    cfg = DashboardServer._automod_dashboard_config(123, dict(LEGACY_ROW))

    assert cfg["guild_id"] == "123"
    assert cfg["enabled"] is True
    assert cfg["rules"]["anti_spam"] == {"enabled": True, "threshold": 5, "action": "timeout"}
    assert cfg["rules"]["anti_mentions"]["action"] == "timeout"
    assert cfg["rules"]["bad_words"]["action"] == "warn"
    assert cfg["whitelist_roles"] == ["10"]
    assert cfg["whitelist_channels"] == ["20"]


@pytest.mark.asyncio
async def test_automod_dashboard_get_reads_legacy_row():
    server = _server_with_db()
    server.bot.db.fetchone = AsyncMock(side_effect=[None, dict(LEGACY_ROW)])
    settings = await server._get_automod_dashboard_settings(123)

    insert_sql = server.bot.db.execute.await_args_list[0].args[0]
    assert insert_sql.startswith("INSERT OR IGNORE INTO automod_settings")
    assert settings["flood_messages"] == 5
    assert settings["exempt_roles"] == [10]


@pytest.mark.asyncio
async def test_automod_dashboard_toggle_writes_legacy_columns():
    server = _server_with_db()
    request = MagicMock()
    request.json = AsyncMock(return_value={"rule": "anti_spam", "enabled": False})
    handler = DashboardServer.handle_guild_automod_v2_post.__wrapped__.__wrapped__

    response = await handler(server, request)

    assert response.status == 200
    sqls = [call.args[0] for call in server.bot.db.execute.await_args_list]
    assert any("repeat_enabled" in sql and "flood_enabled" in sql for sql in sqls)
    server._invalidate_automod_runtime_cache.assert_called_once_with(123)


@pytest.mark.asyncio
async def test_automod_dashboard_rejects_action_that_cannot_take_effect():
    server = _server_with_db()
    request = MagicMock()
    request.json = AsyncMock(return_value={"rule": "anti_invites", "threshold": 1, "action": "ban"})
    handler = DashboardServer.handle_guild_automod_v2_post.__wrapped__.__wrapped__

    response = await handler(server, request)
    body = json.loads(response.text)

    assert response.status == 400
    assert body["error"] == "UnsupportedAction"
    server.bot.db.execute.assert_not_awaited()
