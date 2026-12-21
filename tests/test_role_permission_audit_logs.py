import discord

from bot.services.logging_service import (
    _diff_permissions,
    _format_permission_change_lines,
    _safe_role_name,
)


def test_diff_permissions_reports_added_permission():
    before = discord.Permissions(send_messages=True, manage_messages=False)
    after = discord.Permissions(send_messages=True, manage_messages=True)
    added, removed = _diff_permissions(before, after)
    assert "Manage Messages" in added
    assert removed == []


def test_diff_permissions_reports_removed_permission():
    before = discord.Permissions(mention_everyone=True)
    after = discord.Permissions(mention_everyone=False)
    added, removed = _diff_permissions(before, after)
    assert added == []
    assert "Mention Everyone" in removed


def test_diff_permissions_reports_multiple_changes_without_raw_bitfield():
    before = discord.Permissions(manage_messages=False, mention_everyone=True, view_channel=True)
    after = discord.Permissions(manage_messages=True, mention_everyone=False, view_channel=True)
    added, removed = _diff_permissions(before, after)
    added_text, removed_text = _format_permission_change_lines(added, removed)
    assert "Manage Messages" in added
    assert "Mention Everyone" in removed
    assert "1720" not in added_text
    assert "1720" not in removed_text
    assert "Permission bitfield changed" not in (added_text + removed_text)


def test_safe_role_name_uses_everyone_and_fallback():
    guild = type("G", (), {})()
    default_role = type("R", (), {"id": 1, "name": "@everyone"})()
    guild.default_role = default_role
    role = type("R", (), {"id": 1, "name": "@everyone", "guild": guild})()
    assert _safe_role_name(role, guild) == "@everyone"
    assert _safe_role_name(None, guild) == "Unknown Role"


def test_format_permission_change_lines_no_literal_backslash_n():
    added_text, removed_text = _format_permission_change_lines(["Manage Messages"], ["Mention Everyone"])
    assert added_text == "- Manage Messages"
    assert removed_text == "- Mention Everyone"
    assert "\\n" not in repr(added_text)
