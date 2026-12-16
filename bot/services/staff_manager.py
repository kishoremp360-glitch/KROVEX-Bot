from __future__ import annotations

import json
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

DEFAULT_ROLES: list[dict[str, Any]] = [
    {"name": "Owner", "rank": 100, "immutable": True, "permissions": {"*": ["view", "create", "edit", "delete", "execute", "approve"]}},
    {"name": "Co-Owner", "rank": 90, "immutable": False, "permissions": {"*": ["view", "create", "edit", "delete", "execute"]}},
    {"name": "Administrator", "rank": 80, "immutable": False, "permissions": {"dashboard": ["view", "edit"], "server_management": ["view", "edit"], "moderation": ["view", "execute"], "security": ["view", "edit", "execute"], "audit_logs": ["view"]}},
    {"name": "Head Developer", "rank": 75, "immutable": False, "permissions": {"bot_runtime": ["view", "execute"], "deployments": ["view", "execute"], "database": ["view"], "soul_ai": ["view", "edit"], "music": ["view", "edit"]}},
    {"name": "Developer", "rank": 65, "immutable": False, "permissions": {"bot_runtime": ["view"], "deployments": ["view"], "soul_ai": ["view"], "music": ["view"]}},
    {"name": "Head Moderator", "rank": 55, "immutable": False, "permissions": {"moderation": ["view", "create", "edit", "execute"], "security": ["view"], "audit_logs": ["view"]}},
    {"name": "Moderator", "rank": 45, "immutable": False, "permissions": {"moderation": ["view", "execute"], "audit_logs": ["view"]}},
    {"name": "Support Manager", "rank": 40, "immutable": False, "permissions": {"dashboard": ["view"], "server_management": ["view"], "staff_management": ["view"]}},
    {"name": "Support Staff", "rank": 30, "immutable": False, "permissions": {"dashboard": ["view"]}},
    {"name": "Analyst", "rank": 20, "immutable": False, "permissions": {"analytics": ["view"], "audit_logs": ["view"]}},
]


class StaffManager:
    """SQLite-backed staff, role, invitation, and activity manager for the Owner Command Center."""

    def __init__(self, db: Any) -> None:
        self.db = db
        self._initialized = False

    async def ensure_tables(self) -> None:
        if self._initialized or self.db is None:
            return
        await self.db.execute(
            """
            CREATE TABLE IF NOT EXISTS staff_roles (
                name TEXT PRIMARY KEY,
                rank INTEGER NOT NULL,
                immutable INTEGER NOT NULL DEFAULT 0,
                permissions_json TEXT NOT NULL
            )
            """
        )
        await self.db.execute(
            """
            CREATE TABLE IF NOT EXISTS staff_members (
                discord_id TEXT PRIMARY KEY,
                role_name TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'active',
                permissions_json TEXT NOT NULL DEFAULT '{}',
                added_by TEXT NOT NULL,
                created_at TEXT NOT NULL,
                last_active_at TEXT
            )
            """
        )
        await self.db.execute(
            """
            CREATE TABLE IF NOT EXISTS staff_invitations (
                id TEXT PRIMARY KEY,
                discord_id TEXT NOT NULL,
                role_name TEXT NOT NULL,
                token TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                expires_at TEXT NOT NULL,
                invited_by TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        await self.db.execute(
            """
            CREATE TABLE IF NOT EXISTS staff_activity_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                actor_id TEXT NOT NULL,
                action TEXT NOT NULL,
                target TEXT NOT NULL,
                details TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            )
            """
        )
        await self.db.execute(
            """
            CREATE TABLE IF NOT EXISTS guild_command_permissions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id TEXT NOT NULL,
                target_type TEXT NOT NULL,
                target_id TEXT NOT NULL,
                command_name TEXT NOT NULL,
                effect TEXT NOT NULL DEFAULT 'allow',
                expires_at TEXT,
                created_by TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        for role in DEFAULT_ROLES:
            await self.db.execute(
                """
                INSERT OR IGNORE INTO staff_roles (name, rank, immutable, permissions_json)
                VALUES (?, ?, ?, ?)
                """,
                (role["name"], role["rank"], 1 if role["immutable"] else 0, json.dumps(role["permissions"])),
            )
        self._initialized = True

    async def log_activity(self, actor_id: str, action: str, target: str, details: str = "") -> None:
        await self.ensure_tables()
        now = datetime.now(timezone.utc).isoformat()
        await self.db.execute(
            "INSERT INTO staff_activity_logs (actor_id, action, target, details, created_at) VALUES (?, ?, ?, ?, ?)",
            (str(actor_id), action, str(target), details, now),
        )

    async def get_overview(self) -> dict[str, Any]:
        await self.ensure_tables()
        roles = await self.db.fetchall("SELECT name, rank, immutable, permissions_json FROM staff_roles ORDER BY rank DESC")
        members = await self.db.fetchall("SELECT discord_id, role_name, status, permissions_json, added_by, created_at, last_active_at FROM staff_members ORDER BY created_at DESC")
        invites = await self.db.fetchall("SELECT id, discord_id, role_name, status, expires_at, invited_by, created_at FROM staff_invitations ORDER BY created_at DESC LIMIT 50")
        logs = await self.db.fetchall("SELECT id, actor_id, action, target, details, created_at FROM staff_activity_logs ORDER BY id DESC LIMIT 50")
        return {
            "roles": [
                {"name": r["name"], "rank": r["rank"], "immutable": bool(r["immutable"]), "permissions": json.loads(r["permissions_json"])}
                for r in roles
            ],
            "members": [
                {
                    "discord_id": m["discord_id"],
                    "role_name": m["role_name"],
                    "status": m["status"],
                    "permissions": json.loads(m["permissions_json"] or "{}"),
                    "added_by": m["added_by"],
                    "created_at": m["created_at"],
                    "last_active_at": m["last_active_at"],
                }
                for m in members
            ],
            "invitations": [dict(i) for i in invites],
            "activity_logs": [dict(l) for l in logs],
        }

    async def create_invitation(self, discord_id: str, role_name: str, invited_by: str) -> dict[str, Any]:
        await self.ensure_tables()
        if not discord_id.isdigit():
            raise ValueError("Discord user ID must be numeric.")
        if role_name == "Owner":
            raise ValueError("Cannot invite a user with the immutable Owner role.")
        role = await self.db.fetchone("SELECT name FROM staff_roles WHERE name = ?", (role_name,))
        if not role:
            raise ValueError(f"Unknown role: {role_name}")
        existing_member = await self.db.fetchone("SELECT discord_id FROM staff_members WHERE discord_id = ?", (discord_id,))
        if existing_member:
            raise ValueError("User is already a staff member.")
        existing_inv = await self.db.fetchone(
            "SELECT id FROM staff_invitations WHERE discord_id = ? AND status = 'pending'",
            (discord_id,),
        )
        if existing_inv:
            raise ValueError("A pending invitation already exists for this Discord user ID.")

        inv_id = secrets.token_hex(8)
        token = secrets.token_urlsafe(24)
        now = datetime.now(timezone.utc)
        expires_at = (now + timedelta(days=7)).isoformat()
        await self.db.execute(
            """
            INSERT INTO staff_invitations (id, discord_id, role_name, token, status, expires_at, invited_by, created_at)
            VALUES (?, ?, ?, ?, 'pending', ?, ?, ?)
            """,
            (inv_id, discord_id, role_name, token, expires_at, invited_by, now.isoformat()),
        )
        await self.log_activity(invited_by, "staff.invite", discord_id, f"role={role_name}")
        return {"id": inv_id, "discord_id": discord_id, "role_name": role_name, "status": "pending", "expires_at": expires_at}

    async def update_invitation(self, invite_id: str, action: str, actor_id: str) -> dict[str, Any]:
        await self.ensure_tables()
        inv = await self.db.fetchone("SELECT * FROM staff_invitations WHERE id = ?", (invite_id,))
        if not inv:
            raise ValueError("Invitation not found.")
        if inv["status"] != "pending":
            raise ValueError(f"Invitation is already {inv['status']}.")
        now = datetime.now(timezone.utc)
        if action == "accept":
            if datetime.fromisoformat(inv["expires_at"]) < now:
                await self.db.execute("UPDATE staff_invitations SET status = 'expired' WHERE id = ?", (invite_id,))
                raise ValueError("Invitation has expired.")
            await self.db.execute("UPDATE staff_invitations SET status = 'accepted' WHERE id = ?", (invite_id,))
            await self.db.execute(
                """
                INSERT OR REPLACE INTO staff_members (discord_id, role_name, status, permissions_json, added_by, created_at, last_active_at)
                VALUES (?, ?, 'active', '{}', ?, ?, ?)
                """,
                (inv["discord_id"], inv["role_name"], inv["invited_by"], now.isoformat(), now.isoformat()),
            )
            await self.log_activity(actor_id, "staff.invite.accept", inv["discord_id"], f"role={inv['role_name']}")
            return {"id": invite_id, "status": "accepted"}
        if action in ("reject", "revoke"):
            new_status = "rejected" if action == "reject" else "revoked"
            await self.db.execute("UPDATE staff_invitations SET status = ? WHERE id = ?", (new_status, invite_id))
            await self.log_activity(actor_id, f"staff.invite.{action}", inv["discord_id"], "")
            return {"id": invite_id, "status": new_status}
        raise ValueError("Invalid invitation action.")

    async def update_member_role(self, discord_id: str, role_name: str, actor_id: str) -> None:
        await self.ensure_tables()
        if role_name == "Owner":
            raise ValueError("Cannot assign immutable Owner role.")
        member = await self.db.fetchone("SELECT role_name FROM staff_members WHERE discord_id = ?", (discord_id,))
        if not member:
            raise ValueError("Staff member not found.")
        if member["role_name"] == "Owner":
            raise ValueError("Owner role is immutable and cannot be modified.")
        role = await self.db.fetchone("SELECT name FROM staff_roles WHERE name = ?", (role_name,))
        if not role:
            raise ValueError(f"Unknown role: {role_name}")
        await self.db.execute("UPDATE staff_members SET role_name = ? WHERE discord_id = ?", (role_name, discord_id))
        await self.log_activity(actor_id, "staff.role.update", discord_id, f"role={role_name}")

    async def update_member_status(self, discord_id: str, status: str, actor_id: str) -> None:
        await self.ensure_tables()
        if status not in ("active", "suspended"):
            raise ValueError("Status must be 'active' or 'suspended'.")
        member = await self.db.fetchone("SELECT role_name FROM staff_members WHERE discord_id = ?", (discord_id,))
        if not member:
            raise ValueError("Staff member not found.")
        if member["role_name"] == "Owner":
            raise ValueError("Owner cannot be suspended.")
        await self.db.execute("UPDATE staff_members SET status = ? WHERE discord_id = ?", (status, discord_id))
        await self.log_activity(actor_id, "staff.status.update", discord_id, f"status={status}")

    async def remove_member(self, discord_id: str, actor_id: str) -> None:
        await self.ensure_tables()
        member = await self.db.fetchone("SELECT role_name FROM staff_members WHERE discord_id = ?", (discord_id,))
        if not member:
            raise ValueError("Staff member not found.")
        if member["role_name"] == "Owner":
            raise ValueError("Owner cannot be removed.")
        await self.db.execute("DELETE FROM staff_members WHERE discord_id = ?", (discord_id,))
        await self.log_activity(actor_id, "staff.remove", discord_id, "")

    async def purge_expired_permissions(self) -> int:
        await self.ensure_tables()
        now = datetime.now(timezone.utc).isoformat()
        cur = await self.db.execute(
            "DELETE FROM guild_command_permissions WHERE expires_at IS NOT NULL AND expires_at < ?",
            (now,),
        )
        return getattr(cur, "rowcount", 0) or 0

    async def get_guild_permissions(self, guild_id: str) -> list[dict[str, Any]]:
        await self.purge_expired_permissions()
        rows = await self.db.fetchall(
            "SELECT id, guild_id, target_type, target_id, command_name, effect, expires_at, created_by, created_at "
            "FROM guild_command_permissions WHERE guild_id = ? ORDER BY id DESC",
            (str(guild_id),),
        )
        return [dict(r) for r in rows]

    async def set_guild_permission(
        self,
        guild_id: str,
        target_type: str,
        target_id: str,
        command_name: str,
        effect: str,
        actor_id: str,
        ttl_minutes: Optional[int] = None,
    ) -> dict[str, Any]:
        await self.ensure_tables()
        if target_type not in ("user", "role", "channel"):
            raise ValueError("target_type must be 'user', 'role', or 'channel'.")
        if effect not in ("allow", "deny"):
            raise ValueError("effect must be 'allow' or 'deny'.")
        now = datetime.now(timezone.utc)
        expires_at = (now + timedelta(minutes=ttl_minutes)).isoformat() if ttl_minutes and ttl_minutes > 0 else None
        await self.db.execute(
            """
            INSERT INTO guild_command_permissions (guild_id, target_type, target_id, command_name, effect, expires_at, created_by, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (str(guild_id), target_type, str(target_id), command_name.strip().lower(), effect, expires_at, str(actor_id), now.isoformat()),
        )
        await self.log_activity(actor_id, f"perm.{effect}", f"{guild_id}:{target_type}:{target_id}", f"cmd={command_name}")
        return {"guild_id": str(guild_id), "target_type": target_type, "target_id": str(target_id), "command_name": command_name, "effect": effect, "expires_at": expires_at}
