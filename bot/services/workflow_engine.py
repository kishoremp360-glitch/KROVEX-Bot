"""Safe Declarative Workflow & Automation Engine for KROVEX Phase 4."""
from __future__ import annotations

import time
from typing import Any, Dict, List, Optional, Set, Tuple

import discord

from bot.core.event_bus import EventBus, KrovexEvent
from bot.utils.embeds import EmbedBuilder
from bot.utils.logger import get_logger

logger = get_logger("death_bot.services.workflow_engine")

MAX_RECURSION_DEPTH = 3

ALLOWED_TRIGGERS = (
    "member.join",
    "member.leave",
    "message.create",
    "mod.case_updated",
    "mod.modmail_opened",
    "security.incident",
    "manual.test",
)

ALLOWED_OPERATORS = ("eq", "neq", "contains", "gt", "lt", "in")

ALLOWED_ACTIONS = (
    "log_audit",
    "send_channel_message",
    "add_role",
    "remove_role",
    "emit_event",
)

WORKFLOW_TEMPLATES: Dict[str, Dict[str, Any]] = {
    "welcome_audit": {
        "name": "Welcome Join Audit",
        "description": "Log an audit entry whenever a new member joins the server.",
        "trigger_event": "member.join",
        "conditions": [],
        "actions": [{"type": "log_audit", "params": {"message": "Member joined workflow triggered."}}],
        "cooldown_seconds": 2,
    },
    "modmail_staff_alert": {
        "name": "Modmail Staff Alert",
        "description": "Emit a high-priority staff alert event when modmail is opened.",
        "trigger_event": "mod.modmail_opened",
        "conditions": [],
        "actions": [{"type": "emit_event", "params": {"event_type": "workflow.staff_alert"}}],
        "cooldown_seconds": 5,
    },
    "security_incident_log": {
        "name": "Security Incident Escalation",
        "description": "Record an audit trail entry whenever a security incident fires.",
        "trigger_event": "security.incident",
        "conditions": [],
        "actions": [{"type": "log_audit", "params": {"message": "Security incident escalated by workflow."}}],
        "cooldown_seconds": 5,
    },
}


def validate_workflow_spec(
    trigger_event: str,
    conditions: List[Dict[str, Any]],
    actions: List[Dict[str, Any]],
) -> Tuple[bool, str]:
    """Validate workflow trigger, conditions, and actions against strict allowlists."""
    if trigger_event not in ALLOWED_TRIGGERS:
        return False, f"Unsupported trigger '{trigger_event}'. Allowed: {', '.join(ALLOWED_TRIGGERS)}"
    if not isinstance(conditions, list) or len(conditions) > 10:
        return False, "Conditions must be a list of at most 10 items."
    for cond in conditions:
        if not isinstance(cond, dict) or not cond.get("field"):
            return False, "Each condition must be an object with a 'field'."
        op = str(cond.get("op", "eq"))
        if op not in ALLOWED_OPERATORS:
            return False, f"Unsupported condition operator '{op}'."
    if not isinstance(actions, list) or not (1 <= len(actions) <= 5):
        return False, "Actions must be a list of 1 to 5 items."
    for act in actions:
        if not isinstance(act, dict):
            return False, "Each action must be an object."
        act_type = str(act.get("type", ""))
        if act_type not in ALLOWED_ACTIONS:
            return False, f"Unsupported action '{act_type}'. Allowed: {', '.join(ALLOWED_ACTIONS)}"
    return True, "Valid workflow specification."


def evaluate_conditions(conditions: List[Dict[str, Any]], payload: Dict[str, Any]) -> bool:
    """Purely evaluate declarative conditions against an event payload dict."""
    for cond in conditions:
        field_name = str(cond.get("field", ""))
        op = str(cond.get("op", "eq"))
        expected = cond.get("value")
        actual = payload.get(field_name)

        if op == "eq" and str(actual) != str(expected):
            return False
        elif op == "neq" and str(actual) == str(expected):
            return False
        elif op == "contains":
            if expected is None or str(expected).lower() not in str(actual or "").lower():
                return False
        elif op == "gt":
            try:
                if float(actual) <= float(expected):
                    return False
            except (TypeError, ValueError):
                return False
        elif op == "lt":
            try:
                if float(actual) >= float(expected):
                    return False
            except (TypeError, ValueError):
                return False
        elif op == "in":
            allowed = expected if isinstance(expected, list) else [x.strip() for x in str(expected).split(",")]
            if str(actual) not in [str(x) for x in allowed]:
                return False
    return True


class WorkflowEngine:
    """Safe event-driven workflow executor with idempotency, cooldowns, and loop guards."""

    def __init__(self, bot: Any, repo: Any) -> None:
        self.bot = bot
        self.repo = repo
        self._cooldowns: Dict[Tuple[int, int], float] = {}
        self._attached = False

    def attach_to_event_bus(self, event_bus: EventBus) -> None:
        if self._attached:
            return
        event_bus.subscribe("*", self.handle_event)
        self._attached = True

    async def handle_event(self, event: KrovexEvent) -> None:
        """Dispatch matching guild-scoped workflows for an incoming KrovexEvent."""
        if not event.guild_id or not self.repo:
            return
        depth = int((event.payload or {}).get("_workflow_depth", 0))
        if depth >= MAX_RECURSION_DEPTH:
            return
        visited = set((event.payload or {}).get("_workflow_visited", []))

        workflows = await self.repo.list_workflows(
            event.guild_id,
            trigger_event=event.event_type,
            enabled_only=True,
        )
        for wf in workflows:
            await self.run_workflow(
                wf,
                event.payload or {},
                depth=depth,
                dry_run=False,
                idempotency_key=event.idempotency_key or f"{event.correlation_id}:{wf['id']}",
                visited=visited,
            )

    async def run_workflow(
        self,
        workflow: Dict[str, Any],
        payload: Dict[str, Any],
        *,
        depth: int = 0,
        dry_run: bool = False,
        idempotency_key: Optional[str] = None,
        visited: Optional[Set[int]] = None,
    ) -> Dict[str, Any]:
        """Evaluate conditions and execute allowlisted actions for a single workflow."""
        guild_id = int(workflow["guild_id"])
        wf_id = int(workflow["id"])
        seen = set(visited or set())

        if depth >= MAX_RECURSION_DEPTH or wf_id in seen:
            summary = f"Loop/depth guard prevented execution (depth={depth})."
            if not dry_run:
                await self.repo.record_execution(
                    guild_id, wf_id, workflow["trigger_event"], "skipped",
                    idempotency_key=idempotency_key, depth=depth, result_summary=summary,
                )
            return {"status": "skipped", "summary": summary}

        if not dry_run and idempotency_key:
            if await self.repo.has_execution_key(guild_id, wf_id, idempotency_key):
                return {"status": "skipped", "summary": "Duplicate idempotency key."}

        cooldown = int(workflow.get("cooldown_seconds", 0) or 0)
        now = time.monotonic()
        last_run = self._cooldowns.get((guild_id, wf_id), 0.0)
        if not dry_run and cooldown > 0 and (now - last_run) < cooldown:
            summary = f"Cooldown active ({cooldown}s)."
            await self.repo.record_execution(
                guild_id, wf_id, workflow["trigger_event"], "skipped",
                idempotency_key=idempotency_key, depth=depth, result_summary=summary,
            )
            return {"status": "skipped", "summary": summary}

        conditions = workflow.get("conditions") or []
        if not evaluate_conditions(conditions, payload):
            summary = "Conditions did not match."
            if not dry_run:
                await self.repo.record_execution(
                    guild_id, wf_id, workflow["trigger_event"], "skipped",
                    idempotency_key=idempotency_key, depth=depth, result_summary=summary,
                )
            return {"status": "skipped", "summary": summary}

        actions = workflow.get("actions") or []
        if dry_run:
            summary = f"Dry-run matched {len(conditions)} condition(s); would run {len(actions)} action(s)."
            await self.repo.record_execution(
                guild_id, wf_id, workflow["trigger_event"], "dry_run",
                idempotency_key=idempotency_key, depth=depth, result_summary=summary,
            )
            return {"status": "dry_run", "summary": summary, "actions": [a.get("type") for a in actions]}

        self._cooldowns[(guild_id, wf_id)] = now
        seen.add(wf_id)
        executed: List[str] = []
        try:
            for act in actions:
                act_type = str(act.get("type", ""))
                params = act.get("params") or {}
                await self._execute_action(guild_id, act_type, params, payload, depth=depth, visited=seen)
                executed.append(act_type)
            summary = f"Executed actions: {', '.join(executed)}"
            await self.repo.record_execution(
                guild_id, wf_id, workflow["trigger_event"], "success",
                idempotency_key=idempotency_key, depth=depth, result_summary=summary,
            )
            return {"status": "success", "summary": summary}
        except Exception as err:
            summary = f"Execution error: {err}"
            logger.exception("Workflow %s failed in guild %s", wf_id, guild_id)
            await self.repo.record_execution(
                guild_id, wf_id, workflow["trigger_event"], "failed",
                idempotency_key=idempotency_key, depth=depth, result_summary=summary,
            )
            return {"status": "failed", "summary": summary}

    async def _execute_action(
        self,
        guild_id: int,
        action_type: str,
        params: Dict[str, Any],
        payload: Dict[str, Any],
        *,
        depth: int,
        visited: Set[int],
    ) -> None:
        if action_type == "log_audit":
            logger.info("[WorkflowAudit guild=%s] %s", guild_id, params.get("message", "Workflow executed"))
            return

        if action_type == "emit_event":
            bus = getattr(self.bot, "event_bus", None)
            target_event = str(params.get("event_type", "workflow.triggered"))
            if bus is not None:
                await bus.emit(
                    KrovexEvent(
                        event_type=target_event,
                        guild_id=guild_id,
                        payload={
                            **{k: v for k, v in payload.items() if not str(k).startswith("_")},
                            "_workflow_depth": depth + 1,
                            "_workflow_visited": list(visited),
                        },
                    )
                )
            return

        guild = self.bot.get_guild(guild_id) if hasattr(self.bot, "get_guild") else None
        if not guild:
            return

        if action_type == "send_channel_message":
            ch_id = int(params.get("channel_id") or 0)
            channel = guild.get_channel(ch_id) if ch_id else None
            if channel and hasattr(channel, "send"):
                text = str(params.get("message", "Workflow triggered."))[:1800]
                await channel.send(embed=EmbedBuilder.base(title="⚡ Workflow Action", description=text, color=0x8B5CF6))
            return

        if action_type in ("add_role", "remove_role"):
            user_id = int(params.get("user_id") or payload.get("user_id") or 0)
            role_id = int(params.get("role_id") or 0)
            member = guild.get_member(user_id) if user_id else None
            role = guild.get_role(role_id) if role_id else None
            if member and role:
                if action_type == "add_role":
                    await member.add_roles(role, reason="KROVEX Workflow Automation")
                else:
                    await member.remove_roles(role, reason="KROVEX Workflow Automation")
