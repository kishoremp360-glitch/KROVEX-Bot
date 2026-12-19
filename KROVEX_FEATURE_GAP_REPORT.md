# KROVEX Feature Gap Report — Phase 0

**Date:** 2026-12-18  
**Branch/commit:** `fix/automod-functional-engine` / `627e557522ae668d80378c98a5d22578e3b9e509`  
**Status:** Audit findings only; no application implementation performed.

## Confirmed gaps and defects

| ID | Priority | Finding | Evidence | Impact |
|---|---|---|---|---|
| GAP-001 | P0 safety | Global application-command sync is enabled by default and is reachable from startup and the `syncslash` prefix command. | `bot/config.py`; `bot/core/bot.py`; `bot/cogs/admin/owner_panel.py` | Starting the bot can update global Discord commands. This conflicts with the required no-global-sync rule. |
| GAP-002 | P1 | The cog loader only admits `bot.cogs.social.*` and `bot.cogs.automod.*`. | `bot/core/bot.py`; offline loader measurement | Moderation, music, admin, security, tickets, and other feature cogs do not register through the current loader. |
| GAP-003 | P1 isolation | Custom SQLite database paths still use the fixed repository-level backup directory. | `bot/database/sqlite_manager.py`; `tests/test_sqlite_architecture.py` | Test backup jobs may share or modify production backup storage. |
| GAP-004 | P1 isolation | The configuration module automatically loads root `.env`; test-only token/config separation is absent from the searched implementation. | `bot/config.py`; search for test-mode variables | Test startup can inherit shared credentials/configuration. Separate application identity is not proven. |
| GAP-005 | P1 verification | Current command restructuring tests do not agree with the command tree produced by the current loader: all six tests failed. | `tests/test_command_restructuring.py` run on this checkout | Command registration baseline is red and no broad command completeness claim is supportable. |
| GAP-006 | P2 maintainability | Older audit reports give incompatible command totals and cite other branches. | `reports/command_inventory.md`, `reports/command_registration_audit.md`, `docs/architecture/KROVEX_CURRENT_STATE_AUDIT.md`, `reports/phase_10_regression.md` | Historical claims can be mistaken for current evidence. |
| GAP-007 | P2 migration reliability | Schema `ALTER TABLE` migration code catches every exception as though the column already exists. | `bot/database/sqlite_manager.py` | Genuine migration errors may be hidden; add tests distinguishing duplicate-column from other failures. |
| GAP-008 | P2 architecture | Legacy MongoDB manager/config/model artifacts remain beside the active SQLite implementation. | `bot/database/connection.py`, `bot/database/repositories/base.py`, `bot/config.py`, `bot/database/models.py` | Conflicts with the declared SQLite-only architecture and risks future parallel implementations. |
| GAP-009 | P1 release evidence | No verified unique action count, per-command functional status, full current test-suite result, or live test-guild evidence exists in this audit. | Inventory search; current command test and SQLite test results | The 800 unique functional action target and release readiness are unverified. |

## Audit status by domain

Status meanings here are conservative: **Observed** means source exists, not that it is currently loaded or fully functional. **Unverified** means this audit did not establish the behavior.

| Domain | Source observed | Current registration evidence | Functional status |
|---|---|---|---|
| AutoMod | Yes | `/automod` group among current roots | Partially audited; not certified |
| Social / interactions | Yes | `/social`, `/interact`, `/react`, `/mentions` among current roots | Partially audited; not certified |
| Administration/setup | Yes | Excluded by current loader | Unverified at runtime |
| Moderation/appeals | Yes | Excluded by current loader | Unverified at runtime |
| Security/join gate | Yes | Excluded by current loader | Unverified at runtime |
| Logging | Yes | Service is loaded in setup; logging cog excluded by current loader | Unverified at runtime |
| Welcome/onboarding | Yes | Excluded by current loader | Unverified at runtime |
| Tickets | Yes | Excluded by current loader | Unverified at runtime |
| Music/voice/OwnerVC | Yes | Excluded by current loader | Unverified at runtime |
| Economy/shop/leveling | Yes | Excluded by current loader | Unverified at runtime |
| Games/fun/giveaways | Yes | Excluded by current loader | Unverified at runtime |
| SOUL AI | Yes | Excluded by current loader | Unverified at runtime |
| Vault/backup | Yes | Excluded by current loader | Isolation concern confirmed |
| Dashboard | Yes | Dashboard setup is conditional on config | Route-by-route audit not performed |

## Recommended acceptance gates before implementation phases

1. Make startup command synchronization disabled by default; remove or guard all global sync paths. Allow a sync operation only when an explicitly approved development guild is configured and the target guild is validated.
2. Replace the accidental path-prefix cog filter with an explicit, reviewed extension allowlist or controlled discovery mechanism. Add a registry test that proves required cogs load and excluded cogs are deliberately marked disabled.
3. Derive and validate separate absolute database, backup, and log paths for a test environment; fail closed on overlap with production paths.
4. Prevent test mode from loading production `.env` or falling back to production credentials.
5. Reconcile command tests with the intended active registry, then require those tests to pass before command implementation.
6. Generate unique action IDs and deduplicate slash/prefix/aliases before computing the 800 target. Mark actions functional only after tracing command → shared service → repository/API and passing applicable tests.
7. Test and report each migration failure explicitly; do not swallow non-duplicate migration errors.
8. Decide whether legacy MongoDB support is intentionally retained or remove it only in a separately approved implementation phase after references and compatibility are understood.
