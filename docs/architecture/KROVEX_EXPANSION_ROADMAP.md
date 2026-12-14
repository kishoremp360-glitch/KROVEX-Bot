# KROVEX — All-in-One Expansion Roadmap

**Feature Branch:** `feature/krovex-all-in-one-expansion`  
**Design Tokens:** Purple `#8B5CF6` • Cyan `#22D3EE` • Success `#22C55E` • Warning `#F59E0B` • Error `#EF4444`  
**Constraint:** Preserve all existing cogs, Music V2, SOUL session isolation, Vault encryption, and SQLite WAL data. Do not deploy to Render without explicit approval.

---

## Phase 0 — Repository Audit *(Complete)*
- Deliverable: `docs/architecture/KROVEX_CURRENT_STATE_AUDIT.md` and `docs/architecture/KROVEX_EXPANSION_ROADMAP.md`.

## Phase 1 — Core Foundation
- **Event Bus (`bot/core/event_bus.py`):** Typed payloads, correlation IDs, UTC timestamps, isolated listener error handling, bounded execution, bridged to `krovex_audit_event`.
- **Module Registry & Feature Flags (`bot/core/module_registry.py`):** Declarative module metadata (name, version, dependencies, permissions, enabled state, health) backed by `module_registry`, `module_settings`, and `feature_flags` tables in `sqlite_manager.py`.
- **Task Lifecycle Registry (`bot/core/task_registry.py`):** Track background loops (`LoggingService`, `VaultCog`, `DMQueueService`, etc.) to prevent duplicate workers and ensure clean shutdown.

## Phase 2 — Server Intelligence & Setup (`/setup`, `/autosetup`, `/server`)
- **Setup & Autosetup Consolidation:** Preserve `/setup` (`auto`, `server`, `roles`, `logging`, `welcome`, `goodbye`, `reactionroles`, `rollback`) and `,autosetup`, and ensure `/setup` + `autosetup` tie directly into Server Blueprints, Permission Audits, and Health Checks.
- **Server Intelligence (`bot/cogs/admin/server_intel.py` & `bot/services/server_intelligence.py`):**
  - Reuse `guild_structure_snapshots`, `capture_guild_structure_snapshot()`, and `diff_guild_structure()`.
  - Implement `/server overview|blueprint|audit|permissions|health|settings` with preview + explicit confirmation for destructive actions.

## Phase 3 — Advanced Moderation Platform
- Extend `ModerationRepository` & `moderation_logs` with `moderation_cases` metadata (`evidence_urls`, `mod_notes`, `expires_at`, `status`), `modmail_threads`, and staff workload/response-time metrics (`/modcase`, `/modmail`, `/appeal`, `/modstats`).
- Reuse existing `Moderation` and `SecurityService` execution paths — never bypass permission checks.

## Phase 4 — Workflow & Automation Engine
- **Engine (`bot/services/workflow_engine.py`):** Trigger → Condition → Action → Execution Record with per-guild isolation, idempotency keys, max recursion depth, loop prevention, and no arbitrary code execution.
- Tables: `workflow_definitions`, `workflow_executions`.
- Commands: `/workflow create|edit|view|list|enable|disable|test|history|templates|delete`.

## Phase 5 — SOUL AI Evolution
- Preserve `SoulService`, `GeminiProvider`, `SessionManager`, and `ToolRegistry`.
- Add per-server `soul_knowledge_entries` (FAQ/rules retrieval), per-guild personas, AI Help Desk ticket summarization, AI moderation advisory (read-only recommendations, never auto-punish), and per-guild/user usage quotas.
- Commands: `/soul configure|persona|knowledge|helpdesk|usage|tools|diagnostics`.

## Phase 6 — Community & Leveling Platform
- Extend `LevelingCog`, `EconomyCog`, `SocialCog`, and `Suggestions` with customizable profiles, daily/weekly missions (`community_missions`, `community_mission_claims`), achievement badges, and community events/polls.

## Phase 7 — Developer Platform
- Safe built-in module/plugin registry (allowlist-only, zero dynamic untrusted code execution), API status diagnostics, and developer docs (`/dev modules|module-info|module-health|integrations|api-status`, `/owner module ...`).

## Phase 8 — Gaming & Entertainment
- Extend `minigames`, `fun/ratings`, and `social/interactions` with trivia/quiz tournaments and anime watchlist/recommendations while keeping Music V2 untouched.

## Phase 9 — Owner Command Center Expansion
- Extend `bot/dashboard/server.py` (Liquid Glass Panel UI) with tabs/APIs for Overview, Modules, Automation Workflows, SOUL Diagnostics, Moderation Cases, and Vault/Database Health — all protected by OAuth2, CSRF, owner/guild authorization, and audit logging.

## Phase 10 — Final Hardening & PR Review
- Run `python -m compileall bot`, focused suites, and `python -m pytest -q`.
- Review complete diff, open PR from `feature/krovex-all-in-one-expansion`, and stop for explicit user approval before any merge or Render deploy.
