"""KROVEX Zero-Day Phishing & Malicious Threat Intelligence Service.

Provides real-time scanning of chat messages and URLs against known malicious phishing domains,
Discord token grabbers, fake Nitro/Steam scams, and dynamic typo-squatting signatures.
"""

from __future__ import annotations

import asyncio
import re
import urllib.parse
from typing import Dict, List, Optional, Set, Tuple

import aiohttp
from bot.utils.logger import get_logger

logger = get_logger("death_bot.threat_intel")

# Standard URL detection pattern
URL_REGEX = re.compile(r"https?://(?:[a-zA-Z0-9\-\._~%]+)(?::\d+)?(?:/[^\s]*)?", re.IGNORECASE)

# Trusted official domains that must never be false-positived
OFFICIAL_TRUSTED_DOMAINS = {
    "discord.com",
    "discord.gg",
    "discordapp.com",
    "discord.media",
    "discordcdn.com",
    "steampowered.com",
    "steamcommunity.com",
    "store.steampowered.com",
    "help.steampowered.com",
    "github.com",
    "google.com",
    "youtube.com",
    "youtu.be",
    "twitter.com",
    "x.com",
    "reddit.com",
    "twitch.tv",
    "spotify.com",
}

# Curated high-confidence zero-day phishing & scam domain patterns
KNOWN_SCAM_DOMAINS = {
    # Discord impersonation domains
    "discorcl.com",
    "discorcl.gift",
    "dlscord.com",
    "dlscord.net",
    "dlscord.gift",
    "dlscord-app.com",
    "dlscord-nitro.com",
    "discorcd.com",
    "discord-app.net",
    "discord-nitro.click",
    "discord-nitro.ru",
    "discord-nitro.info",
    "discord-gift.site",
    "discord-drop.info",
    "discord-promo.com",
    "discord-airdrop.com",
    "discordgift.site",
    "discord-nitro.site",
    "discord-claim.com",
    "discord-boost.com",
    "discordapp.gift",
    "discordapp.info",
    "discorde.gift",
    "discordsteams.com",
    "discort.com",
    "discort.gift",
    # Steam scam domains
    "steamcommunitiy.com",
    "steamcomminuty.com",
    "steamcommuniity.com",
    "steancommunity.com",
    "steamcommunity.link",
    "steamcommunity.click",
    "steam-nitro.com",
    "steam-trade.ru",
    "steam-airdrop.com",
    # Verification grabbers
    "wick-verify.net",
    "wick-bot.site",
    "dyno-verify.org",
    "carlbot-verify.com",
}

# Heuristic zero-day typo-squatting regexes
DISCORD_TYPOSQUAT_REGEX = re.compile(
    r"(?:d[il1]sc[o0]r[cd][a-z0-9\-]*|d[il1]sc[o0]rd[a-z0-9\-]*)(?:-(?:app|nitro|gift|drop|event|airdrop|auth|claim|steam|promo|giveaway|boost))\.[a-z]{2,}",
    re.IGNORECASE,
)

STEAM_TYPOSQUAT_REGEX = re.compile(
    r"stea[mn]-?(?:c[o0]mm?un[il1]?t[il1]?y|trade|gift)[a-z0-9\-]*\.[a-z]{2,}",
    re.IGNORECASE,
)

SUSPICIOUS_NITRO_TLD_REGEX = re.compile(
    r"(?:nitro|free-nitro|discord-gift|discord-free)[a-z0-9\-]*\.(?:ru|xyz|gift|click|link|top|site|info|buzz|beauty|live|pw|cf|ga|gq|ml|tk)",
    re.IGNORECASE,
)

SUSPICIOUS_URL_SHORTENERS = {
    "bit.ly", "tinyurl.com", "cutt.ly", "is.gd", "rb.gy", "shorturl.at", "tiny.cc", "clck.ru",
}

SCAM_CONTEXT_KEYWORDS = ("nitro", "free gift", "airdrop", "verify", "steam", "claim", "hypesquad")

# Common Cyrillic / Greek homoglyphs used in Discord & Steam phishing domains
HOMOGLYPH_MAP = str.maketrans({
    "а": "a", "А": "a",
    "в": "b", "В": "b",
    "с": "c", "С": "c",
    "ԁ": "d", "Ԁ": "d",
    "е": "e", "Е": "e",
    "і": "i", "І": "i", "ı": "i",
    "ј": "j", "Ј": "j",
    "к": "k", "К": "k",
    "м": "m", "М": "m",
    "о": "o", "О": "o", "ο": "o",
    "р": "p", "Р": "p",
    "ѕ": "s", "Ѕ": "s",
    "т": "t", "Т": "t",
    "у": "y", "У": "y",
    "х": "x", "Х": "x",
    "п": "n",
})


def normalize_confusable_domain(netloc: str) -> Tuple[str, bool]:
    """Decode punycode and map common Unicode homoglyphs to Latin ASCII."""
    raw = netloc.lower().strip()
    is_puny = "xn--" in raw
    decoded = raw
    if is_puny:
        try:
            decoded = raw.encode("ascii").decode("idna")
        except Exception:
            decoded = raw
    normalized = decoded.translate(HOMOGLYPH_MAP)
    has_non_ascii = any(ord(ch) > 127 for ch in decoded)
    changed = (normalized != raw) or is_puny or has_non_ascii
    return normalized, changed


class ThreatIntelligenceService:
    """Evaluates URLs and message content against real-time threat intelligence feeds."""

    def __init__(self, session: Optional[aiohttp.ClientSession] = None) -> None:
        self.session = session
        self._custom_blacklist: Set[str] = set(KNOWN_SCAM_DOMAINS)
        self._last_update: Optional[float] = None
        self._is_updating = False

    @staticmethod
    def extract_urls(text: str) -> List[str]:
        """Extract all candidate URLs from raw text."""
        return URL_REGEX.findall(text)

    def is_trusted_domain(self, domain: str) -> bool:
        """Check if domain or parent domain is an official trusted service."""
        clean = domain.lower().strip()
        if clean in OFFICIAL_TRUSTED_DOMAINS:
            return True
        for trusted in OFFICIAL_TRUSTED_DOMAINS:
            if clean.endswith("." + trusted):
                return True
        return False

    def check_url(self, url: str, allowlist: Optional[List[str]] = None) -> Tuple[bool, Optional[str]]:
        """Evaluate a single URL. Returns (is_malicious, threat_reason)."""
        try:
            parsed = urllib.parse.urlparse(url)
            netloc = (parsed.netloc or parsed.path).lower().split(":")[0].strip()
            if not netloc:
                return False, None

            # Skip verified official domains or guild-allowlisted domains immediately
            if self.is_trusted_domain(netloc):
                return False, None
            if allowlist:
                for allowed in allowlist:
                    clean_allowed = str(allowed).lower().strip()
                    if clean_allowed and (netloc == clean_allowed or netloc.endswith("." + clean_allowed)):
                        return False, None

            # 0. Unicode homoglyph / punycode spoofing of trusted brands
            norm_netloc, was_confusable = normalize_confusable_domain(netloc)
            if was_confusable and (
                self.is_trusted_domain(norm_netloc)
                or "discord" in norm_netloc
                or "steam" in norm_netloc
            ):
                return True, f"Unicode Homoglyph / Punycode Phishing (`{netloc}`)"

            check_domain = norm_netloc if was_confusable else netloc

            # 1. Exact match against known blacklisted domains
            if check_domain in self._custom_blacklist:
                return True, f"Known Malicious Phishing Domain (`{netloc}`)"

            for scam_dom in self._custom_blacklist:
                if check_domain.endswith("." + scam_dom):
                    return True, f"Known Malicious Phishing Domain (`{netloc}`)"

            # 2. Discord impersonation typo-squatting
            if DISCORD_TYPOSQUAT_REGEX.search(check_domain):
                return True, f"Zero-Day Discord Impersonation Phishing (`{netloc}`)"

            # 3. Steam impersonation typo-squatting
            if STEAM_TYPOSQUAT_REGEX.search(check_domain):
                return True, f"Zero-Day Steam Scam Impersonation (`{netloc}`)"

            # 4. Suspicious Nitro + Malicious TLD patterns
            if SUSPICIOUS_NITRO_TLD_REGEX.search(check_domain):
                return True, f"Deceptive Nitro Phishing Signature (`{netloc}`)"

            # 5. Path-based token grabber signatures
            path = parsed.path.lower()
            if "verify" in path and ("discord" in netloc or "wick" in netloc or "dyno" in netloc):
                return True, f"Deceptive Token-Grabber Verification Scam (`{netloc}`)"

            return False, None
        except Exception as exc:
            logger.debug("Error checking URL '%s': %s", url, exc)
            return False, None

    def scan_message(
        self, content: str, allowlist: Optional[List[str]] = None
    ) -> Tuple[bool, Optional[str], Optional[str]]:
        """Scan raw message content. Returns (is_threat, offending_url, reason)."""
        urls = self.extract_urls(content)
        lowered = content.lower()
        has_scam_context = any(kw in lowered for kw in SCAM_CONTEXT_KEYWORDS)
        for url in urls:
            is_mal, reason = self.check_url(url, allowlist=allowlist)
            if is_mal:
                return True, url, reason
            if has_scam_context:
                try:
                    netloc = urllib.parse.urlparse(url).netloc.lower().split(":")[0].strip()
                    if allowlist and any(
                        netloc == str(a).lower().strip() or netloc.endswith("." + str(a).lower().strip())
                        for a in allowlist if str(a).strip()
                    ):
                        continue
                    if netloc in SUSPICIOUS_URL_SHORTENERS or any(netloc.endswith("." + s) for s in SUSPICIOUS_URL_SHORTENERS):
                        return True, url, f"Suspicious Shortened Scam URL (`{netloc}`)"
                except Exception:
                    pass
        return False, None, None

    async def update_feed_async(self) -> int:
        """Fetch updated malicious domain feeds in background."""
        if self._is_updating:
            return len(self._custom_blacklist)
        self._is_updating = True

        feed_url = "https://raw.githubusercontent.com/nikolaischunk/discord-phishing-links/main/domain-list.json"
        try:
            session = self.session or aiohttp.ClientSession()
            close_session = self.session is None
            try:
                async with session.get(feed_url, timeout=10) as resp:
                    if resp.status == 200:
                        data = await resp.json(content_type=None)
                        domains = data.get("domains", []) if isinstance(data, dict) else (data if isinstance(data, list) else [])
                        count = 0
                        for dom in domains:
                            if isinstance(dom, str) and "." in dom:
                                self._custom_blacklist.add(dom.lower().strip())
                                count += 1
                        logger.info("Threat intelligence feed refreshed: %d active malicious domains cached.", len(self._custom_blacklist))
                        return len(self._custom_blacklist)
            finally:
                if close_session and not session.closed:
                    await session.close()
        except Exception as err:
            logger.debug("Could not refresh remote threat intelligence feed: %s (using curated offline blacklist)", err)
        finally:
            self._is_updating = False

        return len(self._custom_blacklist)


# Singleton instance for system-wide access
_threat_service: Optional[ThreatIntelligenceService] = None


def get_threat_service() -> ThreatIntelligenceService:
    global _threat_service
    if _threat_service is None:
        _threat_service = ThreatIntelligenceService()
    return _threat_service
