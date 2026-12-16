from __future__ import annotations

import hashlib
import json
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

DEFAULT_PLANS = [
    {"id": "free", "name": "Free", "price_cents": 0, "features": ["moderation", "logging", "welcome", "basic_analytics"]},
    {"id": "premium", "name": "Premium", "price_cents": 999, "features": ["moderation", "logging", "welcome", "basic_analytics", "automation", "advanced_analytics", "ai_extended"]},
    {"id": "ultimate", "name": "Ultimate", "price_cents": 2499, "features": ["*"]},
]


class LicensingManager:
    """SQLite-backed Plan Registry, Entitlement Engine, and License Manager."""

    def __init__(self, db: Any = None) -> None:
        self.db = db
        self._ready = False

    async def ensure_tables(self) -> None:
        if self._ready or self.db is None:
            return
        await self.db.execute(
            """
            CREATE TABLE IF NOT EXISTS premium_plans (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                price_cents INTEGER NOT NULL DEFAULT 0,
                features_json TEXT NOT NULL
            )
            """
        )
        await self.db.execute(
            """
            CREATE TABLE IF NOT EXISTS premium_subscriptions (
                guild_id TEXT PRIMARY KEY,
                plan_id TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'active',
                expires_at TEXT,
                granted_by TEXT,
                updated_at TEXT NOT NULL
            )
            """
        )
        await self.db.execute(
            """
            CREATE TABLE IF NOT EXISTS premium_licenses (
                id TEXT PRIMARY KEY,
                key_hash TEXT NOT NULL UNIQUE,
                plan_id TEXT NOT NULL,
                guild_id TEXT,
                revoked INTEGER NOT NULL DEFAULT 0,
                expires_at TEXT,
                created_by TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        for p in DEFAULT_PLANS:
            await self.db.execute(
                "INSERT OR IGNORE INTO premium_plans (id, name, price_cents, features_json) VALUES (?, ?, ?, ?)",
                (p["id"], p["name"], p["price_cents"], json.dumps(p["features"])),
            )
        self._ready = True

    async def get_guild_plan(self, guild_id: str) -> str:
        await self.ensure_tables()
        if self.db is None:
            return "free"
        row = await self.db.fetchone(
            "SELECT plan_id, status, expires_at FROM premium_subscriptions WHERE guild_id = ?",
            (str(guild_id),),
        )
        if not row or row["status"] != "active":
            return "free"
        if row["expires_at"] and datetime.fromisoformat(row["expires_at"]) < datetime.now(timezone.utc):
            return "free"
        return row["plan_id"]

    async def check_entitlement(self, guild_id: str, feature: str) -> dict[str, Any]:
        plan_id = await self.get_guild_plan(guild_id)
        if self.db is None:
            return {"allowed": feature in DEFAULT_PLANS[0]["features"], "plan": plan_id}
        plan = await self.db.fetchone("SELECT features_json FROM premium_plans WHERE id = ?", (plan_id,))
        features = json.loads(plan["features_json"]) if plan else DEFAULT_PLANS[0]["features"]
        allowed = "*" in features or feature in features
        return {"allowed": allowed, "plan": plan_id, "feature": feature}

    async def grant_plan(self, guild_id: str, plan_id: str, granted_by: str, days: Optional[int] = None) -> dict[str, Any]:
        await self.ensure_tables()
        plan = await self.db.fetchone("SELECT id FROM premium_plans WHERE id = ?", (plan_id,))
        if not plan:
            raise ValueError(f"Unknown plan: {plan_id}")
        now = datetime.now(timezone.utc)
        expires_at = (now + timedelta(days=days)).isoformat() if days and days > 0 else None
        await self.db.execute(
            """
            INSERT INTO premium_subscriptions (guild_id, plan_id, status, expires_at, granted_by, updated_at)
            VALUES (?, ?, 'active', ?, ?, ?)
            ON CONFLICT(guild_id) DO UPDATE SET plan_id = excluded.plan_id, status = 'active', expires_at = excluded.expires_at, granted_by = excluded.granted_by, updated_at = excluded.updated_at
            """,
            (str(guild_id), plan_id, expires_at, str(granted_by), now.isoformat()),
        )
        return {"guild_id": str(guild_id), "plan_id": plan_id, "expires_at": expires_at}

    async def create_license(self, plan_id: str, created_by: str, guild_id: Optional[str] = None, days: Optional[int] = None) -> dict[str, Any]:
        await self.ensure_tables()
        lic_id = secrets.token_hex(6)
        raw_code = f"kvx_lic_{secrets.token_urlsafe(24)}"
        digest = hashlib.sha256(raw_code.encode("utf-8")).hexdigest()
        now = datetime.now(timezone.utc)
        expires_at = (now + timedelta(days=days)).isoformat() if days and days > 0 else None
        await self.db.execute(
            "INSERT INTO premium_licenses (id, key_hash, plan_id, guild_id, revoked, expires_at, created_by, created_at) VALUES (?, ?, ?, ?, 0, ?, ?, ?)",
            (lic_id, digest, plan_id, str(guild_id) if guild_id else None, expires_at, str(created_by), now.isoformat()),
        )
        return {"id": lic_id, "license_key": raw_code, "plan_id": plan_id, "guild_id": guild_id, "expires_at": expires_at}

    async def get_overview(self) -> dict[str, Any]:
        await self.ensure_tables()
        if self.db is None:
            return {"plans": DEFAULT_PLANS, "subscriptions": [], "licenses": []}
        plans = await self.db.fetchall("SELECT id, name, price_cents, features_json FROM premium_plans")
        subs = await self.db.fetchall("SELECT guild_id, plan_id, status, expires_at, granted_by, updated_at FROM premium_subscriptions ORDER BY updated_at DESC LIMIT 50")
        lics = await self.db.fetchall("SELECT id, plan_id, guild_id, revoked, expires_at, created_at FROM premium_licenses ORDER BY created_at DESC LIMIT 50")
        return {
            "plans": [{**dict(p), "features": json.loads(p["features_json"])} for p in plans],
            "subscriptions": [dict(s) for s in subs],
            "licenses": [{**dict(l), "revoked": bool(l["revoked"])} for l in lics],
        }
