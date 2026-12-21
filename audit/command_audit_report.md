# KROVEX Command Audit Report

## Scope / honesty
- Real inventory + partial evidence-based audit. **Full 1,097-command individual deep audit NOT completed** (no fabrication).
- No live Discord runtime verification performed. No Discord command deletions/sync performed by agent. No prod/Render changes.
- Phase A static duplicate scan done. Phase B partial sequential+targeted audit. Phase C no confirmed accidental local duplicates removed. Phase D targeted tests/compile only when code changed.

## Totals (recalculated from tracker)
- Discovered records: 1097 (slash total None, leaf 535, groups 57; prefix None)
- Audited/marked: 336
- PASS: 242 | WARNING: 37 | FAIL: 0 | NOT_VERIFIED: 0 | NOT_APPLICABLE: 57 | NOT_STARTED: 761
- Last sequential reviewed command ID: slash:/vc vcshow

## Duplicate scan (static)
- No duplicate slash full paths, no duplicate prefix names, no alias/name collisions, no alias shared by multiple commands.
- AST scan: no duplicate app_commands/commands.command name within same class scope; apparent collisions were false positives (prefix/slash same name, different groups, dynamic inner handlers).
- Confirmed accidental local duplicate registrations removed: **0**.
- Potential duplicates retained: historical prefix alias collision guards (bot/cogs/social/interactions.py, bot/cogs/fun/ratings.py).
- Remote-only stale registration: `/status` previously observed stale; **NOT remotely verified, NOT removed**.

## Security/functionality fixes
- `bot/cogs/admin/developer.py`: owner gate added to `/dev modules|module-info|module-health|integrations|api-status` (commit 6977fa9 on this branch).
- No new code fixes in Batch 13/14.

## Batch 14 findings (new)
- `/music settings lavalink` reconnect ? WARNING (no explicit admin/owner gate on reconnect action; ops abuse risk).
- `/music settings djrole` ? WARNING (manage_guild/owner gate applies even to view; minor over-restriction).
- Owner VC mass actions (`vckickall`,`vcbanall`,`vcunbanall`,`vcmuteall`,`vcunmuteall`,`vcdeafenall`,`vcundeafenall`) ? WARNING (permission-gated but no confirmation; mass impact).
- VC single-target commands inspected by shared helper pattern (`_resolve_caller_vc`/`_check_target`) ? PASS with spot checks.

## Tests / validation
- Prior: `python -m py_compile bot/cogs/admin/developer.py` OK; `pytest tests/test_dev_diagnostics_owner_gate.py tests/test_appeal_runtime_permissions.py -q` => 3 passed, 8 warnings.
- Batch 13/14: no code changes; no tests run.
- Full test suite: NOT RUN. Live Discord/Render verification: NOT PERFORMED.

## Remaining blockers / unverified
- 761 commands remain NOT_STARTED (not individually deep-audited).
- 57 group nodes marked NOT_APPLICABLE.
- Some VC handlers in Batch 14 marked by consistent pattern + spot checks (not full line-by-line for every handler).
- No remote Discord reconciliation; stale global `/status` may still exist remotely.
- Existing warnings remain (Connect Four placeholder; echo guild-memory public model; giveaway list visibility; booster delete orphan-role consistency; some destructive commands missing confirmation).