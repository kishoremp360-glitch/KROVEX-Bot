"""Workflow & Automation Engine Cog (/workflow) for KROVEX Phase 4."""
from __future__ import annotations

import json
from typing import TYPE_CHECKING, Optional

import discord
from discord import app_commands
from discord.ext import commands

from bot.core.context import UnifiedContext
from bot.services.workflow_engine import (
    ALLOWED_ACTIONS,
    ALLOWED_TRIGGERS,
    WORKFLOW_TEMPLATES,
    WorkflowEngine,
    validate_workflow_spec,
)
from bot.utils.embeds import EmbedBuilder

if TYPE_CHECKING:
    from bot.core.bot import DeathBot

BRAND_PURPLE = 0x8B5CF6
SUCCESS_COLOR = 0x22C55E


def _can_manage_workflows(member: discord.abc.User) -> bool:
    if not isinstance(member, discord.Member):
        return False
    return bool(member.guild_permissions.administrator or member.guild_permissions.manage_guild)


class WorkflowCog(commands.GroupCog, group_name="workflow", group_description="Safe event-driven server automation workflows"):
    """Manage declarative Trigger -> Condition -> Action workflows."""

    def __init__(self, bot: "DeathBot") -> None:
        super().__init__()
        self.bot = bot

    @app_commands.command(name="create", description="Create a new server automation workflow.")
    @app_commands.describe(
        name="Unique workflow name",
        trigger="Trigger event name",
        action_type="Allowlisted action type",
        action_param="Optional message, channel_id, role_id, or event_type",
        condition_field="Optional payload field to check",
        condition_value="Optional expected value (eq)",
    )
    @app_commands.choices(trigger=[app_commands.Choice(name=t, value=t) for t in ALLOWED_TRIGGERS])
    @app_commands.choices(action_type=[app_commands.Choice(name=a, value=a) for a in ALLOWED_ACTIONS])
    @app_commands.default_permissions(manage_guild=True)
    async def workflow_create(
        self,
        interaction: discord.Interaction,
        name: str,
        trigger: str,
        action_type: str,
        action_param: Optional[str] = None,
        condition_field: Optional[str] = None,
        condition_value: Optional[str] = None,
    ) -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        await ctx.defer(ephemeral=True)
        if not ctx.guild or not _can_manage_workflows(ctx.author):
            await ctx.send_error("Permission Denied", "Manage Server permission is required.")
            return
        repo = getattr(self.bot, "workflow_repo", None)
        if not repo:
            await ctx.send_error("Unavailable", "Workflow repository is unavailable.")
            return

        conditions = []
        if condition_field and condition_value is not None:
            conditions.append({"field": condition_field.strip(), "op": "eq", "value": condition_value})

        params = {}
        if action_param:
            if action_type == "send_channel_message":
                if action_param.isdigit():
                    params["channel_id"] = int(action_param)
                else:
                    params["message"] = action_param
            elif action_type in ("add_role", "remove_role") and action_param.isdigit():
                params["role_id"] = int(action_param)
            elif action_type == "emit_event":
                params["event_type"] = action_param
            else:
                params["message"] = action_param
        actions = [{"type": action_type, "params": params}]

        ok, msg = validate_workflow_spec(trigger, conditions, actions)
        if not ok:
            await ctx.send_error("Invalid Workflow", msg)
            return

        try:
            wf_id = await repo.create_workflow(
                ctx.guild.id,
                name=name,
                trigger_event=trigger,
                conditions=conditions,
                actions=actions,
                created_by=ctx.author.id,
            )
        except Exception as err:
            await ctx.send_error("Create Failed", f"Could not create workflow: `{err}`")
            return
        await ctx.send_success("Workflow Created", f"Created workflow `#{wf_id}` (**{name}**) on `{trigger}` → `{action_type}`.")

    @app_commands.command(name="edit", description="Edit an existing workflow's trigger, description, or cooldown.")
    @app_commands.describe(
        workflow_id="Workflow ID",
        trigger="New trigger event (optional)",
        description="New description (optional)",
        cooldown_seconds="Cooldown in seconds (optional)",
    )
    @app_commands.choices(trigger=[app_commands.Choice(name=t, value=t) for t in ALLOWED_TRIGGERS])
    @app_commands.default_permissions(manage_guild=True)
    async def workflow_edit(
        self,
        interaction: discord.Interaction,
        workflow_id: int,
        trigger: Optional[str] = None,
        description: Optional[str] = None,
        cooldown_seconds: Optional[int] = None,
    ) -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        await ctx.defer(ephemeral=True)
        if not ctx.guild or not _can_manage_workflows(ctx.author):
            await ctx.send_error("Permission Denied", "Manage Server permission is required.")
            return
        repo = getattr(self.bot, "workflow_repo", None)
        if not repo:
            await ctx.send_error("Unavailable", "Workflow repository is unavailable.")
            return
        updated = await repo.update_workflow(
            ctx.guild.id,
            workflow_id,
            trigger_event=trigger,
            description=description,
            cooldown_seconds=cooldown_seconds,
        )
        if not updated:
            await ctx.send_error("Not Found", f"Workflow `#{workflow_id}` was not found or no changes were provided.")
            return
        await ctx.send_success("Workflow Updated", f"Updated workflow `#{workflow_id}`.")

    @app_commands.command(name="view", description="Inspect a workflow definition.")
    @app_commands.describe(workflow_id="Workflow ID")
    @app_commands.default_permissions(manage_guild=True)
    async def workflow_view(self, interaction: discord.Interaction, workflow_id: int) -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        await ctx.defer(ephemeral=True)
        if not ctx.guild or not _can_manage_workflows(ctx.author):
            await ctx.send_error("Permission Denied", "Manage Server permission is required.")
            return
        repo = getattr(self.bot, "workflow_repo", None)
        if not repo:
            await ctx.send_error("Unavailable", "Workflow repository is unavailable.")
            return
        wf = await repo.get_workflow(ctx.guild.id, workflow_id)
        if not wf:
            await ctx.send_error("Not Found", f"Workflow `#{workflow_id}` was not found.")
            return
        await ctx.reply(
            embed=EmbedBuilder.base(
                title=f"⚙️ Workflow #{wf['id']} • {wf['name']}",
                description=(
                    f"**Trigger:** `{wf['trigger_event']}`\n"
                    f"**Enabled:** `{wf['enabled']}` | **Cooldown:** `{wf['cooldown_seconds']}s`\n"
                    f"**Description:** {wf.get('description') or 'None'}\n"
                    f"**Conditions:** ```json\n{json.dumps(wf['conditions'], indent=2)[:800]}\n```\n"
                    f"**Actions:** ```json\n{json.dumps(wf['actions'], indent=2)[:800]}\n```"
                ),
                color=BRAND_PURPLE,
            )
        )

    @app_commands.command(name="list", description="List all workflows configured in this server.")
    @app_commands.default_permissions(manage_guild=True)
    async def workflow_list(self, interaction: discord.Interaction) -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        await ctx.defer(ephemeral=True)
        if not ctx.guild or not _can_manage_workflows(ctx.author):
            await ctx.send_error("Permission Denied", "Manage Server permission is required.")
            return
        repo = getattr(self.bot, "workflow_repo", None)
        if not repo:
            await ctx.send_error("Unavailable", "Workflow repository is unavailable.")
            return
        rows = await repo.list_workflows(ctx.guild.id)
        if not rows:
            await ctx.send_info("No Workflows", "No workflows configured yet. Use `/workflow create` or `/workflow templates`.")
            return
        lines = [
            f"`#{w['id']}` {'🟢' if w['enabled'] else '🔴'} **{w['name']}** — `{w['trigger_event']}` ({len(w['actions'])} action(s))"
            for w in rows[:25]
        ]
        await ctx.reply(
            embed=EmbedBuilder.base(
                title=f"⚡ Server Workflows • {ctx.guild.name}",
                description="\n".join(lines),
                color=BRAND_PURPLE,
            )
        )

    @app_commands.command(name="enable", description="Enable a workflow.")
    @app_commands.describe(workflow_id="Workflow ID")
    @app_commands.default_permissions(manage_guild=True)
    async def workflow_enable(self, interaction: discord.Interaction, workflow_id: int) -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        await ctx.defer(ephemeral=True)
        if not ctx.guild or not _can_manage_workflows(ctx.author):
            await ctx.send_error("Permission Denied", "Manage Server permission is required.")
            return
        repo = getattr(self.bot, "workflow_repo", None)
        if not repo or not await repo.set_workflow_enabled(ctx.guild.id, workflow_id, True):
            await ctx.send_error("Not Found", f"Workflow `#{workflow_id}` was not found.")
            return
        await ctx.send_success("Workflow Enabled", f"Workflow `#{workflow_id}` is now **enabled**.")

    @app_commands.command(name="disable", description="Disable a workflow.")
    @app_commands.describe(workflow_id="Workflow ID")
    @app_commands.default_permissions(manage_guild=True)
    async def workflow_disable(self, interaction: discord.Interaction, workflow_id: int) -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        await ctx.defer(ephemeral=True)
        if not ctx.guild or not _can_manage_workflows(ctx.author):
            await ctx.send_error("Permission Denied", "Manage Server permission is required.")
            return
        repo = getattr(self.bot, "workflow_repo", None)
        if not repo or not await repo.set_workflow_enabled(ctx.guild.id, workflow_id, False):
            await ctx.send_error("Not Found", f"Workflow `#{workflow_id}` was not found.")
            return
        await ctx.send_success("Workflow Disabled", f"Workflow `#{workflow_id}` is now **disabled**.")

    @app_commands.command(name="test", description="Dry-run test a workflow with an optional JSON payload.")
    @app_commands.describe(workflow_id="Workflow ID", payload_json="Optional JSON payload for condition evaluation")
    @app_commands.default_permissions(manage_guild=True)
    async def workflow_test(
        self,
        interaction: discord.Interaction,
        workflow_id: int,
        payload_json: str = "{}",
    ) -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        await ctx.defer(ephemeral=True)
        if not ctx.guild or not _can_manage_workflows(ctx.author):
            await ctx.send_error("Permission Denied", "Manage Server permission is required.")
            return
        repo = getattr(self.bot, "workflow_repo", None)
        if not repo:
            await ctx.send_error("Unavailable", "Workflow repository is unavailable.")
            return
        wf = await repo.get_workflow(ctx.guild.id, workflow_id)
        if not wf:
            await ctx.send_error("Not Found", f"Workflow `#{workflow_id}` was not found.")
            return
        try:
            payload = json.loads(payload_json or "{}")
            if not isinstance(payload, dict):
                raise ValueError("Payload must be a JSON object.")
        except Exception as err:
            await ctx.send_error("Invalid JSON", f"Invalid payload JSON: `{err}`")
            return

        engine = getattr(self.bot, "workflow_engine", None) or WorkflowEngine(self.bot, repo)
        res = await engine.run_workflow(wf, payload, dry_run=True)
        await ctx.reply(
            embed=EmbedBuilder.base(
                title=f"🧪 Workflow Dry-Run #{workflow_id}",
                description=f"**Status:** `{res['status'].upper()}`\n**Result:** {res['summary']}",
                color=SUCCESS_COLOR if res["status"] == "dry_run" else BRAND_PURPLE,
            )
        )

    @app_commands.command(name="history", description="View recent workflow execution history.")
    @app_commands.describe(workflow_id="Optional workflow ID filter")
    @app_commands.default_permissions(manage_guild=True)
    async def workflow_history(self, interaction: discord.Interaction, workflow_id: Optional[int] = None) -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        await ctx.defer(ephemeral=True)
        if not ctx.guild or not _can_manage_workflows(ctx.author):
            await ctx.send_error("Permission Denied", "Manage Server permission is required.")
            return
        repo = getattr(self.bot, "workflow_repo", None)
        if not repo:
            await ctx.send_error("Unavailable", "Workflow repository is unavailable.")
            return
        rows = await repo.list_executions(ctx.guild.id, workflow_id=workflow_id, limit=15)
        if not rows:
            await ctx.send_info("No History", "No workflow executions recorded yet.")
            return
        lines = [
            f"`#{r['id']}` WF `#{r['workflow_id']}` **[{r['status'].upper()}]** `{r['trigger_event']}` — {r['result_summary'][:80]}"
            for r in rows
        ]
        await ctx.reply(
            embed=EmbedBuilder.base(
                title=f"📜 Workflow Execution History • {ctx.guild.name}",
                description="\n".join(lines),
                color=BRAND_PURPLE,
            )
        )

    @app_commands.command(name="templates", description="Browse or install built-in safe workflow templates.")
    @app_commands.describe(install_key="Optional template key to install into this server")
    @app_commands.choices(install_key=[app_commands.Choice(name=k, value=k) for k in WORKFLOW_TEMPLATES])
    @app_commands.default_permissions(manage_guild=True)
    async def workflow_templates(
        self,
        interaction: discord.Interaction,
        install_key: Optional[str] = None,
    ) -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        await ctx.defer(ephemeral=True)
        if not ctx.guild or not _can_manage_workflows(ctx.author):
            await ctx.send_error("Permission Denied", "Manage Server permission is required.")
            return
        if not install_key:
            lines = [
                f"• `{k}` — **{v['name']}** (`{v['trigger_event']}`): {v['description']}"
                for k, v in WORKFLOW_TEMPLATES.items()
            ]
            await ctx.reply(
                embed=EmbedBuilder.base(
                    title="📦 Built-in Workflow Templates",
                    description="\n".join(lines),
                    color=BRAND_PURPLE,
                )
            )
            return

        tpl = WORKFLOW_TEMPLATES.get(install_key)
        if not tpl:
            await ctx.send_error("Not Found", f"Template `{install_key}` was not found.")
            return
        repo = getattr(self.bot, "workflow_repo", None)
        if not repo:
            await ctx.send_error("Unavailable", "Workflow repository is unavailable.")
            return
        try:
            wf_id = await repo.create_workflow(
                ctx.guild.id,
                name=tpl["name"],
                description=tpl["description"],
                trigger_event=tpl["trigger_event"],
                conditions=tpl["conditions"],
                actions=tpl["actions"],
                cooldown_seconds=tpl["cooldown_seconds"],
                created_by=ctx.author.id,
            )
        except Exception as err:
            await ctx.send_error("Install Failed", f"Could not install template: `{err}`")
            return
        await ctx.send_success("Template Installed", f"Installed **{tpl['name']}** as workflow `#{wf_id}`.")

    @app_commands.command(name="delete", description="Delete a workflow from this server.")
    @app_commands.describe(workflow_id="Workflow ID")
    @app_commands.default_permissions(manage_guild=True)
    async def workflow_delete(self, interaction: discord.Interaction, workflow_id: int) -> None:
        ctx = UnifiedContext.from_interaction(interaction)
        await ctx.defer(ephemeral=True)
        if not ctx.guild or not _can_manage_workflows(ctx.author):
            await ctx.send_error("Permission Denied", "Manage Server permission is required.")
            return
        repo = getattr(self.bot, "workflow_repo", None)
        if not repo or not await repo.delete_workflow(ctx.guild.id, workflow_id):
            await ctx.send_error("Not Found", f"Workflow `#{workflow_id}` was not found.")
            return
        await ctx.send_success("Workflow Deleted", f"Deleted workflow `#{workflow_id}`.")


async def setup(bot: "DeathBot") -> None:
    await bot.add_cog(WorkflowCog(bot))
