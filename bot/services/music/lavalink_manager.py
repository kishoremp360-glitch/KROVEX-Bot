"""Lavalink v4 / Wavelink v3 node pool manager for KROVEX Music."""

from __future__ import annotations

import asyncio
import os
from typing import Any, Dict, List, Optional, Tuple

import aiohttp

from bot.utils.logger import get_logger

logger = get_logger("death_bot.music.lavalink")

try:
    import wavelink
    HAS_WAVELINK = True
except ImportError:
    wavelink = None  # type: ignore
    HAS_WAVELINK = False

PUBLIC_NODE_LIST_URL = "https://lavalink-list.ajieblogs.eu.org/All"

CURATED_PUBLIC_V4_NODES: List[Dict[str, str]] = [
    {"uri": "https://v4.lavalink.rocks:443", "password": "horizxon.tech", "identifier": "public-lavalink-rocks"},
    {"uri": "https://lavalinkv4.serenetia.com:443", "password": "https://dsc.gg/ajidevserver", "identifier": "public-serenetia-ssl"},
    {"uri": "http://lavalinkv4.serenetia.com:80", "password": "https://dsc.gg/ajidevserver", "identifier": "public-serenetia-http"},
    {"uri": "http://free-lava.heavencloud.in:4000", "password": "heavencloud.in", "identifier": "public-heavencloud"},
    {"uri": "https://lavalink-v4.huntolls-bot.xyz:443", "password": "youshallnotpass", "identifier": "public-huntolls"},
]


def _env_truthy(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


class LavalinkManager:
    """Manages Wavelink v3 connections to private and/or public Lavalink v4 nodes."""

    def __init__(self) -> None:
        has_private = bool((os.getenv("LAVALINK_URI") or "").strip() or (os.getenv("LAVALINK_HOST") or "").strip())
        self.enabled: bool = HAS_WAVELINK and _env_truthy("LAVALINK_ENABLED", default=has_private)
        self.use_public_fallback: bool = _env_truthy("LAVALINK_PUBLIC_FALLBACK", default=False)
        self._connecting: bool = False
        self._last_error: Optional[str] = None

    def get_configured_node_specs(self) -> List[Dict[str, str]]:
        """Return configured private node specs from environment variables."""
        specs: List[Dict[str, str]] = []
        uri = (os.getenv("LAVALINK_URI") or "").strip().rstrip("/")
        host = (os.getenv("LAVALINK_HOST") or "").strip()
        port = (os.getenv("LAVALINK_PORT") or "2333").strip()
        password = (os.getenv("LAVALINK_PASSWORD") or "youshallnotpass").strip()
        secure = _env_truthy("LAVALINK_SECURE", default=False)

        if uri:
            if "://" not in uri:
                scheme = "https" if (secure or uri.endswith(":443") or ".railway.app" in uri) else "http"
                uri = f"{scheme}://{uri}"
            specs.append({
                "uri": uri,
                "password": password,
                "identifier": "krovex-primary",
            })
        elif host:
            scheme = "https" if secure else "http"
            specs.append({
                "uri": f"{scheme}://{host}:{port}",
                "password": password,
                "identifier": "krovex-primary",
            })
        return specs

    async def fetch_public_v4_nodes(self, limit: int = 5) -> List[Dict[str, str]]:
        """Fetch live public Lavalink v4 SSL nodes, falling back to curated list."""
        nodes: List[Dict[str, str]] = []
        try:
            timeout = aiohttp.ClientTimeout(total=5.0)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.get(PUBLIC_NODE_LIST_URL) as resp:
                    if resp.status == 200:
                        data = await resp.json(content_type=None)
                        if isinstance(data, list):
                            for idx, item in enumerate(data):
                                if not isinstance(item, dict):
                                    continue
                                ver = str(item.get("version", "")).lower()
                                if ver and not ver.startswith("v4") and not ver.startswith("4"):
                                    continue
                                host = item.get("host")
                                port = item.get("port", 443)
                                pwd = item.get("password")
                                secure = bool(item.get("secure", False))
                                if host and pwd:
                                    scheme = "https" if secure else "http"
                                    nodes.append({
                                        "uri": f"{scheme}://{host}:{port}",
                                        "password": str(pwd),
                                        "identifier": f"public-{idx}-{host}",
                                    })
                                    if len(nodes) >= limit:
                                        break
        except Exception as err:
            logger.debug("Could not fetch live public Lavalink list: %s", err)

        if not nodes:
            nodes = list(CURATED_PUBLIC_V4_NODES)
        return nodes

    async def connect(self, bot: Any) -> Tuple[bool, str]:
        """Connect to configured private Lavalink node, or public v4 fallback pool."""
        if not HAS_WAVELINK or wavelink is None:
            self._last_error = "wavelink is not installed."
            return False, self._last_error
        if not self.enabled:
            self._last_error = "LAVALINK_ENABLED is false."
            return False, self._last_error
        if self._connecting:
            return self.is_ready(), "Connection attempt already in progress."

        self._connecting = True
        try:
            specs = self.get_configured_node_specs()
            if not specs and self.use_public_fallback:
                specs = await self.fetch_public_v4_nodes()

            if not specs:
                self._last_error = "No Lavalink nodes configured."
                return False, self._last_error

            for spec in specs:
                node_id = spec["identifier"]
                # Skip if already connected
                existing = wavelink.Pool.nodes.get(node_id)
                if existing and existing.status == wavelink.NodeStatus.CONNECTED:
                    return True, f"Connected to `{node_id}` ({spec['uri']})"

                try:
                    node = wavelink.Node(
                        identifier=node_id,
                        uri=spec["uri"],
                        password=spec["password"],
                        retries=2,
                    )
                    await asyncio.wait_for(
                        wavelink.Pool.connect(nodes=[node], client=bot, cache_capacity=100),
                        timeout=15.0,
                    )
                    for _ in range(40):
                        if node.status != wavelink.NodeStatus.CONNECTING:
                            break
                        await asyncio.sleep(0.25)
                    if node.status == wavelink.NodeStatus.CONNECTED:
                        self._last_error = None
                        logger.info("Wavelink connected to Lavalink v4 node '%s' (%s)", node_id, spec["uri"])
                        return True, f"Connected to `{node_id}` ({spec['uri']})"
                    err_msg = f"status={node.status}"
                    self._last_error = f"{node_id}: {err_msg}"
                    logger.warning("Lavalink node '%s' (%s) connection failed: %s", node_id, spec["uri"], err_msg)
                    try:
                        await wavelink.Pool.close()
                    except Exception:
                        pass
                except Exception as node_err:
                    err_msg = str(node_err) or type(node_err).__name__
                    self._last_error = f"{node_id}: {err_msg}"
                    if node_id == "krovex-primary":
                        logger.warning("Lavalink node '%s' (%s) connection failed: %s", node_id, spec["uri"], err_msg)
                    else:
                        logger.debug("Lavalink node '%s' unavailable: %s", node_id, err_msg)
                    try:
                        await wavelink.Pool.close()
                    except Exception:
                        pass

            return False, f"No Lavalink nodes reachable ({self._last_error or 'timeout'})."
        finally:
            self._connecting = False

    def is_ready(self) -> bool:
        """Return True if at least one Wavelink node is connected."""
        if not HAS_WAVELINK or wavelink is None:
            return False
        return any(
            n.status == wavelink.NodeStatus.CONNECTED
            for n in wavelink.Pool.nodes.values()
        )

    def get_active_node(self) -> Optional[Any]:
        """Return the first connected Wavelink node, if any."""
        if not HAS_WAVELINK or wavelink is None:
            return None
        for node in wavelink.Pool.nodes.values():
            if node.status == wavelink.NodeStatus.CONNECTED:
                return node
        return None

    def get_status_summary(self) -> Dict[str, Any]:
        """Return diagnostic summary for /music lavalink and /music status."""
        node = self.get_active_node()
        if node:
            return {
                "connected": True,
                "identifier": node.identifier,
                "uri": node.uri,
                "players": len(node.players),
                "last_error": None,
            }
        return {
            "connected": False,
            "identifier": None,
            "uri": None,
            "players": 0,
            "last_error": self._last_error,
        }
