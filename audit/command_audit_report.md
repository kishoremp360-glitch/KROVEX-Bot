# KROVEX Command Audit Report

## Scope / honesty
- Real inventory + partial evidence-based audit. **Full 1,097-command individual deep audit NOT completed** (no fabrication).
- No live Discord runtime verification performed. No Discord command deletions/sync performed by agent. No prod/Render changes.
- Phase A (inventory+duplicate scan) completed statically. Phase B partially completed (sequential + targeted high-risk). Phase C: no confirmed accidental local duplicates removed. Phase D: targeted tests/compile only.

## Totals (recalculated from tracker)
- Discovered records: 1097 (slash total None, leaf 535, groups 57; prefix None)
- Audited/marked: 311
- PASS: 226 | WARNING: 28 | FAIL: 0 | NOT_VERIFIED: 0 | NOT_APPLICABLE: 57 | NOT_STARTED: 786
- Last sequential reviewed command ID: slash:/music search search

## Duplicate scan (Phase A, static)
- Static inventory: no duplicate slash full paths; no duplicate prefix names; no alias/name collisions; no alias shared by multiple commands.
- AST scan: no duplicate app_commands/commands.command name within same class scope. Apparent collisions were false positives (prefix vs slash same name, subcommands in different groups, dynamic inner handlers named `cmd`).
- Confirmed accidental local duplicate registrations removed: **0**.
- Potential duplicates retained: historical prefix alias collision guards (bot/cogs/social/interactions.py, bot/cogs/fun/ratings.py) ? intentional; not removed.
- Remote-only stale registration: `/status` previously observed stale; **NOT remotely verified, NOT removed** (no Discord API access).

## Security/functionality fixes
- (Prior session on this branch) `bot/cogs/admin/developer.py`: added `is_bot_owner` runtime gate to `/dev modules`, `/dev module-info`, `/dev module-health`, `/dev integrations`, `/dev api-status`.
- (This continuation) No new code fixes; inspected privileged/destructive candidates and music commands.

## Privileged/destructive candidates inspected (Batch 13)
- `/admin roleremove` ? WARNING (manage_roles/default perms + hierarchy checks; no confirmation, normal mod action).
- `/admin rulesremove` ? WARNING (administrator/default perms; guild-scoped; no confirmation for single-rule delete).
- `/memory clear` ? WARNING (self-service guild+user scoped; no confirmation).
- `/knowledge delete` ? WARNING (manage_guild; guild-scoped; no confirmation; idempotent).
- `/workflow delete` ? WARNING (manage_guild default+runtime; guild-scoped; no confirmation).
- `/knowledge add/search`, `/memory search/view` ? PASS (scoped/permissioned/ephemeral as applicable).

## Tests / validation
- `python -m py_compile bot/cogs/admin/developer.py` => OK (prior session)
- `pytest tests/test_dev_diagnostics_owner_gate.py tests/test_appeal_runtime_permissions.py -q` => 3 passed, 8 warnings (prior session)
- No new code changes this continuation batch; no new tests run.
- Full test suite: NOT RUN. Live Discord/Render verification: NOT PERFORMED.

## Remaining blockers / unverified
- 786 commands remain NOT_STARTED (not individually deep-audited).
- 57 group nodes marked NOT_APPLICABLE (containers).
- No remote Discord reconciliation; stale global `/status` may still exist remotely.
- Existing warnings remain: Connect Four placeholder; echo guild-memory public model; giveaway list visibility; booster delete orphan-role consistency; some destructive commands missing confirmation.
- Automated static scan flagged additional privileged/destructive-name-no-confirmation candidates; require manual review.