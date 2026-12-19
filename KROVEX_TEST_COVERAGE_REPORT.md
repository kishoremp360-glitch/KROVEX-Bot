# KROVEX Test Coverage Report — Phase 0 Snapshot

**Date:** 2026-12-18  
**Checkout:** `fix/automod-functional-engine` at `627e557522ae668d80378c98a5d22578e3b9e509`  
**Test scope:** Offline only; no Discord login, command synchronization, live guild actions, or production database access.

## Test inventory observed

- `tests/` contained 133 Python test modules at audit time.
- Tests exist for many subsystems, including command registration, SQLite architecture, AutoMod, moderation, security, logging, tickets, music, SOUL, Vault, and dashboard behavior.
- Presence of a test module is not evidence that every command path is covered or that a test passed on this commit.

## Commands executed for this snapshot

| Command | Result | Interpretation |
|---|---|---|
| `py -m compileall -q bot tests` | Passed | Python files compiled successfully. This does not establish runtime functionality. |
| `py -m pytest -q tests/test_sqlite_architecture.py` | **6 passed** | Current isolated SQLite/WAL architecture tests passed. |
| `py -m pytest -q tests/test_command_restructuring.py` | **6 failed**, 240 warnings | Current expected command tree/aliases do not match the runtime produced by `load_cogs()`. Pytest emitted a summary but did not exit normally; process was stopped after the summary. |
| Full pytest suite | Not run | No current full-suite pass claim is made. |
| Live Discord / guild tests | Not run | Explicitly out of scope and not authorized. |

## Registration-specific failure details

The command test helper loads the current `DeathBot.load_cogs()` implementation. That implementation limits loaded cogs to AutoMod and Social packages; runtime measurement showed four loaded cogs, five slash root groups, 90 slash children, and 90 top-level prefix commands. The six command restructuring tests expect a broader command tree and aliases and all failed:

1. Expected slash root count did not match the five observed roots.
2. Expected standalone commands were absent.
3. Expected group set did not match current roots.
4. Expected `/eco` group was absent.
5. Expected `!latency` alias was absent.
6. Expected `mimic nick` command was absent.

This establishes a registration mismatch. It does not prove that excluded command implementations work when loaded, and it does not determine the number of unique actions after slash/prefix deduplication.

## Historical results not treated as current

`reports/phase_10_regression.md` and related reports describe passing results from earlier branches and snapshots. Their command totals vary (including 43, 62, and other documented totals) and conflict with the current observed runtime. Those historical results are not used as the current regression baseline.

## Coverage gaps

- No full-suite result for this checkout.
- No verified functional status for every active or source-defined command.
- No command-by-command permission, error-path, persistence, restart, or cross-guild isolation matrix.
- No proof that all buttons, menus, modals, context menus, or dashboard controls work.
- No live Discord behavior or permissions evidence.
- No unique action count or category distribution verified against actual implementations.
- No test-mode backup-path isolation evidence; source inspection instead found that backups use a fixed directory independent of a custom database path.

## Exit criteria for the next test milestone

1. Resolve the command loader/registry mismatch and make all registration tests pass.
2. Add and pass explicit sync-safety and test-path isolation tests before any bot startup that can contact Discord.
3. Run focused unit/service/repository/command tests per batch; record exact results.
4. Run full suite at a stable integration milestone and include warnings/skips and process exit behavior.
5. Keep live-test results separate and blocked until the test application and guild are verified and owner authorization is explicit.
