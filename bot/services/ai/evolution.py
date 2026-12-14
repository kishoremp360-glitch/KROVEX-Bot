"""Phase 5 SOUL AI Evolution: Per-server Knowledge, Personas, Quotas, and Read-Only Advisors."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

ALLOWED_PERSONA_STYLES = (
    "tanglish_bro",
    "professional",
    "friendly",
    "concise",
    "cyber_analyst",
)

ALLOWED_KNOWLEDGE_CATEGORIES = ("general", "rules", "faq", "guide")


class SoulKnowledgeService:
    """Guild-isolated FAQ/rules knowledge base for SOUL."""

    def __init__(self, db: Any) -> None:
        self.db = db

    async def add_entry(
        self,
        guild_id: int,
        title: str,
        content: str,
        *,
        category: str = "general",
        created_by: Optional[int] = None,
    ) -> int:
        cat = category if category in ALLOWED_KNOWLEDGE_CATEGORIES else "general"
        cursor = await self.db.execute(
            """INSERT INTO soul_knowledge_entries (guild_id, title, category, content, created_by)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(guild_id, title) DO UPDATE SET
                   category = excluded.category,
                   content = excluded.content,
                   updated_at = CURRENT_TIMESTAMP""",
            (guild_id, title.strip()[:120], cat, content.strip()[:2000], created_by),
        )
        rowid = getattr(cursor, "lastrowid", 0)
        return rowid if isinstance(rowid, int) else 0

    async def list_entries(
        self,
        guild_id: int,
        *,
        category: Optional[str] = None,
        limit: int = 25,
    ) -> List[Dict[str, Any]]:
        safe_limit = max(1, min(limit, 50))
        if category and category in ALLOWED_KNOWLEDGE_CATEGORIES:
            rows = await self.db.fetchall(
                "SELECT * FROM soul_knowledge_entries WHERE guild_id = ? AND category = ? ORDER BY id DESC LIMIT ?",
                (guild_id, category, safe_limit),
            )
        else:
            rows = await self.db.fetchall(
                "SELECT * FROM soul_knowledge_entries WHERE guild_id = ? ORDER BY id DESC LIMIT ?",
                (guild_id, safe_limit),
            )
        return [dict(r) for r in rows]

    async def search_entries(self, guild_id: int, query: str, *, limit: int = 5) -> List[Dict[str, Any]]:
        terms = [t.lower() for t in (query or "").split() if len(t) >= 2]
        if not terms:
            return []
        entries = await self.list_entries(guild_id, limit=50)
        scored: List[Tuple[int, Dict[str, Any]]] = []
        for entry in entries:
            haystack = f"{entry.get('title', '')} {entry.get('category', '')} {entry.get('content', '')}".lower()
            score = sum(1 for t in terms if t in haystack)
            if score > 0:
                scored.append((score, entry))
        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [item[1] for item in scored[: max(1, min(limit, 10))]]

    async def delete_entry(self, guild_id: int, entry_id: int) -> bool:
        cursor = await self.db.execute(
            "DELETE FROM soul_knowledge_entries WHERE guild_id = ? AND id = ?",
            (guild_id, entry_id),
        )
        return bool(getattr(cursor, "rowcount", 0))


class SoulPersonaService:
    """Manage per-guild SOUL configuration and persona overrides."""

    def __init__(self, db: Any) -> None:
        self.db = db

    async def get_guild_config(self, guild_id: int) -> Dict[str, Any]:
        row = await self.db.fetchone(
            "SELECT * FROM soul_guild_settings WHERE guild_id = ?",
            (guild_id,),
        )
        if not row:
            await self.db.execute("INSERT OR IGNORE INTO soul_guild_settings (guild_id) VALUES (?)", (guild_id,))
            row = await self.db.fetchone("SELECT * FROM soul_guild_settings WHERE guild_id = ?", (guild_id,))
        return dict(row) if row else {
            "guild_id": guild_id,
            "enabled": 1,
            "personality_style": "tanglish_bro",
            "persona_prompt": "",
            "cooldown_seconds": 3.0,
            "daily_quota_limit": 500,
            "user_daily_limit": 40,
        }

    async def configure_guild(
        self,
        guild_id: int,
        *,
        enabled: Optional[bool] = None,
        personality_style: Optional[str] = None,
        persona_prompt: Optional[str] = None,
        daily_quota_limit: Optional[int] = None,
        user_daily_limit: Optional[int] = None,
        cooldown_seconds: Optional[float] = None,
    ) -> Dict[str, Any]:
        await self.get_guild_config(guild_id)
        updates: List[str] = []
        params: List[Any] = []
        if enabled is not None:
            updates.append("enabled = ?")
            params.append(1 if enabled else 0)
        if personality_style is not None:
            if personality_style not in ALLOWED_PERSONA_STYLES:
                raise ValueError(f"Unsupported persona style '{personality_style}'.")
            updates.append("personality_style = ?")
            params.append(personality_style)
        if persona_prompt is not None:
            updates.append("persona_prompt = ?")
            params.append(persona_prompt.strip()[:600])
        if daily_quota_limit is not None:
            updates.append("daily_quota_limit = ?")
            params.append(max(1, min(int(daily_quota_limit), 50000)))
        if user_daily_limit is not None:
            updates.append("user_daily_limit = ?")
            params.append(max(1, min(int(user_daily_limit), 5000)))
        if cooldown_seconds is not None:
            updates.append("cooldown_seconds = ?")
            params.append(max(0.0, min(float(cooldown_seconds), 120.0)))
        if updates:
            updates.append("updated_at = CURRENT_TIMESTAMP")
            params.append(guild_id)
            await self.db.execute(
                f"UPDATE soul_guild_settings SET {', '.join(updates)} WHERE guild_id = ?",
                tuple(params),
            )
        return await self.get_guild_config(guild_id)


class SoulQuotaService:
    """Per-guild and per-user daily AI quota enforcement."""

    def __init__(self, db: Any) -> None:
        self.db = db

    @staticmethod
    def _today() -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m-%d")

    async def get_usage_summary(self, guild_id: int, user_id: Optional[int] = None) -> Dict[str, int]:
        today = self._today()
        g_row = await self.db.fetchone(
            "SELECT COALESCE(SUM(request_count), 0) AS total FROM soul_usage_counters WHERE guild_id = ? AND usage_date = ?",
            (guild_id, today),
        )
        guild_used = int(g_row["total"]) if g_row else 0
        user_used = 0
        if user_id is not None:
            u_row = await self.db.fetchone(
                "SELECT request_count FROM soul_usage_counters WHERE guild_id = ? AND user_id = ? AND usage_date = ?",
                (guild_id, user_id, today),
            )
            user_used = int(u_row["request_count"]) if u_row else 0
        return {"guild_used": guild_used, "user_used": user_used}

    async def check_and_increment(
        self,
        guild_id: int,
        user_id: int,
        *,
        guild_limit: int = 500,
        user_limit: int = 40,
    ) -> Tuple[bool, str, Dict[str, int]]:
        counts = await self.get_usage_summary(guild_id, user_id)
        if counts["guild_used"] >= guild_limit:
            return False, f"Server daily SOUL quota reached ({counts['guild_used']}/{guild_limit}).", counts
        if counts["user_used"] >= user_limit:
            return False, f"Your daily SOUL quota reached ({counts['user_used']}/{user_limit}).", counts

        today = self._today()
        await self.db.execute(
            """INSERT INTO soul_usage_counters (guild_id, user_id, usage_date, request_count)
               VALUES (?, ?, ?, 1)
               ON CONFLICT(guild_id, user_id, usage_date) DO UPDATE SET
                   request_count = request_count + 1""",
            (guild_id, user_id, today),
        )
        counts["guild_used"] += 1
        counts["user_used"] += 1
        return True, "OK", counts


class SoulHelpDeskAdvisor:
    """Read-only AI Help Desk summarization and moderation advisory (never auto-punishes)."""

    @staticmethod
    def summarize_messages(messages: List[Dict[str, Any]], *, subject: str = "Inquiry") -> str:
        if not messages:
            return f"**Subject:** {subject}\nNo messages recorded yet."
        participants = {m.get("sender_id") for m in messages if m.get("sender_id")}
        staff_msgs = sum(1 for m in messages if m.get("is_staff"))
        latest = str(messages[-1].get("content", ""))[:220]
        return (
            f"**Subject:** {subject}\n"
            f"**Messages:** {len(messages)} ({staff_msgs} staff, {len(messages) - staff_msgs} member)\n"
            f"**Participants:** {len(participants)}\n"
            f"**Latest Update:** {latest}"
        )

    @staticmethod
    def moderation_advisory(cases: List[Any], *, target_label: str = "Member") -> Dict[str, Any]:
        """Return a strictly read-only moderation recommendation based on case history."""
        total = len(cases)
        actions: Dict[str, int] = {}
        for c in cases:
            act = getattr(c, "action", None) or (c.get("action") if isinstance(c, dict) else "UNKNOWN")
            actions[str(act)] = actions.get(str(act), 0) + 1

        if total == 0:
            risk = "LOW"
            recommendation = "No prior cases. Standard friendly reminder if needed."
        elif total <= 2:
            risk = "MODERATE"
            recommendation = "Consider a formal warning or short timeout after human review."
        else:
            risk = "HIGH"
            recommendation = "Repeated history detected. Recommend senior moderator review before any escalation."

        return {
            "advisory_only": True,
            "target": target_label,
            "total_cases": total,
            "actions": actions,
            "risk_level": risk,
            "recommendation": recommendation,
        }
