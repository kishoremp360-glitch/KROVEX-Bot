# KROVEX Implementation Roadmap — After Phase 0

**Planning baseline:** 2026-12-18, branch `fix/automod-functional-engine`, commit `627e557522ae668d80378c98a5d22578e3b9e509`.  
**Current phase:** Phase 0 audit only. This document proposes order; it does not authorize implementation, Discord sync, deployment, or production changes.

## Gate 0 — Review this audit

- Review the five Phase 0 deliverables.
- Confirm intended command-cog allowlist and current branch context.
- Confirm test application/guild ownership and separate credentials out of band before any live validation.
- Do not treat historical QA reports as evidence for this commit.

## Phase 1 — Close configuration and command-sync safety gaps

**Why first:** Current startup sync defaults to enabled and reaches global `tree.sync()`. Configuration loads the shared `.env` and has no test-mode isolation contract.

Acceptance:
- Startup synchronization is opt-in and cannot call global sync.
- A sync operation requires an explicitly configured development guild; the target is checked against the approved test configuration.
- Owner manual sync obeys the same safety guard.
- Test mode requires test-only credentials and absolute database, backup, and log paths.
- Shared production `.env`, secrets, storage, and credentials are not fallback inputs.
- Tests cover missing values, path overlap/normalization, disabled sync, explicit guild-only sync, and production/test separation.

## Phase 2 — Restore and prove intended command registration

**Why next:** The current loader admits only AutoMod and Social cogs; current registration tests fail.

Acceptance:
- A reviewed extension registry lists each cog, enablement state, and reason for exclusion.
- Required cogs load in an offline temporary-database test.
- Extension load errors are observable and fail readiness when a required cog is missing.
- Slash root/group/subcommand limits and prefix alias collisions are verified from the actual runtime registry.
- All current command-registration regression tests pass without Discord login or sync.

## Phase 3 — Establish the unique functional command registry

Create one authoritative registry with stable action IDs, category, interfaces, description, permission requirements, dependencies, persistence, implementation status, and test evidence.

Rules:
- Slash/prefix variants and aliases map to one action ID.
- Group containers and UI labels are not counted as actions.
- “Registered” and “implemented” are separate statuses.
- Dashboard buttons and other interactions are inventoried as interactions, not inflated into command actions unless they represent distinct user operations.
- Per-category counts remain unknown until deduplication and implementation tracing are complete.

## Phase 4 — Repair database and lifecycle foundations

- Make custom database paths select isolated backup locations.
- Add path-overlap tests and backup integrity/recovery tests.
- Make migrations report real failures, with duplicate-column handling narrowly scoped.
- Audit shared SQLite connection, transaction, async task, and shutdown behavior.
- Review/remove legacy MongoDB artifacts only after verifying all import and compatibility references.

## Phases 5–12 — Implement in dependency order

Once gates 1–4 pass, audit each domain before changing it:

1. Server setup, configuration, onboarding, welcome, and roles.
2. Moderation and AutoMod.
3. Security and Anti-Nuke.
4. Logging and audit.
5. Tickets and support.
6. Community, economy, leveling, events, and rewards.
7. Music, voice, games, and entertainment.
8. SOUL AI, utilities, owner controls, automation, Vault, and dashboard integration.

For each domain, use small batches and require command execution tests, authorization/failure tests, repository persistence tests where applicable, restart recovery tests, and an updated inventory. Preserve working services and avoid duplicate business logic.

## Final validation gate

- Run the focused suite after every batch and the complete suite at integration milestones.
- Report skips, warnings, failures, and process-exit issues.
- Keep mocked integration evidence distinct from live Discord evidence.
- Live validation requires owner-provisioned isolated application/guild configuration and explicit authorization.
- Production deployment, global sync, production data changes, and production service restarts remain prohibited absent separate explicit approval.

## Current next action

Human review of the audit and approval of the safety/registration remediation sequence. No implementation has started in this Phase 0 deliverable.
