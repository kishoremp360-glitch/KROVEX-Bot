# KROVEX Command Audit Report

## Scope / honesty
- Real inventory + partial evidence-based audit. **Full 1,097-command individual deep audit NOT completed** (no fabrication).
- No live Discord runtime verification performed. No Discord command deletions/sync performed by agent. No prod/Render changes.
- Phase A (inventory+duplicate scan) completed statically. Phase B partially completed (high-risk + sequential batches). Phase C: no confirmed accidental local duplicates removed. Phase D: targeted tests/compile only.

## Totals (recalculated from tracker)
- Discovered records: 1097 (slash total None, leaf 535, groups 57; prefix None)
- Audited/marked: 272
- PASS: 193 | WARNING: 22 | FAIL: 0 | NOT_VERIFIED: 0 | NOT_APPLICABLE: 57 | NOT_STARTED: 825
- Last sequential reviewed command ID: slash:/modmail view

## Duplicate scan (Phase A)
- Static inventory: no duplicate slash full paths; no duplicate prefix names; no alias/name collisions; no alias shared by multiple commands.
- AST scan: no duplicate app_commands/commands.command name within same class scope. AST "name collisions" were false positives (prefix vs slash same name, subcommands in different groups, inner dynamic handlers).
- Confirmed accidental local duplicate registrations removed: **0**.
- Potential duplicates retained: historical prefix alias collision guards (bonk/highfive/intelligence) remain intentional; not removed.
- Remote-only stale registration: `/status` previously observed as stale global command; **NOT remotely verified, NOT removed** (no Discord API access).

## Security/functionality fixes this session
- `bot/cogs/admin/developer.py`: added `is_bot_owner` runtime gate to `/dev modules`, `/dev module-info`, `/dev module-health`, `/dev integrations`, `/dev api-status` (previously exposed internal diagnostics to any user).
- `tests/test_dev_diagnostics_owner_gate.py`: regression test for dev owner gates.

## Tests / validation
- `python -m py_compile bot/cogs/admin/developer.py` => OK
- `pytest tests/test_dev_diagnostics_owner_gate.py tests/test_appeal_runtime_permissions.py -q` => 3 passed, 8 warnings (existing discord.py asyncio deprecation warning)
- Full test suite: NOT RUN.
- Live Discord/Render verification: NOT PERFORMED.

## Remaining blockers / unverified
- 825 commands remain NOT_STARTED (not individually deep-audited).
- 57 group nodes marked NOT_APPLICABLE (containers).
- No remote Discord reconciliation; stale global `/status` may still exist remotely.
- Existing warnings remain (Connect Four placeholder, echo guild-memory public model, giveaway list visibility, booster delete orphan-role consistency, some destructive commands missing confirmation).
- Automated static scan flagged additional privileged/destructive-name-no-confirmation candidates; require manual review.