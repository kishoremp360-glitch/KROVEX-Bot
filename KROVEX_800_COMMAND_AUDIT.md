# KROVEX 800+ Command Audit — Phase 0

**Audit date:** 2026-12-18  
**Repository/worktree:** `kishorerai390/krovex`, `F:\Death Bot`  
**Branch/commit:** `fix/automod-functional-engine`, `627e557522ae668d80378c98a5d22578e3b9e509`  
**Mode:** Read-only audit; no application code changed, no Discord authentication, no command sync, no production action.

## Executive summary

This checkout does **not** currently have evidence for 800 unique functional command actions. In a local, offline registration check, the existing `DeathBot.load_cogs()` implementation loaded only four cog extensions: AutoMod and three Social cogs. The resulting runtime command tree had five slash root groups and 90 child commands. It also exposed 90 top-level prefix commands. Prefix commands and slash children overlap in purpose, and aliases are not unique actions, so these figures must not be added together as an action total.

The current command loader appears to exclude the rest of the cog tree. The existing command restructuring regression file expects the larger command catalog, but all six tests failed in this checkout. Separately, startup command sync defaults to enabled and the sync implementation performs a global sync. This is a production safety blocker; do not start the bot against any real application until command sync is explicitly disabled or safely constrained.

The SQLite/WAL path is the active database architecture. However, the backup directory is fixed to the repository's shared `db/backups` path even if `DATABASE_PATH` points to a separate test database. The configuration loader also automatically loads the shared root `.env` and does not define the test-mode isolation controls described by the project standards.

## Repository and change preservation

- The working tree was on `fix/automod-functional-engine` at commit `627e557522ae668d80378c98a5d22578e3b9e509`.
- A pre-existing modification to `AGENTS.md` was present and preserved. No other staged, modified, or untracked files were reported before this audit.
- `bot/cogs` contained 96 Python files in 33 feature directories at inspection time; `tests` contained 133 `test_*.py` modules.
- No machine-readable feature inventory JSON was found in the repository.
- Existing `reports/command_inventory.md`, `reports/command_registration_audit.md`, `docs/architecture/KROVEX_CURRENT_STATE_AUDIT.md`, and `reports/phase_10_regression.md` refer to older dates and/or other branches. Their totals differ from each other and do not match this checkout's observed runtime.

## Command registration evidence

The local measurement called the current `load_cogs()` implementation without logging in to Discord:

| Measure | Observed |
|---|---:|
| Loaded cog extensions | 4 |
| Slash root groups | 5 |
| Slash root group child commands | 90 |
| Top-level prefix commands | 90 |
| Unique actions after deduplicating slash/prefix implementations | Not established |
| 800 unique functional action target verified | No |

Observed slash roots and direct child counts:

| Root group | Child count |
|---|---:|
| `/mentions` | 6 |
| `/automod` | 25 |
| `/social` | 14 |
| `/interact` | 25 |
| `/react` | 20 |

`DeathBot.load_cogs()` in `bot/core/bot.py` skips all modules except those whose module paths start with `bot.cogs.social.` or `bot.cogs.automod.`. This matches the measured four loaded cog extensions. Feature code in the other cog directories is present in source but is not registered by this loader as written.

The current checkout's `tests/test_command_restructuring.py` expects a much larger slash tree and additional prefix aliases. Its targeted run produced **6 failed tests and 240 warnings**. Pytest printed the failure summary but the process did not exit normally; it was stopped after the summary. The failures are consistent with the currently restricted loader, so this is not evidence that the excluded cogs function correctly or incorrectly when loaded individually.

## Startup, configuration, and synchronization

Confirmed by reading current code:

1. `BotConfig.sync_commands_on_startup` defaults to `True`; `from_env()` also defaults `SYNC_COMMANDS_ON_STARTUP` to true.
2. `setup_hook()` invokes `sync_app_commands()` unless that setting is false.
3. `sync_app_commands()` optionally clears/syncs the configured development guild, then calls `self.tree.sync()` without a guild argument. That is a global sync path.
4. `owner_panel.py` exposes an owner-only prefix command that invokes the same sync function.
5. `bot/config.py` loads the root `.env` automatically. Search found no current implementation of `TEST_MODE`, `TEST_DISCORD_TOKEN`, `ALLOW_GLOBAL_COMMAND_SYNC`, `TEST_SYNC_COMMANDS_ON_STARTUP`, or separate test backup/log path settings.

No synchronization was performed during this audit. **Treat synchronization as blocked** until the global path is removed or explicitly protected and startup sync is opt-in and test-guild-only.

## Database and persistence architecture

- `bot/core/bot.py` initializes `SQLiteDatabaseManager` and binds repositories to it.
- `bot/database/sqlite_manager.py` declares WAL mode and foreign-key enforcement in its schema, provides async access, schema updates, and SQLite online backups.
- `tests/test_sqlite_architecture.py` directly exercises WAL, foreign keys, repository operations, and backup creation/pruning.
- A separate Motor/MongoDB `DatabaseManager` remains in `bot/database/connection.py`, and MongoDB fields remain in config/models. Current bot startup does not use this manager. This is legacy/duplicate architecture that should be reviewed, not evidence that MongoDB is the active database.
- **Isolation gap:** `SQLiteDatabaseManager.__init__()` accepts a custom database path but sets `backups_dir = BACKUPS_DIR`, which is fixed under the repository `db` directory. Consequently, a separate `DATABASE_PATH` does not by itself separate automatic backups. Existing SQLite tests manually override `backups_dir`, so those tests do not establish production/test backup isolation.
- Schema column migration code catches broad exceptions around `ALTER TABLE` and treats every exception as an already-present column. A non-duplicate migration failure could therefore be hidden; this needs targeted migration-failure tests before being considered safe.
- No production database was opened or modified. SQLite tests used temporary databases.

## Subsystem and feature status

The repository contains source directories for moderation, AutoMod, security, logging, welcome, tickets, role management, SOUL, Music, economy, leveling, community, entertainment, utilities, automation, voice, Vault, and owner/admin functionality. Their presence does not establish that their cogs load or their commands work in the current runtime.

The machine-readable inventory in `KROVEX_800_COMMAND_MASTER_INVENTORY.json` maps the 31 requested categories to likely source locations. Per-category unique action counts remain `null` until commands are enumerated, slash/prefix/alias duplication is resolved, and each action is traced to real behavior and evidence. Categories without a clearly identified source are not assumed to be missing functionality; they remain unclassified.

## Test evidence from this audit

- `py -m compileall -q bot tests`: passed.
- `py -m pytest -q tests/test_sqlite_architecture.py`: **6 passed**.
- `py -m pytest -q tests/test_command_restructuring.py`: **6 failed**, 240 warnings; process did not exit normally after emitting the summary.
- Full suite: not run.
- Live Discord tests: not run and not authorized.
- Prior QA reports claim green suites on different branches/snapshots; they are historical only and are not current baseline evidence.

## Highest-priority confirmed risks

1. **Global command sync can run from startup or the owner sync command.** Must be made opt-in and guild-scoped before any test/prod startup that could sync.
2. **Cog loading is restricted to AutoMod and Social source packages.** This prevents most current feature cogs from registering.
3. **Test DB path does not derive a separate backup path.** Database isolation alone is insufficient.
4. **Shared `.env` is automatically loaded and there is no test-mode configuration gate.** Test/production credential separation is not established.
5. **Current command inventory/test reports are stale and inconsistent.** They cannot support release or 800-action claims.

## Scope and limitations

This was a static/offline Phase 0 inspection, not a feature-by-feature behavioral certification. It did not enumerate every callback, service call, permission check, UI action, dashboard endpoint, or database transaction. The exact unique-action total and per-category functional statuses are therefore unknown. No source code or production configuration was modified.
