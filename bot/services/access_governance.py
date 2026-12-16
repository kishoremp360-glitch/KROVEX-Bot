"""KROVEX Advanced Identity, Permissions & Access Governance V2."""

from __future__ import annotations

import json
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional


class AccessGovernanceError(Exception):
    """Base error for access governance violations."""


class EscalationDeniedError(AccessGovernanceError):
    """Raised when a user attempts privilege escalation or unauthorized owner action."""


class ApprovalError(AccessGovernanceError):
    """Raised on invalid, expired, or self-approved requests."""


PERMISSION_REGISTRY: dict[str, list[str]] = {
    "moderation": ["cases.view", "warnings.create", "members.timeout", "members.kick_ban", "appeals.manage", "evidence.review"],
    "tickets": ["view", "claim", "assign", "close_reopen", "transcripts.view", "settings.manage"],
    "security": ["incidents.view", "incidents.ack", "settings.manage", "emergency.manage"],
    "automation": ["workflows.view", "workflows.create", "workflows.edit", "workflows.activate", "workflows.delete"],
    "vault": ["status.view", "backup.create", "recovery.inspect", "recovery.test", "restore.request", "restore.execute"],
    "ai": ["tools.use", "usage.view", "settings.manage", "routing.manage"],
    "dashboard": ["analytics.view", "modules.manage", "staff.manage", "audit.view", "settings.manage"],
}

DEFAULT_GOV_ROLES: list[dict[str, Any]] = [
    {"name": "Bot Owner", "rank": 100, "immutable": True, "permissions": ["*"]},
    {"name": "Owner Assistant", "rank": 90, "immutable": False, "permissions": ["dashboard.*", "security.*", "moderation.*", "tickets.*", "automation.*", "vault.status.view", "vault.backup.create"]},
    {"name": "Administrator", "rank": 80, "immutable": False, "permissions": ["dashboard.*", "moderation.*", "tickets.*", "security.incidents.view", "security.incidents.ack", "automation.*"]},
    {"name": "Security Manager", "rank": 70, "immutable": False, "permissions": ["security.*", "moderation.cases.view", "dashboard.audit.view"]},
    {"name": "Head Moderator", "rank": 60, "immutable": False, "permissions": ["moderation.*", "tickets.view", "tickets.claim"]},
    {"name": "Moderator", "rank": 50, "immutable": False, "permissions": ["moderation.cases.view", "moderation.warnings.create", "moderation.members.timeout"]},
    {"name": "Support Manager", "rank": 40, "immutable": False, "permissions": ["tickets.*"]},
    {"name": "Support Staff", "rank": 30, "immutable": False, "permissions": ["tickets.view", "tickets.claim", "tickets.close_reopen"]},
    {"name": "Analyst", "rank": 20, "immutable": False, "permissions": ["dashboard.analytics.view", "dashboard.audit.view"]},
]


class AccessGovernanceService:
    """Centralized RBAC, temporary access, approval workflow, and immutable audit service."""

    def __init__(self, db_path: Path, bot_owner_ids: Optional[set[int]] = None) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.bot_owner_ids: set[int] = set(bot_owner_ids or set())
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS gov_roles (
                    name TEXT PRIMARY KEY,
                    rank INTEGER NOT NULL,
                    immutable INTEGER NOT NULL DEFAULT 0,
                    permissions_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS gov_staff (
                    guild_id TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    role_name TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'active',
                    allow_json TEXT NOT NULL DEFAULT '[]',
                    deny_json TEXT NOT NULL DEFAULT '[]',
                    notes TEXT NOT NULL DEFAULT '',
                    expires_at TEXT,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (guild_id, user_id)
                );
                CREATE TABLE IF NOT EXISTS gov_temp_grants (
                    grant_id TEXT PRIMARY KEY,
                    guild_id TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    permission TEXT NOT NULL,
                    granted_by TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    revoked INTEGER NOT NULL DEFAULT 0
                );
                CREATE INDEX IF NOT EXISTS idx_temp_grants_user ON gov_temp_grants(guild_id, user_id);
                CREATE TABLE IF NOT EXISTS gov_approvals (
                    request_id TEXT PRIMARY KEY,
                    guild_id TEXT NOT NULL,
                    action TEXT NOT NULL,
                    requester_id TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    approver_id TEXT,
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    decided_at TEXT
                );
                CREATE TABLE IF NOT EXISTS gov_audit_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    actor_id TEXT NOT NULL,
                    target_id TEXT NOT NULL DEFAULT '',
                    guild_id TEXT NOT NULL DEFAULT 'global',
                    action TEXT NOT NULL,
                    outcome TEXT NOT NULL,
                    details TEXT NOT NULL DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS gov_revoked_sessions (
                    session_id TEXT PRIMARY KEY,
                    revoked_at TEXT NOT NULL,
                    reason TEXT NOT NULL DEFAULT ''
                );
                """
            )
            for role in DEFAULT_GOV_ROLES:
                conn.execute(
                    "INSERT OR IGNORE INTO gov_roles (name, rank, immutable, permissions_json) VALUES (?, ?, ?, ?)",
                    (role["name"], role["rank"], 1 if role["immutable"] else 0, json.dumps(role["permissions"])),
                )

    def _audit(self, actor_id: int | str, action: str, outcome: str, target_id: int | str = "", guild_id: str = "global", details: str = "") -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO gov_audit_log (timestamp, actor_id, target_id, guild_id, action, outcome, details) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (datetime.now(timezone.utc).isoformat(), str(actor_id), str(target_id), str(guild_id), action, outcome, details),
            )

    @staticmethod
    def _match_perm(granted: str, required: str) -> bool:
        if granted == "*" or granted == required:
            return True
        if granted.endswith(".*"):
            prefix = granted[:-1]
            return required.startswith(prefix)
        return False

    def assign_staff(
        self,
        actor_id: int,
        guild_id: str,
        user_id: int,
        role_name: str,
        allow: Optional[list[str]] = None,
        deny: Optional[list[str]] = None,
        expires_at: Optional[str] = None,
        notes: str = "",
    ) -> None:
        if role_name == "Bot Owner" and actor_id not in self.bot_owner_ids:
            self._audit(actor_id, "STAFF_ASSIGN", "denied", target_id=user_id, guild_id=guild_id, details="Attempted Bot Owner escalation")
            raise EscalationDeniedError("Only a Bot Owner can assign the Bot Owner role.")
        with self._connect() as conn:
            role = conn.execute("SELECT name FROM gov_roles WHERE name = ?", (role_name,)).fetchone()
            if not role:
                raise AccessGovernanceError(f"Unknown role: {role_name}")
            conn.execute(
                """
                INSERT OR REPLACE INTO gov_staff
                (guild_id, user_id, role_name, status, allow_json, deny_json, notes, expires_at, updated_at)
                VALUES (?, ?, ?, 'active', ?, ?, ?, ?, ?)
                """,
                (
                    str(guild_id),
                    str(user_id),
                    role_name,
                    json.dumps(allow or []),
                    json.dumps(deny or []),
                    notes,
                    expires_at,
                    datetime.now(timezone.utc).isoformat(),
                ),
            )
        self._audit(actor_id, "STAFF_ASSIGN", "success", target_id=user_id, guild_id=guild_id, details=f"role={role_name}")

    def suspend_staff(self, actor_id: int, guild_id: str, user_id: int, reason: str = "") -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE gov_staff SET status = 'suspended', updated_at = ? WHERE guild_id = ? AND user_id = ?",
                (datetime.now(timezone.utc).isoformat(), str(guild_id), str(user_id)),
            )
        self._audit(actor_id, "STAFF_SUSPEND", "success", target_id=user_id, guild_id=guild_id, details=reason)

    def grant_temporary_permission(self, actor_id: int, guild_id: str, user_id: int, permission: str, ttl_seconds: int) -> str:
        if permission == "*" and actor_id not in self.bot_owner_ids:
            raise EscalationDeniedError("Only a Bot Owner can grant wildcard permissions.")
        grant_id = f"tmp_{secrets.token_hex(6)}"
        expires_at = (datetime.now(timezone.utc) + timedelta(seconds=max(1, ttl_seconds))).isoformat()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO gov_temp_grants (grant_id, guild_id, user_id, permission, granted_by, expires_at) VALUES (?, ?, ?, ?, ?, ?)",
                (grant_id, str(guild_id), str(user_id), permission, str(actor_id), expires_at),
            )
        self._audit(actor_id, "TEMP_GRANT", "success", target_id=user_id, guild_id=guild_id, details=f"{permission} ({ttl_seconds}s)")
        return grant_id

    def check_permission(self, user_id: int, guild_id: str, permission: str) -> bool:
        if user_id in self.bot_owner_ids:
            return True

        now = datetime.now(timezone.utc)
        with self._connect() as conn:
            staff = conn.execute(
                "SELECT * FROM gov_staff WHERE guild_id = ? AND user_id = ?",
                (str(guild_id), str(user_id)),
            ).fetchone()
            if not staff or staff["status"] != "active":
                return False
            if staff["expires_at"] and datetime.fromisoformat(staff["expires_at"]) <= now:
                return False

            deny_list = json.loads(staff["deny_json"])
            if any(self._match_perm(d, permission) for d in deny_list):
                return False

            allow_list = json.loads(staff["allow_json"])
            if any(self._match_perm(a, permission) for a in allow_list):
                return True

            temp_rows = conn.execute(
                "SELECT permission, expires_at FROM gov_temp_grants WHERE guild_id = ? AND user_id = ? AND revoked = 0",
                (str(guild_id), str(user_id)),
            ).fetchall()
            for tr in temp_rows:
                if datetime.fromisoformat(tr["expires_at"]) > now and self._match_perm(tr["permission"], permission):
                    return True

            role = conn.execute("SELECT permissions_json FROM gov_roles WHERE name = ?", (staff["role_name"],)).fetchone()
            if role:
                role_perms = json.loads(role["permissions_json"])
                if any(self._match_perm(rp, permission) for rp in role_perms):
                    return True
        return False

    def create_approval_request(self, requester_id: int, guild_id: str, action: str, reason: str, ttl_seconds: int = 900) -> str:
        req_id = f"apr_{secrets.token_hex(6)}"
        now = datetime.now(timezone.utc)
        expires_at = (now + timedelta(seconds=max(60, ttl_seconds))).isoformat()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO gov_approvals (request_id, guild_id, action, requester_id, reason, status, created_at, expires_at) VALUES (?, ?, ?, ?, ?, 'pending', ?, ?)",
                (req_id, str(guild_id), action, str(requester_id), reason, now.isoformat(), expires_at),
            )
        self._audit(requester_id, "APPROVAL_REQUEST", "pending", guild_id=guild_id, details=f"{req_id}:{action}")
        return req_id

    def decide_approval(self, approver_id: int, request_id: str, approve: bool) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM gov_approvals WHERE request_id = ?", (request_id,)).fetchone()
            if not row:
                raise ApprovalError("Approval request not found.")
            if row["status"] != "pending":
                raise ApprovalError(f"Approval request already {row['status']}.")
            if datetime.fromisoformat(row["expires_at"]) <= now:
                conn.execute("UPDATE gov_approvals SET status = 'expired' WHERE request_id = ?", (request_id,))
                raise ApprovalError("Approval request has expired.")
            if str(approver_id) == row["requester_id"]:
                raise ApprovalError("Requester cannot approve their own request.")
            new_status = "approved" if approve else "rejected"
            conn.execute(
                "UPDATE gov_approvals SET status = ?, approver_id = ?, decided_at = ? WHERE request_id = ?",
                (new_status, str(approver_id), now.isoformat(), request_id),
            )
        self._audit(approver_id, "APPROVAL_DECIDE", new_status, target_id=row["requester_id"], guild_id=row["guild_id"], details=request_id)
        return {"request_id": request_id, "status": new_status, "approver_id": str(approver_id)}

    def revoke_session(self, actor_id: int, session_id: str, reason: str = "") -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO gov_revoked_sessions (session_id, revoked_at, reason) VALUES (?, ?, ?)",
                (session_id, datetime.now(timezone.utc).isoformat(), reason),
            )
        self._audit(actor_id, "SESSION_REVOKE", "success", target_id=session_id, details=reason)

    def is_session_revoked(self, session_id: str) -> bool:
        with self._connect() as conn:
            row = conn.execute("SELECT 1 FROM gov_revoked_sessions WHERE session_id = ?", (session_id,)).fetchone()
        return row is not None

    def get_audit_log(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM gov_audit_log ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]
