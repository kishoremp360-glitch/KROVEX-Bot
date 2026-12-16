from __future__ import annotations

import hashlib
import ipaddress
import json
import secrets
from datetime import datetime, timezone
from typing import Any, Optional
from urllib.parse import urlparse


class DeveloperAPIManager:
    """SQLite-backed hashed API key manager and SSRF-protected webhook registry."""

    def __init__(self, db: Any = None) -> None:
        self.db = db
        self._ready = False

    async def ensure_tables(self) -> None:
        if self._ready or self.db is None:
            return
        await self.db.execute(
            """
            CREATE TABLE IF NOT EXISTS api_keys (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                key_hash TEXT NOT NULL UNIQUE,
                prefix TEXT NOT NULL,
                scopes_json TEXT NOT NULL DEFAULT '[]',
                guild_id TEXT,
                revoked INTEGER NOT NULL DEFAULT 0,
                created_by TEXT NOT NULL,
                created_at TEXT NOT NULL,
                last_used_at TEXT
            )
            """
        )
        await self.db.execute(
            """
            CREATE TABLE IF NOT EXISTS webhook_endpoints (
                id TEXT PRIMARY KEY,
                url TEXT NOT NULL,
                events_json TEXT NOT NULL DEFAULT '[]',
                secret_hash TEXT NOT NULL,
                enabled INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL
            )
            """
        )
        self._ready = True

    @staticmethod
    def _hash(raw: str) -> str:
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    @staticmethod
    def validate_webhook_url(url: str) -> str:
        parsed = urlparse(url.strip())
        if parsed.scheme != "https" or not parsed.hostname:
            raise ValueError("Webhook URL must use https:// with a valid hostname.")
        host = parsed.hostname.lower()
        if host in ("localhost", "127.0.0.1", "::1", "0.0.0.0") or host.endswith(".local"):
            raise ValueError("Localhost and internal hostnames are blocked (SSRF protection).")
        try:
            ip = ipaddress.ip_address(host)
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
                raise ValueError("Private/reserved IP addresses are blocked (SSRF protection).")
        except ValueError as exc:
            if "blocked" in str(exc):
                raise
        return url.strip()

    async def create_key(self, name: str, scopes: list[str], created_by: str, guild_id: Optional[str] = None) -> dict[str, Any]:
        await self.ensure_tables()
        key_id = secrets.token_hex(6)
        raw_key = f"kvx_{secrets.token_urlsafe(24)}"
        now = datetime.now(timezone.utc).isoformat()
        await self.db.execute(
            "INSERT INTO api_keys (id, name, key_hash, prefix, scopes_json, guild_id, revoked, created_by, created_at) VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?)",
            (key_id, name[:64], self._hash(raw_key), raw_key[:10], json.dumps(scopes), str(guild_id) if guild_id else None, str(created_by), now),
        )
        return {"id": key_id, "name": name, "api_key": raw_key, "prefix": raw_key[:10], "scopes": scopes, "guild_id": guild_id}

    async def list_keys(self) -> list[dict[str, Any]]:
        await self.ensure_tables()
        if self.db is None:
            return []
        rows = await self.db.fetchall("SELECT id, name, prefix, scopes_json, guild_id, revoked, created_at, last_used_at FROM api_keys ORDER BY created_at DESC")
        return [{**dict(r), "scopes": json.loads(r["scopes_json"] or "[]"), "revoked": bool(r["revoked"])} for r in rows]

    async def revoke_key(self, key_id: str) -> None:
        await self.ensure_tables()
        if self.db is not None:
            await self.db.execute("UPDATE api_keys SET revoked = 1 WHERE id = ?", (key_id,))

    async def authenticate_bearer(self, raw_key: str) -> Optional[dict[str, Any]]:
        await self.ensure_tables()
        if self.db is None or not raw_key:
            return None
        row = await self.db.fetchone(
            "SELECT id, scopes_json, guild_id, revoked FROM api_keys WHERE key_hash = ?",
            (self._hash(raw_key),),
        )
        if not row or row["revoked"]:
            return None
        await self.db.execute("UPDATE api_keys SET last_used_at = ? WHERE id = ?", (datetime.now(timezone.utc).isoformat(), row["id"]))
        return {"id": row["id"], "scopes": json.loads(row["scopes_json"] or "[]"), "guild_id": row["guild_id"]}
