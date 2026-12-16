from __future__ import annotations

import ast
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


SKIP_DIRS = {"__pycache__", ".git", ".venv", "venv", "node_modules", ".next", "dist", "build"}


class RepoIntelligenceScanner:
    """Read-only static AST + runtime scanner for KROVEX command discovery & recommendations."""

    def __init__(self, repo_root: str | Path | None = None) -> None:
        self.repo_root = Path(repo_root) if repo_root else Path(__file__).resolve().parents[2]
        self._previous_scan: dict[str, Any] | None = None
        self._decisions: dict[str, str] = {}

    def set_decision(self, cmd_name: str, decision: str) -> None:
        if decision in ("approved", "rejected", "saved"):
            self._decisions[cmd_name] = decision

    def scan(self, bot: Any = None) -> dict[str, Any]:
        cogs_dir = self.repo_root / "bot" / "cogs"
        discovered: list[dict[str, Any]] = []
        files_scanned = 0

        if cogs_dir.exists():
            for root, dirs, files in os.walk(cogs_dir):
                dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
                for fname in files:
                    if not fname.endswith(".py"):
                        continue
                    fpath = Path(root) / fname
                    files_scanned += 1
                    discovered.extend(self._scan_file(fpath))

        loaded_cogs = sorted(list(getattr(bot, "cogs", {}).keys())) if bot else []
        registered_names = {c.name for c in getattr(bot, "commands", [])} if bot else set()

        name_counts: dict[str, int] = {}
        missing_desc: list[str] = []
        prefix_count = 0
        slash_count = 0
        hybrid_count = 0
        group_count = 0

        for item in discovered:
            n = item["name"]
            name_counts[n] = name_counts.get(n, 0) + 1
            if not item["description"]:
                missing_desc.append(n)
            kind = item["kind"]
            if kind == "hybrid":
                hybrid_count += 1
            elif kind == "slash":
                slash_count += 1
            elif kind == "group":
                group_count += 1
            else:
                prefix_count += 1
            item["registered"] = n in registered_names

        duplicates = [n for n, cnt in name_counts.items() if cnt > 1]
        unregistered = [item["name"] for item in discovered if bot and not item["registered"]]

        recommendations = self._generate_recommendations(discovered, loaded_cogs)
        for rec in recommendations:
            rec["decision"] = self._decisions.get(rec["name"], "pending")

        cur_names = {d["name"] for d in discovered}
        prev_names = set(self._previous_scan.get("command_names", [])) if self._previous_scan else cur_names
        diff = {
            "added": sorted(list(cur_names - prev_names)),
            "removed": sorted(list(prev_names - cur_names)),
        }

        result = {
            "scanned_at": datetime.now(timezone.utc).isoformat(),
            "files_scanned": files_scanned,
            "inventory": {
                "total_discovered": len(discovered),
                "prefix": prefix_count,
                "slash": slash_count,
                "hybrid": hybrid_count,
                "groups": group_count,
                "loaded_cogs": len(loaded_cogs),
                "registered_commands": len(registered_names),
            },
            "health": {
                "duplicates": duplicates[:20],
                "missing_descriptions": missing_desc[:20],
                "unregistered_in_runtime": unregistered[:20],
            },
            "commands": discovered[:150],
            "recommendations": recommendations,
            "diff": diff,
        }
        self._previous_scan = {"command_names": list(cur_names)}
        return result

    def _scan_file(self, fpath: Path) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        try:
            source = fpath.read_text(encoding="utf-8", errors="ignore")
            tree = ast.parse(source, filename=str(fpath))
        except Exception:
            return results

        rel_path = str(fpath.relative_to(self.repo_root)).replace("\\", "/")
        for node in ast.walk(tree):
            if not isinstance(node, (ast.AsyncFunctionDef, ast.FunctionDef)):
                continue
            for dec in node.decorator_list:
                dec_name = self._decorator_name(dec)
                if dec_name in ("command", "hybrid_command", "hybrid_group", "group"):
                    kind = "hybrid" if "hybrid" in dec_name else ("group" if "group" in dec_name else "prefix")
                    if self._is_app_command(dec):
                        kind = "slash"
                    cmd_name = self._kwarg_str(dec, "name") or node.name
                    desc = self._kwarg_str(dec, "description") or (ast.get_docstring(node) or "").strip().splitlines()[0] if ast.get_docstring(node) else ""
                    results.append({
                        "name": cmd_name,
                        "kind": kind,
                        "description": desc[:140] if desc else "",
                        "file": rel_path,
                        "line": node.lineno,
                    })
                    break
        return results

    @staticmethod
    def _decorator_name(dec: ast.expr) -> str:
        target = dec.func if isinstance(dec, ast.Call) else dec
        if isinstance(target, ast.Attribute):
            return target.attr
        if isinstance(target, ast.Name):
            return target.id
        return ""

    @staticmethod
    def _is_app_command(dec: ast.expr) -> bool:
        target = dec.func if isinstance(dec, ast.Call) else dec
        return isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name) and target.value.id == "app_commands"

    @staticmethod
    def _kwarg_str(dec: ast.expr, key: str) -> str:
        if not isinstance(dec, ast.Call):
            return ""
        for kw in dec.keywords:
            if kw.arg == key and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                return kw.value.value
        return ""

    @staticmethod
    def _generate_recommendations(discovered: list[dict[str, Any]], loaded_cogs: list[str]) -> list[dict[str, Any]]:
        existing = {d["name"].lower() for d in discovered}
        candidates = [
            {
                "name": "lockdownstatus",
                "priority": "P0",
                "category": "Security",
                "prefix_syntax": "!lockdownstatus",
                "slash_syntax": "/lockdownstatus",
                "purpose": "Inspect active server lockdown, anti-raid, and quarantine state in one embed.",
                "permissions": "Administrator",
                "complexity": "Low",
                "reason": "Complements existing security/anti-nuke cogs with a single read-only status check.",
                "prompt": "Add hybrid command /lockdownstatus in bot/cogs/security/cog.py showing active lockdown, anti-raid, and quarantine counts.",
            },
            {
                "name": "vaultstatus",
                "priority": "P0",
                "category": "Backup & Recovery",
                "prefix_syntax": "!vaultstatus",
                "slash_syntax": "/vaultstatus",
                "purpose": "Check latest encrypted Vault backup timestamp and integrity status.",
                "permissions": "Bot Owner",
                "complexity": "Low",
                "reason": "Provides instant Discord-side verification of Vault backup health.",
                "prompt": "Add owner-only hybrid command /vaultstatus in bot/cogs/vault/cog.py reporting latest backup age and integrity.",
            },
            {
                "name": "auditexport",
                "priority": "P1",
                "category": "Logging",
                "prefix_syntax": "!auditexport [limit]",
                "slash_syntax": "/auditexport limit:<1-100>",
                "purpose": "Export recent server moderation/security audit events as a JSON/CSV attachment.",
                "permissions": "Manage Guild",
                "complexity": "Medium",
                "reason": "Helps server owners archive incident evidence directly from Discord.",
                "prompt": "Add hybrid command /auditexport in bot/cogs/logging/cog.py exporting recent guild audit events as JSON.",
            },
            {
                "name": "soulmodel",
                "priority": "P2",
                "category": "SOUL AI",
                "prefix_syntax": "!soulmodel",
                "slash_syntax": "/soulmodel",
                "purpose": "Display the active SOUL AI model and provider health for the server.",
                "permissions": "Manage Guild",
                "complexity": "Low",
                "reason": "Surfaces SOUL AI configuration and availability without exposing API keys.",
                "prompt": "Add hybrid command /soulmodel in bot/cogs/soul/cog.py showing active model name and provider readiness.",
            },
        ]
        return [c for c in candidates if c["name"] not in existing]
