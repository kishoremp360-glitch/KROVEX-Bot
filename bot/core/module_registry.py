"""Centralized Module Registry and Per-Guild Feature Flag Service for KROVEX."""
from __future__ import annotations

from dataclasses import dataclass, field, replace
import inspect
from typing import Any, Dict, List, Optional, Tuple

from bot.utils.logger import get_logger

logger = get_logger("death_bot.core.module_registry")


@dataclass
class ModuleDefinition:
    name: str
    version: str
    description: str
    dependencies: List[str] = field(default_factory=list)
    required_permissions: List[str] = field(default_factory=list)
    enabled: bool = True
    health_status: str = "healthy"


BUILTIN_MODULES: List[ModuleDefinition] = [
    ModuleDefinition("core", "1.0.0", "EventBus, TaskRegistry, and FeatureFlags"),
    ModuleDefinition("logging", "2.0.0", "77-channel Server Logging & Outbox Engine", dependencies=["core"], required_permissions=["manage_channels", "send_messages", "embed_links"]),
    ModuleDefinition("security", "2.0.0", "Anti-Nuke, Anti-Raid, JoinGate, Threat Intel", dependencies=["core", "logging"], required_permissions=["manage_guild", "ban_members"]),
    ModuleDefinition("moderation", "2.0.0", "Cases, Warnings, Appeals, and Timeouts", dependencies=["core", "logging"], required_permissions=["kick_members", "ban_members", "moderate_members"]),
    ModuleDefinition("music_v2", "2.0.0", "Hybrid Lavalink + YouTube + Spotify Music Engine", dependencies=["core"], required_permissions=["connect", "speak"]),
    ModuleDefinition("soul_ai", "1.5.0", "SOUL Gemini AI Assistant & Tool Registry", dependencies=["core"]),
    ModuleDefinition("leveling", "1.2.0", "XP Progression, Rank Cards, and Milestone Promotions", dependencies=["core"]),
    ModuleDefinition("economy", "1.2.0", "Guild Economy, Shop, and Minigames", dependencies=["core"]),
    ModuleDefinition("tickets", "1.3.0", "Support Tickets, HTML Transcripts, Staff Stats", dependencies=["core", "logging"], required_permissions=["manage_channels"]),
    ModuleDefinition("suggestions", "1.0.0", "Community Suggestions & Voting", dependencies=["core", "logging"]),
    ModuleDefinition("role_setup", "1.0.0", "20-Role Automatic Hierarchy Setup", dependencies=["core"], required_permissions=["manage_roles"]),
    ModuleDefinition("vault", "1.2.0", "Encrypted SQLite Backups & Disaster Recovery", dependencies=["core", "logging"]),
    ModuleDefinition("dashboard", "2.0.0", "Liquid Glass OAuth2 Web Command Center", dependencies=["core", "security", "logging"]),
]


class ModuleRegistry:
    """Tracks built-in KROVEX modules, validates dependencies, and persists state."""

    def __init__(self, core_repo: Optional[Any] = None) -> None:
        self._modules: Dict[str, ModuleDefinition] = {
            m.name: replace(
                m,
                dependencies=list(m.dependencies),
                required_permissions=list(m.required_permissions),
            )
            for m in BUILTIN_MODULES
        }
        self._repo = core_repo

    def register(self, module: ModuleDefinition) -> None:
        self._modules[module.name] = module

    def get(self, name: str) -> Optional[ModuleDefinition]:
        return self._modules.get(name)

    def list_modules(self) -> List[ModuleDefinition]:
        return list(self._modules.values())

    def validate_dependencies(self, name: str) -> Tuple[bool, Optional[str]]:
        mod = self._modules.get(name)
        if not mod:
            return False, f"Unknown module '{name}'."
        for dep in mod.dependencies:
            dep_mod = self._modules.get(dep)
            if not dep_mod:
                return False, f"Missing dependency '{dep}' for '{name}'."
            if not dep_mod.enabled:
                return False, f"Dependency '{dep}' is disabled."
        return True, None

    async def sync_to_db(self) -> None:
        if not self._repo or not callable(getattr(self._repo, "upsert_module", None)):
            return
        for mod in self._modules.values():
            res = self._repo.upsert_module(
                mod.name,
                mod.version,
                mod.description,
                mod.dependencies,
                mod.required_permissions,
                mod.enabled,
                mod.health_status,
            )
            if inspect.isawaitable(res):
                await res

    async def set_enabled(self, name: str, enabled: bool) -> Tuple[bool, str]:
        mod = self._modules.get(name)
        if not mod:
            return False, f"Unknown module '{name}'."
        if enabled:
            ok, err = self.validate_dependencies(name)
            if not ok:
                return False, err or "Dependency check failed."
        mod.enabled = enabled
        if self._repo and callable(getattr(self._repo, "set_module_enabled", None)):
            res = self._repo.set_module_enabled(name, enabled)
            if inspect.isawaitable(res):
                await res
        return True, f"Module '{name}' {'enabled' if enabled else 'disabled'}."


class FeatureFlagService:
    """Per-guild feature flags backed by CorePlatformRepository with safe defaults."""

    def __init__(self, core_repo: Optional[Any] = None) -> None:
        self._repo = core_repo
        self._memory_flags: Dict[Tuple[int, str], bool] = {}

    async def is_enabled(self, guild_id: int, flag_name: str, default: bool = False) -> bool:
        if self._repo and callable(getattr(self._repo, "get_feature_flag", None)):
            res = self._repo.get_feature_flag(guild_id, flag_name, default=default)
            if inspect.isawaitable(res):
                res = await res
            return bool(res)
        return self._memory_flags.get((guild_id, flag_name), default)

    async def set_flag(self, guild_id: int, flag_name: str, enabled: bool) -> None:
        self._memory_flags[(guild_id, flag_name)] = bool(enabled)
        if self._repo and callable(getattr(self._repo, "set_feature_flag", None)):
            res = self._repo.set_feature_flag(guild_id, flag_name, bool(enabled))
            if inspect.isawaitable(res):
                await res
