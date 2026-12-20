"""Unit tests for the Advanced Security & Anti-Nuke Cog and Service."""

import json
from datetime import datetime, timezone, timedelta
from unittest.mock import AsyncMock, MagicMock
import pytest
import discord

from bot.cogs.security.cog import Security
from bot.services.security_service import SecurityService
from bot.core.context import UnifiedContext


@pytest.fixture
def mock_bot():
    bot = MagicMock()
    bot.user = MagicMock()
    bot.user.id = 1570428426974662718
    bot.user.name = "Death Bot"
    bot.db = MagicMock()
    bot.db_manager = bot.db
    bot.security_repo = MagicMock()
    bot.security_repo.get_settings = AsyncMock(return_value={
        "enabled": 1,
        "anti_nuke": 1,
        "anti_raid": 1,
        "anti_spam": 1,
        "anti_phishing": 1,
        "anti_bot": 1,
        "anti_webhook": 1,
        "anti_mention_spam": 1,
        "mass_ban_threshold": 3,
        "mass_kick_threshold": 3,
        "channel_del_threshold": 3,
        "role_del_threshold": 3,
        "time_window_seconds": 15,
        "punishment": "quarantine",
        "account_age_threshold_hours": 24,
        "join_rate_max": 5,
        "join_rate_seconds": 10,
        "whitelist_users": [123456],
        "whitelist_roles": [],
    })
    bot.security_repo.update_settings = AsyncMock()
    bot.security_repo.get_trusted_users = AsyncMock(return_value=[{"user_id": 123456, "added_by": 999}])
    bot.security_repo.add_trusted_user = AsyncMock()
    bot.security_repo.remove_trusted_user = AsyncMock(return_value=True)
    bot.security_repo.get_recent_incidents = AsyncMock(return_value=[])
    return bot


def _make_admin_ctx():
    ctx = MagicMock(spec=UnifiedContext)
    ctx.guild = MagicMock()
    ctx.guild.id = 111111
    ctx.guild.name = "Test Guild"
    ctx.is_interaction = False
    ctx.author = MagicMock(spec=discord.Member)
    ctx.author.id = 999
    ctx.author.guild_permissions.administrator = True
    ctx.reply = AsyncMock()
    ctx.send = AsyncMock()
    ctx.send_success = AsyncMock()
    ctx.send_error = AsyncMock()
    return ctx


@pytest.mark.asyncio
async def test_security_status(mock_bot):
    """Test securitystatus command returns status embed."""
    cog = Security(mock_bot)
    ctx = _make_admin_ctx()

    await cog._execute_securitystatus(ctx)
    ctx.send.assert_awaited_once()
    kwargs = ctx.send.call_args[1]
    assert "embed" in kwargs
    embed = kwargs["embed"]
    assert "Security Status" in embed.title


@pytest.mark.asyncio
async def test_antinuke_toggle(mock_bot):
    """Test antinuke command can enable/disable module."""
    cog = Security(mock_bot)
    ctx = _make_admin_ctx()

    await cog._execute_antinuke(ctx, "disable")
    mock_bot.security_repo.update_settings.assert_awaited_with(111111, anti_nuke=0)


@pytest.mark.asyncio
async def test_antibanthreshold_valid_and_invalid(mock_bot):
    """Test antibanthreshold validates integer bounds (1-10)."""
    cog = Security(mock_bot)
    ctx = _make_admin_ctx()

    # Valid threshold
    await cog._execute_antibanthreshold(ctx, 5)
    mock_bot.security_repo.update_settings.assert_awaited_with(111111, mass_ban_threshold=5)

    # Invalid threshold (too high)
    await cog._execute_antibanthreshold(ctx, 15)
    ctx.send_error.assert_awaited_with("Invalid Range", "Threshold must be between 1 and 10.")


@pytest.mark.asyncio
async def test_security_punishment_validation(mock_bot):
    """Test securitypunish validates allowed punishment types."""
    cog = Security(mock_bot)
    ctx = _make_admin_ctx()

    # Valid punishment
    await cog._execute_securitypunish(ctx, "ban")
    mock_bot.security_repo.update_settings.assert_awaited_with(111111, punishment="ban")

    # Invalid punishment
    await cog._execute_securitypunish(ctx, "explode")
    ctx.send_error.assert_awaited()


@pytest.mark.asyncio
async def test_security_service_tracking():
    """Test in-memory window pruning and rate tracking in SecurityService."""
    bot = MagicMock()
    service = SecurityService(bot)
    guild_id = 9999
    actor_id = 5555

    # Tracking 3 actions within 15 seconds window
    count1 = service._track(guild_id, actor_id, "mass_ban", 15)
    assert count1 == 1
    count2 = service._track(guild_id, actor_id, "mass_ban", 15)
    assert count2 == 2
    count3 = service._track(guild_id, actor_id, "mass_ban", 15)
    assert count3 == 3

    # Server owner is always whitelisted
    guild = MagicMock()
    guild.owner_id = actor_id
    assert service._is_whitelisted(actor_id, guild, "[]") is True


def _async_audit_iter(entries):
    async def _gen(*args, **kwargs):
        for e in entries:
            yield e
    return _gen


def _make_audit_entry(actor_id: int, target_id: int, age_seconds: int = 1):
    entry = MagicMock()
    entry.user = MagicMock()
    entry.user.id = actor_id
    entry.target = MagicMock()
    entry.target.id = target_id
    entry.created_at = datetime.now(timezone.utc) - timedelta(seconds=age_seconds)
    return entry


@pytest.mark.asyncio
async def test_resolve_audit_actor_target_and_recency():
    """Verify audit log correlation matches target_id and ignores stale entries."""
    bot = MagicMock()
    service = SecurityService(bot)
    now_entry_wrong_target = _make_audit_entry(actor_id=101, target_id=888, age_seconds=1)
    now_entry_right_target = _make_audit_entry(actor_id=202, target_id=777, age_seconds=2)
    stale_entry = _make_audit_entry(actor_id=303, target_id=999, age_seconds=60)

    guild = MagicMock()
    guild.id = 1111
    guild.audit_logs = _async_audit_iter([now_entry_wrong_target, now_entry_right_target, stale_entry])

    actor_id, target = await service._resolve_audit_actor(guild, discord.AuditLogAction.ban, target_id=777)
    assert actor_id == 202
    assert target.id == 777

    # Stale entry (>15s) must not match
    guild.audit_logs = _async_audit_iter([stale_entry])
    actor_id_stale, _ = await service._resolve_audit_actor(guild, discord.AuditLogAction.ban, target_id=999)
    assert actor_id_stale is None


@pytest.mark.asyncio
async def test_on_member_remove_ignores_normal_leave_and_tracks_kick(mock_bot):
    """Verify normal leaves do not increment kick counters, while verified kicks do."""
    mock_bot.security_repo.get_or_create_settings = AsyncMock(return_value={
        "enabled": 1, "anti_nuke": 1, "mass_kick_threshold": 2,
        "time_window_seconds": 15, "punishment": "log_only",
        "whitelist_users": [], "whitelist_roles": [],
    })
    mock_bot.security_repo.log_incident = AsyncMock()
    service = SecurityService(mock_bot)

    member = MagicMock(spec=discord.Member)
    member.id = 4444
    member.guild = MagicMock()
    member.guild.id = 1111
    member.guild.owner_id = 9999
    member.guild.audit_logs = _async_audit_iter([])  # Normal leave: no kick entry

    await service.on_member_remove(member)
    assert len(service._action_log[1111]) == 0

    # Now simulate an actual kick
    member.guild.audit_logs = _async_audit_iter([_make_audit_entry(actor_id=5555, target_id=4444, age_seconds=1)])
    await service.on_member_remove(member)
    assert len(service._action_log[1111]) == 1


@pytest.mark.asyncio
async def test_role_perm_escalation_and_admin_role_grant(mock_bot):
    """Verify role permission escalation and dangerous role grant listeners trigger incidents."""
    mock_bot.security_repo.get_or_create_settings = AsyncMock(return_value={
        "enabled": 1, "anti_nuke": 1, "time_window_seconds": 15,
        "punishment": "log_only", "whitelist_users": [], "whitelist_roles": [],
    })
    mock_bot.security_repo.log_incident = AsyncMock()
    service = SecurityService(mock_bot)

    guild = MagicMock()
    guild.id = 2222
    guild.owner_id = 9999
    guild.get_member = MagicMock(return_value=None)

    # 1. Safe role update (no dangerous permissions added) -> ignored
    before_role = MagicMock(spec=discord.Role)
    before_role.id = 301
    before_role.name = "Member"
    before_role.permissions = discord.Permissions(send_messages=False)
    after_role_safe = MagicMock(spec=discord.Role)
    after_role_safe.id = 301
    after_role_safe.name = "Member"
    after_role_safe.guild = guild
    after_role_safe.permissions = discord.Permissions(send_messages=True)
    await service.on_guild_role_update(before_role, after_role_safe)
    mock_bot.security_repo.log_incident.assert_not_called()

    # 2. Dangerous role update (administrator granted) -> logged
    after_role_admin = MagicMock(spec=discord.Role)
    after_role_admin.id = 301
    after_role_admin.name = "Member"
    after_role_admin.guild = guild
    after_role_admin.permissions = discord.Permissions(administrator=True)
    guild.audit_logs = _async_audit_iter([_make_audit_entry(actor_id=7777, target_id=301, age_seconds=1)])
    await service.on_guild_role_update(before_role, after_role_admin)
    assert mock_bot.security_repo.log_incident.call_count == 1
    assert mock_bot.security_repo.log_incident.call_args[0][2] == "role_perm_escalation"

    # 3. Dangerous role granted to member -> logged
    before_member = MagicMock(spec=discord.Member)
    before_member.roles = []
    after_member = MagicMock(spec=discord.Member)
    after_member.id = 8888
    after_member.guild = guild
    after_member.roles = [after_role_admin]
    guild.audit_logs = _async_audit_iter([_make_audit_entry(actor_id=7777, target_id=8888, age_seconds=1)])
    await service.on_member_update(before_member, after_member)
    assert mock_bot.security_repo.log_incident.call_count == 2
    assert mock_bot.security_repo.log_incident.call_args[0][2] == "admin_role_grant"


@pytest.mark.asyncio
async def test_channel_role_create_guild_update_and_self_protection(mock_bot):
    """Verify channel_create, role_create, guild_update, and bot self-immunity."""
    mock_bot.security_repo.get_or_create_settings = AsyncMock(return_value={
        "enabled": 1, "anti_nuke": 1, "channel_create_threshold": 1,
        "role_create_threshold": 1, "time_window_seconds": 15,
        "punishment": "log_only", "whitelist_users": [], "whitelist_roles": [],
    })
    mock_bot.security_repo.log_incident = AsyncMock()
    service = SecurityService(mock_bot)

    guild = MagicMock()
    guild.id = 3333
    guild.owner_id = 9999
    guild.get_member = MagicMock(return_value=None)

    # Bot itself creating a channel must be ignored
    ch_self = MagicMock()
    ch_self.id = 401
    ch_self.name = "bot-temp"
    ch_self.guild = guild
    guild.audit_logs = _async_audit_iter([_make_audit_entry(actor_id=mock_bot.user.id, target_id=401)])
    await service.on_guild_channel_create(ch_self)
    mock_bot.security_repo.log_incident.assert_not_called()

    # Non-whitelisted user creating channel -> logged
    guild.audit_logs = _async_audit_iter([_make_audit_entry(actor_id=6666, target_id=401)])
    await service.on_guild_channel_create(ch_self)
    assert mock_bot.security_repo.log_incident.call_args[0][2] == "channel_create"

    # Role creation -> logged
    role = MagicMock()
    role.id = 501
    role.name = "nuke-role"
    role.guild = guild
    guild.audit_logs = _async_audit_iter([_make_audit_entry(actor_id=6666, target_id=501)])
    await service.on_guild_role_create(role)
    assert mock_bot.security_repo.log_incident.call_args[0][2] == "role_create"

    # Guild name change -> logged
    guild_before = MagicMock()
    guild_before.name = "Old Name"
    guild_before.vanity_url_code = None
    guild_before.verification_level = discord.VerificationLevel.medium
    guild_after = MagicMock()
    guild_after.id = 3333
    guild_after.owner_id = 9999
    guild_after.name = "Hacked Name"
    guild_after.vanity_url_code = None
    guild_after.verification_level = discord.VerificationLevel.medium
    guild_after.get_member = MagicMock(return_value=None)
    guild_after.audit_logs = _async_audit_iter([_make_audit_entry(actor_id=6666, target_id=3333)])
    await service.on_guild_update(guild_before, guild_after)
    assert mock_bot.security_repo.log_incident.call_args[0][2] == "guild_update"


@pytest.mark.asyncio
async def test_safe_lockdown_and_unlockdown_preserves_prelocked_channels():
    """Verify safe_lockdown_guild + safe_unlockdown_guild restores pre-existing False/None overwrites."""
    from bot.services.security_service import safe_lockdown_guild, safe_unlockdown_guild

    stored_backups = {}

    class FakeDB:
        async def execute(self, sql, params=()):
            if "INSERT OR IGNORE INTO lockdown_channel_backups" in sql:
                gid, cid, val = params
                stored_backups.setdefault((gid, cid), val)
            elif "DELETE FROM lockdown_channel_backups" in sql:
                gid = params[0]
                for k in [k for k in stored_backups if k[0] == gid]:
                    del stored_backups[k]

        async def fetchall(self, sql, params=()):
            gid = params[0]
            return [
                {"channel_id": cid, "prev_send_messages": val}
                for (g, cid), val in stored_backups.items()
                if g == gid
            ]

    def _make_channel(cid: int, name: str, initial_send: bool | None):
        ch = MagicMock()
        ch.id = cid
        ch.name = name
        ov = discord.PermissionOverwrite(send_messages=initial_send)
        ch.overwrites_for = MagicMock(return_value=ov)

        async def _set_perms(role, overwrite=None, reason=None):
            ch.overwrites_for = MagicMock(return_value=overwrite)

        ch.set_permissions = AsyncMock(side_effect=_set_perms)
        return ch

    guild = MagicMock()
    guild.id = 7777
    guild.default_role = MagicMock()
    ch_general = _make_channel(10, "general", None)
    ch_announcements = _make_channel(11, "announcements", False)
    guild.text_channels = [ch_general, ch_announcements]

    db = FakeDB()
    locked_cnt, failed = await safe_lockdown_guild(guild, db, reason="Raid")
    assert locked_cnt == 2
    assert failed == []
    assert ch_general.overwrites_for(guild.default_role).send_messages is False
    assert ch_announcements.overwrites_for(guild.default_role).send_messages is False

    restored_cnt, failed_u = await safe_unlockdown_guild(guild, db, reason="All clear")
    assert restored_cnt == 2
    assert failed_u == []
    assert ch_general.overwrites_for(guild.default_role).send_messages is None
    assert ch_announcements.overwrites_for(guild.default_role).send_messages is False


@pytest.mark.asyncio
async def test_response_levels_0_through_4_and_channel_perm_guard(mock_bot):
    """Verify Response Levels 0-4 behavior and on_guild_channel_update @everyone guard."""
    service = SecurityService(mock_bot)
    guild = MagicMock()
    guild.id = 8888
    guild.name = "Guard Guild"
    guild.owner_id = 9999
    guild.owner = MagicMock()
    guild.owner.send = AsyncMock()
    guild.default_role = MagicMock()
    guild.text_channels = []
    target_member = MagicMock(spec=discord.Member)
    target_member.id = 6666
    target_member.top_role = MagicMock(position=1)
    guild.me = MagicMock()
    guild.me.top_role = MagicMock(position=10)
    guild.me.guild_permissions = discord.Permissions(ban_members=True, moderate_members=True)
    guild.get_member = MagicMock(return_value=target_member)
    guild.ban = AsyncMock()
    target_member.timeout = AsyncMock()
    mock_bot.db = None

    # Level 0: monitor only -> no ban, no timeout
    mock_bot.security_repo.log_incident = AsyncMock()
    mock_bot.security_repo.get_or_create_settings = AsyncMock(return_value={
        "enabled": 1, "anti_nuke": 1, "response_level": 0,
        "punishment": "ban", "time_window_seconds": 15,
        "whitelist_users": [], "whitelist_roles": [],
    })
    await service._handle_nuke_action(guild, 6666, "channel_delete", "Deleted #x", 1)
    guild.ban.assert_not_called()
    assert mock_bot.security_repo.log_incident.call_args[0][4] == "log_only"

    # Level 2: downgrades destructive ban to non-destructive timeout
    service._action_log.clear()
    mock_bot.security_repo.get_or_create_settings = AsyncMock(return_value={
        "enabled": 1, "anti_nuke": 1, "response_level": 2,
        "punishment": "ban", "time_window_seconds": 15,
        "whitelist_users": [], "whitelist_roles": [],
    })
    await service._handle_nuke_action(guild, 6666, "channel_delete", "Deleted #y", 1)
    guild.ban.assert_not_called()
    target_member.timeout.assert_awaited_once()
    assert mock_bot.security_repo.log_incident.call_args[0][4] == "timeout"

    # Level 4: emergency lockdown + owner DM
    service._action_log.clear()
    mock_bot.security_repo.get_or_create_settings = AsyncMock(return_value={
        "enabled": 1, "anti_nuke": 1, "response_level": 4,
        "punishment": "ban", "time_window_seconds": 15,
        "whitelist_users": [], "whitelist_roles": [],
    })
    await service._handle_nuke_action(guild, 6666, "channel_delete", "Deleted #z", 1)
    guild.ban.assert_awaited_once()
    guild.owner.send.assert_awaited_once()

    # Channel overwrite escalation for @everyone
    before_ch = MagicMock()
    before_ch.overwrites_for = MagicMock(return_value=discord.PermissionOverwrite(mention_everyone=None))
    after_ch = MagicMock()
    after_ch.id = 901
    after_ch.name = "general"
    after_ch.guild = guild
    after_ch.overwrites_for = MagicMock(return_value=discord.PermissionOverwrite(mention_everyone=True))
    guild.audit_logs = _async_audit_iter([_make_audit_entry(actor_id=6666, target_id=901)])
    service._action_log.clear()
    await service.on_guild_channel_update(before_ch, after_ch)
    assert mock_bot.security_repo.log_incident.call_args[0][2] == "channel_perm_escalation"


@pytest.mark.asyncio
async def test_automod_on_message_edit_blocks_phishing(mock_bot):
    """Verify AutoModService.on_message_edit inspects edited content and blocks phishing."""
    from bot.services.automod_service import AutoModService

    mock_bot.db.fetchone = AsyncMock(return_value={
        "enabled": 1, "phishing_protection": 1, "exempt_roles": "[]", "exempt_channels": "[]",
    })
    mock_bot.db.fetchall = AsyncMock(return_value=[])
    mock_bot.db.execute = AsyncMock()
    service = AutoModService(mock_bot)

    before = MagicMock(spec=discord.Message)
    before.content = "hello world"
    after = MagicMock(spec=discord.Message)
    after.id = 555
    after.content = "claim free nitro at http://discorcl-nitro.com/gift"
    after.guild = MagicMock()
    after.guild.id = 1111
    after.guild.owner_id = 9999
    after.channel = MagicMock(spec=discord.TextChannel)
    after.channel.id = 222
    after.channel.send = AsyncMock()
    after.author = MagicMock(spec=discord.Member)
    after.author.id = 3333
    after.author.bot = False
    after.author.guild_permissions = discord.Permissions(send_messages=True)
    after.author.roles = []
    after.author.timeout = AsyncMock()
    after.delete = AsyncMock()

    await service.on_message_edit(before, after)
    after.delete.assert_awaited_once()
    after.author.timeout.assert_awaited_once()


@pytest.mark.asyncio
async def test_composite_join_risk_and_auto_unlock(mock_bot):
    """Verify multi-signal join risk scoring and expired lockdown auto-recovery."""
    from bot.services.security_service import compute_join_risk_score

    safe_member = MagicMock(spec=discord.Member)
    safe_member.created_at = datetime.now(timezone.utc) - timedelta(days=90)
    safe_member.avatar = "https://cdn.discordapp.com/avatars/1/abc.png"
    safe_member.name = "alice"
    safe_member.display_name = "Alice"
    score_safe, signals_safe = compute_join_risk_score(safe_member, age_threshold_hours=24, join_count=1, join_rate_max=5)
    assert score_safe == 0
    assert signals_safe == []

    risky_member = MagicMock(spec=discord.Member)
    risky_member.created_at = datetime.now(timezone.utc) - timedelta(minutes=10)
    risky_member.avatar = None
    risky_member.name = "nitro_gift_99999"
    risky_member.display_name = "nitro_gift_99999"
    score_risky, signals_risky = compute_join_risk_score(risky_member, age_threshold_hours=24, join_count=6, join_rate_max=5)
    assert score_risky == 100
    assert "new_account(<24h)" in signals_risky
    assert "raid_burst(6/5)" in signals_risky

    # Expired lockdown recovery test
    mock_bot.db = MagicMock()
    past_iso = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
    mock_bot.db.fetchall = AsyncMock(side_effect=[
        [{"guild_id": 7777, "lockdown_auto_unlock_at": past_iso}],
        [{"channel_id": 10, "prev_send_messages": "none"}],
    ])
    mock_bot.db.execute = AsyncMock()

    guild = MagicMock()
    guild.id = 7777
    guild.default_role = MagicMock()
    ch = MagicMock()
    ch.id = 10
    ch.name = "general"
    ch.overwrites_for = MagicMock(return_value=discord.PermissionOverwrite(send_messages=False))
    ch.set_permissions = AsyncMock()
    guild.text_channels = [ch]
    mock_bot.get_guild = MagicMock(return_value=guild)

    service = SecurityService(mock_bot)
    unlocked = await service.process_expired_lockdowns()
    assert unlocked == 1
    ch.set_permissions.assert_awaited_once()


@pytest.mark.asyncio
async def test_homoglyph_phishing_and_automod_duplicate_attachment(mock_bot):
    """Verify Unicode homoglyph/shortener phishing, dangerous attachments, and duplicate spam."""
    from bot.services.threat_intelligence import ThreatIntelligenceService
    from bot.services.automod_service import AutoModService

    ti = ThreatIntelligenceService()
    # Cyrillic 'о' (U+043E) in discоrd.com
    is_mal, reason = ti.check_url("https://disc\u043erd.com/login")
    assert is_mal is True
    assert "Homoglyph" in reason

    # Official ASCII discord.com remains trusted
    assert ti.check_url("https://discord.com/channels/1/2")[0] is False

    # Shortened URL + Nitro scam context
    is_threat, url, s_reason = ti.scan_message("Claim your free nitro gift here: https://bit.ly/3xyz99")
    assert is_threat is True
    assert "Shortened" in s_reason

    # Dangerous attachment (.exe) & duplicate message spam
    mock_bot.db.fetchone = AsyncMock(return_value={
        "enabled": 1, "phishing_protection": 1, "dangerous_attachments_blocked": 1,
        "exempt_roles": "[]", "exempt_channels": "[]",
    })
    mock_bot.db.fetchall = AsyncMock(return_value=[])
    mock_bot.db.execute = AsyncMock()
    am = AutoModService(mock_bot)

    message_id = 100

    def _msg(text: str, filename: str | None = None):
        nonlocal message_id
        m = MagicMock(spec=discord.Message)
        m.id = message_id
        message_id += 1
        m.content = text
        m.guild = MagicMock(id=1111, owner_id=9999)
        m.channel = MagicMock(spec=discord.TextChannel, id=222)
        m.channel.send = AsyncMock()
        m.author = MagicMock(spec=discord.Member, id=3333, bot=False, roles=[])
        m.author.guild_permissions = discord.Permissions(send_messages=True)
        m.author.timeout = AsyncMock()
        m.delete = AsyncMock()
        m.mentions = []
        m.role_mentions = []
        m.stickers = []
        if filename:
            att = MagicMock()
            att.filename = filename
            m.attachments = [att]
        else:
            m.attachments = []
        return m

    exe_msg = _msg("check this out", filename="nitro_gen.exe")
    await am.on_message(exe_msg)
    exe_msg.delete.assert_awaited_once()
    exe_msg.author.timeout.assert_awaited_once()

    # 3 identical messages -> duplicate_spam timeout
    for i in range(3):
        dup = _msg("buy cheap coins at my server now")
        await am.on_message(dup)
    dup.delete.assert_awaited_once()
    dup.author.timeout.assert_awaited_once()


@pytest.mark.asyncio
async def test_p2_impersonation_snapshot_dashboard_and_mod_commands(mock_bot):
    """Verify P2 anti-impersonation, guild structure snapshot/diff, dashboard router, and moderation commands."""
    from bot.services.security_service import (
        is_impersonation_lookalike,
        capture_guild_structure_snapshot,
        diff_guild_structure,
    )
    from bot.dashboard.router import DashboardAPI
    from bot.cogs.moderation.cog import Moderation

    # 1. Anti-impersonation homoglyph detection
    assert is_impersonation_lookalike("Кrоvех", "Krovex") is True  # Cyrillic К, о, е, х
    assert is_impersonation_lookalike("RegularUser", "Krovex") is False

    # 2. Guild structure snapshot & diff
    role1 = MagicMock(id=10, position=2, permissions=discord.Permissions(kick_members=True))
    role1.name = "Mod"
    role1.is_default = lambda: False
    ch1 = MagicMock(id=20, type="text", position=0)
    ch1.name = "general"
    guild = MagicMock(id=555, roles=[role1], channels=[ch1])
    guild.name = "Test Guild"
    snap = capture_guild_structure_snapshot(guild)
    assert snap["sha256"]
    assert diff_guild_structure(guild, snap) == {
        "missing_roles": [],
        "missing_channels": [],
        "modified_roles": [],
    }
    # Simulate deleted channel + escalated role permission
    role1_escalated = MagicMock(id=10, position=2, permissions=discord.Permissions(administrator=True))
    role1_escalated.name = "Mod"
    role1_escalated.is_default = lambda: False
    guild_after = MagicMock(id=555, roles=[role1_escalated], channels=[])
    guild_after.name = "Test Guild"
    diff = diff_guild_structure(guild_after, snap)
    assert diff["missing_channels"] == ["general"]
    assert diff["modified_roles"] == ["Mod"]

    # 3. DashboardAPI.get_security_dashboard_data
    mock_bot.db.fetchall = AsyncMock(return_value=[])
    router = DashboardAPI(mock_bot)
    dash = await router.get_security_dashboard_data(555)
    assert dash["guild_id"] == 555
    assert dash["theme"]["primary"] == "#8B5CF6"
    assert dash["theme"]["secondary"] == "#22D3EE"

    # 4. Moderation /case and /softban
    mod_cog = Moderation(mock_bot)
    ctx = _make_admin_ctx()
    ctx.guild.me = MagicMock(top_role=MagicMock(position=10))
    ctx.guild.unban = AsyncMock()
    ctx.author.top_role = MagicMock(position=9)
    ctx.author.id = 999
    target = MagicMock(spec=discord.Member, id=4444, top_role=MagicMock(position=1))
    target.ban = AsyncMock()
    mock_bot.moderation_repo = MagicMock()
    mock_bot.moderation_repo.add_case = AsyncMock()
    await mod_cog._execute_softban(ctx, target, "Spam cleanup", delete_days=2)
    target.ban.assert_awaited_once()
    ctx.guild.unban.assert_awaited_once()
    ctx.send_success.assert_awaited_once()

    mock_bot.db.fetchone = AsyncMock(return_value={
        "case_id": 7, "user_id": 4444, "moderator_id": 999,
        "action": "SOFTBAN", "reason": "Spam cleanup", "created_at": "2026-12-07",
    })
    await mod_cog._execute_case(ctx, 7)
    ctx.reply.assert_awaited_once()


@pytest.mark.asyncio
async def test_quarantine_antibypass_and_stale_tracker_sweep(mock_bot):
    """Verify unauthorized quarantine role removal is re-applied and stale trackers are swept."""
    from bot.services.security_service import QUARANTINE_ROLE_NAME

    mock_bot.security_repo.get_or_create_settings = AsyncMock(return_value={
        "enabled": 1, "anti_nuke": 1, "whitelist_users": [123456], "whitelist_roles": [],
    })
    mock_bot.security_repo.log_incident = AsyncMock()
    service = SecurityService(mock_bot)

    q_role = MagicMock(spec=discord.Role, id=9001)
    q_role.name = QUARANTINE_ROLE_NAME

    guild = MagicMock(id=4444, owner_id=9999)
    guild.get_member = MagicMock(return_value=None)

    before_m = MagicMock(spec=discord.Member, id=5555, roles=[q_role])
    after_m = MagicMock(spec=discord.Member, id=5555, guild=guild, roles=[])
    after_m.add_roles = AsyncMock()

    # Non-whitelisted actor removes quarantine -> must re-apply and log incident
    guild.audit_logs = _async_audit_iter([_make_audit_entry(actor_id=7777, target_id=5555, age_seconds=1)])
    await service.on_member_update(before_m, after_m)
    after_m.add_roles.assert_awaited_once()
    assert mock_bot.security_repo.log_incident.call_args[0][2] == "quarantine_bypass_attempt"

    # Whitelisted actor (123456) removes quarantine -> allowed
    after_m.add_roles.reset_mock()
    guild.audit_logs = _async_audit_iter([_make_audit_entry(actor_id=123456, target_id=5555, age_seconds=1)])
    await service.on_member_update(before_m, after_m)
    after_m.add_roles.assert_not_called()

    # Stale tracker sweep evicts entries older than max_age_seconds
    service._action_log[4444].append((5555, "join", datetime.now(timezone.utc) - timedelta(hours=2)))
    removed = service._sweep_stale_trackers(max_age_seconds=3600)
    assert removed == 1
    assert 4444 not in service._action_log


@pytest.mark.asyncio
async def test_phase_b_incident_lifecycle_and_tempban_expiry(mock_bot):
    """Verify incident view/ack/close and tempban creation + scheduled expiry."""
    from bot.cogs.moderation.cog import Moderation

    sec_cog = Security(mock_bot)
    ctx = _make_admin_ctx()
    mock_bot.security_repo.get_incident = AsyncMock(return_value={
        "id": 12, "action_type": "channel_delete", "status": "open",
        "severity": "high", "actor_id": 7777, "punishment": "quarantine",
        "details": "Deleted #gen", "resolution_note": None,
    })
    mock_bot.security_repo.update_incident_status = AsyncMock(return_value=True)

    await sec_cog._execute_securityincident(ctx, "view", 12)
    ctx.reply.assert_awaited_once()

    await sec_cog._execute_securityincident(ctx, "ack", 12, note="Investigating")
    mock_bot.security_repo.update_incident_status.assert_awaited_with(111111, 12, "acknowledged", 999, note="Investigating")

    await sec_cog._execute_securityincident(ctx, "close", 12, note="False positive")
    mock_bot.security_repo.update_incident_status.assert_awaited_with(111111, 12, "closed", 999, note="False positive")

    # Tempban + expiry
    mod_cog = Moderation(mock_bot)
    ctx.guild.me = MagicMock(top_role=MagicMock(position=10))
    ctx.author.top_role = MagicMock(position=9)
    target = MagicMock(spec=discord.Member, id=6666, top_role=MagicMock(position=1))
    target.ban = AsyncMock()
    mock_bot.db.execute = AsyncMock()

    await mod_cog._execute_tempban(ctx, target, 30, "Cool off")
    target.ban.assert_awaited_once()
    mock_bot.db.execute.assert_awaited_once()

    past_exp = (datetime.now(timezone.utc) - timedelta(minutes=2)).isoformat()
    mock_bot.db.fetchall = AsyncMock(return_value=[
        {"case_id": 5, "guild_id": 111111, "user_id": 6666, "expires_at": past_exp}
    ])
    mock_bot.get_guild = MagicMock(return_value=ctx.guild)
    ctx.guild.unban = AsyncMock()
    unbanned = await mod_cog.process_expired_tempbans()
    assert unbanned == 1
    ctx.guild.unban.assert_awaited_once()


@pytest.mark.asyncio
async def test_phase_c_phishing_allowlist_and_native_automod_sync(mock_bot):
    """Verify per-guild phishing allowlist bypasses flagged domains and native AutoMod sync creates rule."""
    from bot.services.threat_intelligence import ThreatIntelligenceService
    from bot.services.automod_service import AutoModService
    from bot.cogs.automod.cog import AutoMod

    ti = ThreatIntelligenceService()
    # Without allowlist -> blocked
    assert ti.scan_message("Visit https://bit.ly/free-nitro-claim")[0] is True
    # With guild allowlist -> allowed for that guild only
    assert ti.scan_message("Visit https://bit.ly/free-nitro-claim", allowlist=["bit.ly"])[0] is False

    # Allowlist command
    am_cog = AutoMod(mock_bot)
    ctx = _make_admin_ctx()
    mock_bot.db.fetchone = AsyncMock(return_value={"phishing_allowlist": "[]"})
    mock_bot.db.execute = AsyncMock()
    mock_bot.get_cog = MagicMock(return_value=None)
    await am_cog._execute_domainallowlist(ctx, "add", "https://trusted-partner.org/path")
    ctx.send_success.assert_awaited_once()

    # Native AutoMod sync
    am_svc = AutoModService(mock_bot)
    guild = MagicMock(id=5555)
    guild.me = MagicMock()
    guild.me.guild_permissions = discord.Permissions(manage_guild=True)
    guild.fetch_automod_rules = AsyncMock(return_value=[])
    guild.create_automod_rule = AsyncMock()
    ok, msg = await am_svc.sync_native_automod(guild, settings={"enabled": 1, "bad_words_enabled": 1, "bad_words_list": '["scamword"]'})
    assert ok is True
    assert "Created" in msg
    guild.create_automod_rule.assert_awaited_once()


@pytest.mark.asyncio
async def test_auto_snapshot_changed_guilds_and_retention_prune(mock_bot):
    """Verify automatic guild structure snapshots skip unchanged hashes and retention pruning runs safely."""
    from bot.services.security_service import capture_guild_structure_snapshot
    from bot.services.automod_service import AutoModService

    ch = MagicMock(id=20, type="text", position=0)
    ch.name = "general"
    guild = MagicMock(id=777, roles=[], channels=[ch])
    guild.name = "AutoSnap Guild"
    snap = capture_guild_structure_snapshot(guild)

    mock_bot.guilds = [guild]
    mock_bot.db.fetchone = AsyncMock(side_effect=[None, {"sha256": snap["sha256"]}])
    mock_bot.db.execute = AsyncMock()

    svc = SecurityService(mock_bot)
    # 1st run: no prior snapshot -> saves 1
    assert await svc.auto_snapshot_changed_guilds() == 1
    # 2nd run: identical sha256 -> skips (0 saved)
    assert await svc.auto_snapshot_changed_guilds() == 0

    # Retention prune runs DELETE on security_incidents and automod_violations
    mock_bot.db.execute.reset_mock()
    await svc.prune_old_records(retention_days=30)
    assert mock_bot.db.execute.await_count == 2

    # AutoModService background feed task starts and unloads cleanly
    am = AutoModService(mock_bot)
    am.threat_service.update_feed_async = AsyncMock(return_value=10)
    await am.cog_load()
    assert am._feed_task is not None
    await am.cog_unload()
    assert am._feed_task.cancelling() or am._feed_task.cancelled() or am._feed_task.done()


@pytest.mark.asyncio
async def test_phase_d_security_dashboard_routes_and_cross_guild_isolation(mock_bot):
    """Verify Cyber Void security dashboard page, authorized guild fetch, and 403 cross-guild block."""
    from bot.dashboard.server import DashboardServer, SESSION_KEY

    srv = DashboardServer(
        bot=mock_bot,
        host="127.0.0.1",
        port=8080,
        oauth_client=MagicMock(),
    )
    srv.oauth_client = MagicMock()
    # User is ONLY Admin (0x8) on guild 9999 (NOT owner) and IS Owner on guild 1111
    srv.oauth_client.fetch_user_guilds = AsyncMock(return_value=[
        {"id": "1111", "permissions": 0x20, "owner": True},
        {"id": "9999", "permissions": 0x8, "owner": False},
    ])

    session = MagicMock(access_token="tok", csrf_token="csrf")
    req_forbidden = MagicMock()
    req_forbidden.match_info = {"guild_id": "9999"}
    req_forbidden.__getitem__ = lambda self, k: session if k == SESSION_KEY else None
    gid_f, err_f = await srv._authorize_guild_request(req_forbidden)
    assert gid_f is None
    assert err_f.status == 403  # Admin without owner=True must be denied!

    req_ok = MagicMock()
    req_ok.match_info = {"guild_id": "1111"}
    req_ok.__getitem__ = lambda self, k: session if k == SESSION_KEY else None
    gid_ok, err_ok = await srv._authorize_guild_request(req_ok)
    assert gid_ok == 1111
    assert err_ok is None

    page_resp = await srv.handle_security_dashboard_page(MagicMock())
    assert page_resp.status == 200
    assert "#6D5CE7" in page_resp.text
    assert "loadSec" in page_resp.text and "10000" in page_resp.text
