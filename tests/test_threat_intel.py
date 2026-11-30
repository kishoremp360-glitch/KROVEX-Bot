"""Unit tests for KROVEX Zero-Day Threat Intelligence & Phishing Protection Subsystem."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock
import pytest
import discord

from bot.services.threat_intelligence import ThreatIntelligenceService, get_threat_service
from bot.services.automod_service import AutoModService


def test_trusted_domains_pass():
    """Verify official Discord, Steam, Google, and YouTube links are NEVER flagged."""
    svc = ThreatIntelligenceService()
    trusted = [
        "https://discord.com/channels/123/456",
        "https://discord.gg/invitecode",
        "https://store.steampowered.com/app/10",
        "https://steamcommunity.com/id/gaben",
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        "https://github.com/torvalds/linux",
        "https://x.com/discord",
    ]
    for url in trusted:
        is_mal, reason = svc.check_url(url)
        assert not is_mal, f"Expected {url} to pass, but got flagged: {reason}"


def test_known_phishing_domains_detected():
    """Verify known blacklisted scam domains are reliably flagged."""
    svc = ThreatIntelligenceService()
    malicious = [
        "https://discorcl.com/nitro",
        "https://dlscord-nitro.com/gift",
        "http://steamcommunitiy.com/trade/12345",
        "https://discord-nitro.click/claim",
        "https://wick-verify.net/auth",
    ]
    for url in malicious:
        is_mal, reason = svc.check_url(url)
        assert is_mal, f"Expected {url} to be flagged as malicious."
        assert reason is not None


def test_zero_day_typosquatting_detected():
    """Verify heuristic typo-squatting regex catches brand new unknown scam variants."""
    svc = ThreatIntelligenceService()
    zero_day_links = [
        "https://discord-nitro-free-drop.xyz",
        "https://dlscord-steam-promo.ru",
        "https://free-nitro-gifts.top",
        "https://steancommunity-trade.com",
    ]
    for url in zero_day_links:
        is_mal, reason = svc.check_url(url)
        assert is_mal, f"Expected zero-day link {url} to be caught."


@pytest.mark.asyncio
async def test_automod_service_phishing_enforcement():
    """Verify AutoModService intercepts phishing message, times out user for 1h, and logs incident."""
    bot = MagicMock()
    bot.db = MagicMock()
    bot.db.fetchone = AsyncMock(return_value={"enabled": 1, "phishing_protection": 1})
    bot.db.fetchall = AsyncMock(return_value=[])
    bot.db.execute = AsyncMock()

    service = AutoModService(bot)

    message = MagicMock(spec=discord.Message)
    message.guild = MagicMock(spec=discord.Guild)
    message.guild.id = 999888
    message.guild.name = "Secured Guild"
    message.guild.owner_id = 111111  # Author is NOT owner
    message.author = MagicMock(spec=discord.Member)
    message.author.id = 222222
    message.author.bot = False
    message.author.guild_permissions.administrator = False
    message.author.timeout = AsyncMock()
    message.channel = MagicMock(spec=discord.TextChannel)
    message.channel.id = 333333
    message.channel.send = AsyncMock()
    message.delete = AsyncMock()
    message.content = "Claim your free discord nitro here: https://discorcl.gift/free-nitro"

    await service.on_message(message)

    # Message must be deleted
    message.delete.assert_awaited()
    # Member must be timed out for 3600 seconds (1 hour)
    message.author.timeout.assert_awaited()
    # Violation logged in database
    bot.db.execute.assert_awaited()
    insert_call = bot.db.execute.call_args[0]
    assert "INSERT INTO automod_violations" in insert_call[0]
    assert insert_call[1][2] == "phishing_threat"
