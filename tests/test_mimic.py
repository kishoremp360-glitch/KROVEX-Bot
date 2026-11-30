"""Automated tests for Death Bot Mimic Per-Server Bot Identity System."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch
import pytest
import discord

from bot.core.context import UnifiedContext
from bot.cogs.mimic.cog import Mimic
from bot.database.repositories.sqlite_repos import MimicRepository


@pytest.fixture
def mock_bot():
    bot = MagicMock()
    bot.user = MagicMock()
    bot.user.id = 1570428426974662718
    bot.user.name = "Death Bot"
    bot.mimic_repo = MagicMock(spec=MimicRepository)
    bot.mimic_repo.get_profile = AsyncMock(return_value={
        "guild_id": 999888,
        "nickname": "Server Persona",
        "avatar_url": "https://example.com/avatar.png",
    })
    bot.mimic_repo.set_nickname = AsyncMock()
    bot.mimic_repo.set_avatar = AsyncMock()
    bot.mimic_repo.reset_profile = AsyncMock(return_value=True)
    return bot


def _make_ctx(guild_id: int = 999888):
    ctx = MagicMock(spec=UnifiedContext)
    ctx.guild = MagicMock(spec=discord.Guild)
    ctx.guild.id = guild_id
    ctx.guild.name = "Mimic Guild"
    ctx.guild.me = MagicMock(spec=discord.Member)
    ctx.guild.me.name = "Death Bot"
    ctx.guild.me.display_name = "Death Bot"
    ctx.guild.me.nick = None
    ctx.guild.me.guild_permissions.change_nickname = True
    ctx.guild.me.guild_permissions.manage_nicknames = True
    ctx.guild.me.edit = AsyncMock()
    ctx.guild.me.display_avatar.url = "https://cdn.discordapp.com/avatars/default.png"
    ctx.author = MagicMock(spec=discord.Member)
    ctx.author.name = "AdminUser"
    ctx.author.id = 12345
    ctx.reply = AsyncMock()
    ctx.send_success = AsyncMock()
    ctx.send_error = AsyncMock()
    return ctx


@pytest.mark.asyncio
async def test_mimic_nick_success(mock_bot):
    """Test setting custom server nickname."""
    cog = Mimic(mock_bot)
    ctx = _make_ctx()

    await cog._execute_nick(ctx, "Death Reaper")

    ctx.guild.me.edit.assert_awaited_with(nick="Death Reaper", reason="Death Bot Mimic Persona updated by AdminUser")
    mock_bot.mimic_repo.set_nickname.assert_awaited_with(999888, "Death Reaper", original_name="Death Bot")
    ctx.reply.assert_awaited()


@pytest.mark.asyncio
async def test_mimic_nick_too_long(mock_bot):
    """Test nickname length validation (Max 32 chars)."""
    cog = Mimic(mock_bot)
    ctx = _make_ctx()

    too_long = "A" * 35
    await cog._execute_nick(ctx, too_long)

    ctx.send_error.assert_awaited_with("Too Long", "Discord nicknames cannot exceed 32 characters.")
    ctx.guild.me.edit.assert_not_called()


@pytest.mark.asyncio
async def test_mimic_avatar_validation(mock_bot):
    """Test avatar format rejection for non-image URLs."""
    cog = Mimic(mock_bot)
    ctx = _make_ctx()

    await cog._execute_avatar(ctx, "https://example.com/malicious.exe")
    ctx.send_error.assert_awaited()
    mock_bot.mimic_repo.set_avatar.assert_not_called()


@pytest.mark.asyncio
async def test_mimic_preview(mock_bot):
    """Test profile preview rendering."""
    cog = Mimic(mock_bot)
    ctx = _make_ctx()

    await cog._execute_preview(ctx)

    ctx.reply.assert_awaited()
    sent_embed = ctx.reply.call_args[1]["embed"]
    assert "Mimic Identity Profile" in sent_embed.title
    assert "Server Persona" in sent_embed.description
    assert "Server-specific banners are not supported" in sent_embed.description


@pytest.mark.asyncio
async def test_mimic_reset(mock_bot):
    """Test resetting mimic persona back to global defaults."""
    cog = Mimic(mock_bot)
    ctx = _make_ctx()

    await cog._execute_reset(ctx)

    ctx.guild.me.edit.assert_awaited_with(nick=None, reason="Death Bot Mimic Persona reset by AdminUser")
    mock_bot.mimic_repo.reset_profile.assert_awaited_with(999888)
    ctx.reply.assert_awaited()


@pytest.mark.asyncio
async def test_mimic_sqlite_guild_isolation():
    """Verify in real SQLite that changing Guild A identity leaves Guild B untouched."""
    from bot.database.sqlite_manager import SQLiteDatabaseManager
    from pathlib import Path

    db_path = Path("db/test_mimic_isolation.sqlite")
    if db_path.exists():
        db_path.unlink()

    db = SQLiteDatabaseManager(db_path)
    await db.connect()
    repo = MimicRepository(db)

    guild_a = 1111
    guild_b = 2222

    # Set Guild A
    await repo.set_nickname(guild_a, "Guild A Bot")
    await repo.set_avatar(guild_a, "https://example.com/a.png")

    # Set Guild B
    await repo.set_nickname(guild_b, "Guild B Bot")
    await repo.set_avatar(guild_b, "https://example.com/b.png")

    prof_a = await repo.get_profile(guild_a)
    prof_b = await repo.get_profile(guild_b)

    assert prof_a["nickname"] == "Guild A Bot"
    assert prof_a["avatar_url"] == "https://example.com/a.png"
    assert prof_b["nickname"] == "Guild B Bot"
    assert prof_b["avatar_url"] == "https://example.com/b.png"

    # Reset Guild A
    await repo.reset_profile(guild_a)
    assert await repo.get_profile(guild_a) == {}
    # Guild B must remain intact
    prof_b_after = await repo.get_profile(guild_b)
    assert prof_b_after["nickname"] == "Guild B Bot"

    await db.close()
    if db_path.exists():
        db_path.unlink()


@pytest.mark.asyncio
async def test_mimic_avatar_api_rejection_leaves_sqlite_untouched(mock_bot):
    """D-02: If Discord API rejects the avatar update, SQLite must remain untouched."""
    cog = Mimic(mock_bot)
    ctx = _make_ctx()

    # Discord rejects with HTTPException
    ctx.guild.me.edit.side_effect = discord.HTTPException(
        response=MagicMock(status=400),
        message="400 Bad Request: Missing Server Avatar Entitlement"
    )

    mock_resp = AsyncMock()
    mock_resp.status = 200
    mock_resp.read = AsyncMock(return_value=b"fake_image_bytes")
    mock_resp.headers = {"Content-Type": "image/png"}

    mock_session_inst = MagicMock()
    mock_session_inst.get.return_value.__aenter__ = AsyncMock(return_value=mock_resp)
    mock_session_inst.get.return_value.__aexit__ = AsyncMock(return_value=None)
    mock_session_inst.__aenter__ = AsyncMock(return_value=mock_session_inst)
    mock_session_inst.__aexit__ = AsyncMock(return_value=None)

    with patch("aiohttp.ClientSession", return_value=mock_session_inst):
        await cog._execute_avatar(ctx, "https://example.com/avatar.png")

    # Verify Discord API was attempted
    ctx.guild.me.edit.assert_awaited()
    # Verify error message sent to user
    ctx.send_error.assert_awaited()
    err_args = ctx.send_error.call_args[0]
    assert "Discord API Restriction" in err_args[0]
    # SQLite repository must NOT have been called
    mock_bot.mimic_repo.set_avatar.assert_not_called()


@pytest.mark.asyncio
async def test_mimic_avatar_api_success_persists_to_sqlite(mock_bot):
    """D-02: If Discord API confirms success, SQLite is updated and success embed sent."""
    cog = Mimic(mock_bot)
    ctx = _make_ctx()

    ctx.guild.me.edit.side_effect = None
    ctx.guild.me.edit.return_value = None

    mock_resp = AsyncMock()
    mock_resp.status = 200
    mock_resp.read = AsyncMock(return_value=b"fake_image_bytes")
    mock_resp.headers = {"Content-Type": "image/png"}

    mock_session_inst = MagicMock()
    mock_session_inst.get.return_value.__aenter__ = AsyncMock(return_value=mock_resp)
    mock_session_inst.get.return_value.__aexit__ = AsyncMock(return_value=None)
    mock_session_inst.__aenter__ = AsyncMock(return_value=mock_session_inst)
    mock_session_inst.__aexit__ = AsyncMock(return_value=None)

    with patch("aiohttp.ClientSession", return_value=mock_session_inst):
        await cog._execute_avatar(ctx, "https://example.com/avatar.png")

    ctx.guild.me.edit.assert_awaited()
    mock_bot.mimic_repo.set_avatar.assert_awaited_with(999888, "https://example.com/avatar.png")
    ctx.reply.assert_awaited()
    sent_embed = ctx.reply.call_args[1]["embed"]
    assert "Mimic Avatar Updated" in sent_embed.title
    assert "Discord API confirmed" in sent_embed.description


@pytest.mark.asyncio
async def test_mimic_avatar_db_failure_transparent_warning(mock_bot):
    """D-02: If Discord API succeeds but SQLite save fails, user receives a transparent warning."""
    cog = Mimic(mock_bot)
    ctx = _make_ctx()

    ctx.guild.me.edit.side_effect = None
    mock_bot.mimic_repo.set_avatar.side_effect = Exception("Disk I/O failure")

    mock_resp = AsyncMock()
    mock_resp.status = 200
    mock_resp.read = AsyncMock(return_value=b"fake_image_bytes")
    mock_resp.headers = {"Content-Type": "image/png"}

    mock_session_inst = MagicMock()
    mock_session_inst.get.return_value.__aenter__ = AsyncMock(return_value=mock_resp)
    mock_session_inst.get.return_value.__aexit__ = AsyncMock(return_value=None)
    mock_session_inst.__aenter__ = AsyncMock(return_value=mock_session_inst)
    mock_session_inst.__aexit__ = AsyncMock(return_value=None)

    with patch("aiohttp.ClientSession", return_value=mock_session_inst):
        await cog._execute_avatar(ctx, "https://example.com/avatar.png")

    ctx.guild.me.edit.assert_awaited()
    mock_bot.mimic_repo.set_avatar.assert_awaited()
    ctx.reply.assert_awaited()
    sent_embed = ctx.reply.call_args[1]["embed"]
    assert "Avatar Applied (Storage Warning)" in sent_embed.title
    assert "Database Warning" in sent_embed.description


@pytest.mark.asyncio
async def test_mimic_sync_one_off(mock_bot):
    """Test manual one-off sync of bot nickname and avatar to server theme."""
    mock_bot.mimic_repo.upsert_profile = AsyncMock()
    cog = Mimic(mock_bot)
    ctx = _make_ctx()
    ctx.guild.name = "Cyber Realm"
    ctx.guild.icon = MagicMock()
    ctx.guild.icon.url = "https://cdn.discordapp.com/icons/999888/guild_icon.png"
    ctx.guild.banner = MagicMock()
    ctx.guild.banner.url = "https://cdn.discordapp.com/banners/999888/guild_banner.png"

    await cog._execute_sync(ctx, auto_update=False)

    ctx.guild.me.edit.assert_awaited_with(nick="Cyber Realm", reason="Mimic Theme Auto-Sync by AdminUser")
    mock_bot.mimic_repo.upsert_profile.assert_awaited_with(
        guild_id=999888,
        custom_name="Cyber Realm",
        custom_avatar="https://cdn.discordapp.com/icons/999888/guild_icon.png",
        custom_banner="https://cdn.discordapp.com/banners/999888/guild_banner.png",
        identity_description="Auto-synced persona for Cyber Realm",
        updated_by=12345,
        auto_sync=False,
    )
    ctx.reply.assert_awaited()
    sent_embed = ctx.reply.call_args[1]["embed"]
    assert "Mimic Identity Auto-Synced" in sent_embed.title
    assert "One-Time Sync" in sent_embed.description


@pytest.mark.asyncio
async def test_mimic_sync_auto_update_mode(mock_bot):
    """Test sync with continuous auto_update enabled."""
    mock_bot.mimic_repo.upsert_profile = AsyncMock()
    cog = Mimic(mock_bot)
    ctx = _make_ctx()
    ctx.guild.name = "A" * 40  # Test truncation to 32 chars
    ctx.guild.icon = None
    ctx.guild.banner = None

    await cog._execute_sync(ctx, auto_update=True)

    expected_nick = "A" * 32
    ctx.guild.me.edit.assert_awaited_with(nick=expected_nick, reason="Mimic Theme Auto-Sync by AdminUser")
    mock_bot.mimic_repo.upsert_profile.assert_awaited_with(
        guild_id=999888,
        custom_name=expected_nick,
        custom_avatar=None,
        custom_banner=None,
        identity_description=f"Auto-synced persona for {'A' * 40}",
        updated_by=12345,
        auto_sync=True,
    )
    ctx.reply.assert_awaited()
    sent_embed = ctx.reply.call_args[1]["embed"]
    assert "🟢 Enabled" in sent_embed.description


@pytest.mark.asyncio
async def test_mimic_on_guild_update_listener(mock_bot):
    """Test that on_guild_update automatically applies theme changes when auto_sync is enabled."""
    mock_bot.mimic_repo.get_profile = AsyncMock(return_value={
        "guild_id": 999888,
        "auto_sync": True,
    })
    mock_bot.mimic_repo.upsert_profile = AsyncMock()
    cog = Mimic(mock_bot)

    before = MagicMock(spec=discord.Guild)
    before.id = 999888
    before.name = "Old Server Name"
    before.icon = None
    before.banner = None

    after = MagicMock(spec=discord.Guild)
    after.id = 999888
    after.name = "New Server Name"
    after.icon = MagicMock()
    after.icon.url = "https://cdn.discordapp.com/icons/999888/new_icon.png"
    after.banner = None
    after.me = MagicMock(spec=discord.Member)
    after.me.guild_permissions.change_nickname = True
    after.me.edit = AsyncMock()

    await cog.on_guild_update(before, after)

    after.me.edit.assert_awaited_with(nick="New Server Name", reason="Mimic Theme Auto-Sync on Server Update")
    mock_bot.mimic_repo.upsert_profile.assert_awaited_with(
        guild_id=999888,
        custom_name="New Server Name",
        custom_avatar="https://cdn.discordapp.com/icons/999888/new_icon.png",
        custom_banner=None,
        identity_description="Auto-synced persona for New Server Name",
        updated_by=0,
        auto_sync=True,
    )


@pytest.mark.asyncio
async def test_mimic_profile_extended_fields_sqlite(tmp_path):
    """Test extended MimicProfile fields (footer_text, footer_icon, author_prefix, locked) in SQLite."""
    from bot.database.sqlite_manager import SQLiteDatabaseManager

    db = SQLiteDatabaseManager(tmp_path / "mimic_ext.db")
    await db.connect()
    try:
        repo = MimicRepository(db)
        await repo.upsert_profile(
            guild_id=777,
            custom_name="KROVEX Prime",
            footer_text="Custom Footer",
            footer_icon="https://example.com/icon.png",
            author_prefix="VIP",
            locked=True,
            updated_by=42,
        )
        model = await repo.get_mimic_model(777)
        assert model is not None
        assert model.custom_name == "KROVEX Prime"
        assert model.footer_text == "Custom Footer"
        assert model.footer_icon == "https://example.com/icon.png"
        assert model.author_prefix == "VIP"
        assert model.locked is True
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_mimic_templates_crud_and_sync_sqlite(tmp_path):
    """Test MimicTemplate save, list filtering, usage_count, soft-delete, and updated_at/source_url sync."""
    from bot.database.sqlite_manager import SQLiteDatabaseManager

    db = SQLiteDatabaseManager(tmp_path / "mimic_tpl.db")
    await db.connect()
    try:
        repo = MimicRepository(db)
        saved = await repo.save_template(
            guild_id=101,
            name="welcome",
            content="Hello {user} in {server}!",
            description="Welcome message",
            tags=["greeting", "public"],
            author_id=99,
            cooldown_seconds=10,
            required_role_id=555,
            hidden=False,
            source_url="https://example.com/tpls.json",
        )
        assert saved.name == "welcome"
        assert saved.tags == ["greeting", "public"]
        assert saved.cooldown_seconds == 10
        assert saved.required_role_id == 555
        assert saved.is_active is True

        # List filtering by tag
        by_tag = await repo.list_templates(101, tag="greeting")
        assert len(by_tag) == 1
        assert await repo.list_templates(101, tag="missing") == []

        # Increment usage_count
        await repo.increment_template_usage(101, "welcome")
        fetched = await repo.get_template(101, "welcome")
        assert fetched is not None and fetched.usage_count == 1

        # Sync with older updated_at should skip; newer should update; new should create
        stats = await repo.sync_templates(
            guild_id=101,
            templates_data=[
                {"name": "welcome", "content": "Old", "updated_at": "2000-01-01 00:00:00"},
                {"name": "rules", "content": "Follow the rules!", "tags": ["admin"], "updated_at": "2099-01-01 00:00:00"},
            ],
            source_url="https://example.com/sync.json",
            author_id=99,
        )
        assert stats == {"created": 1, "updated": 0, "skipped": 1}

        # Soft delete sets is_active=False
        assert await repo.delete_template(101, "welcome", hard=False) is True
        active_list = await repo.list_templates(101, active_only=True)
        assert [t.name for t in active_list] == ["rules"]
        inactive_list = await repo.list_templates(101, active_only=False)
        assert [t.name for t in inactive_list] == ["welcome"]
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_mimic_template_role_and_cooldown_checks(tmp_path):
    """Test /mimic use enforces required_role_id, cooldown_seconds, and increments usage_count."""
    from bot.database.sqlite_manager import SQLiteDatabaseManager

    db = SQLiteDatabaseManager(tmp_path / "mimic_use.db")
    await db.connect()
    try:
        repo = MimicRepository(db)
        await repo.save_template(
            guild_id=202,
            name="vip_ping",
            content="Ping {user}!",
            cooldown_seconds=30,
            required_role_id=8888,
        )

        bot = MagicMock()
        bot.user = MagicMock(id=1, name="KROVEX")
        bot.config = MagicMock(owner_ids=[])
        bot.owner_ids = set()
        bot.mimic_repo = repo
        cog = Mimic(bot)

        # Non-owner without required role is denied
        ctx = _make_ctx(guild_id=202)
        ctx.guild.owner_id = 999999
        ctx.author.id = 54321
        ctx.author.mention = "<@54321>"
        ctx.author.roles = []
        ctx.channel = MagicMock(mention="<#10>")

        await cog._execute_use_template(ctx, "vip_ping")
        ctx.send_error.assert_awaited()
        assert "Permission Denied" in ctx.send_error.call_args[0][0]

        # Grant required role -> succeeds and increments usage_count
        ctx.send_error.reset_mock()
        role = MagicMock()
        role.id = 8888
        ctx.author.roles = [role]

        await cog._execute_use_template(ctx, "vip_ping")
        ctx.reply.assert_awaited_with(content="Ping <@54321>!")
        tpl = await repo.get_template(202, "vip_ping")
        assert tpl is not None and tpl.usage_count == 1

        # Second immediate call hits cooldown
        await cog._execute_use_template(ctx, "vip_ping")
        ctx.send_error.assert_awaited()
        assert "Cooldown Active" in ctx.send_error.call_args[0][0]
    finally:
        await db.close()

