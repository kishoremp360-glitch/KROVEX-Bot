# Duplicate Command Report

## Scope
- Phase A read-only duplicate scan (static inventory + registry checks).
- No live Discord remote command reconciliation performed.
- No remote Discord commands deleted.

## Inventory summary
- Slash entries: 592
- Prefix entries: 505
- Duplicate slash full paths: none
- Duplicate prefix names: none
- Alias/name collisions: none
- Aliases owned by multiple commands: none

## Confirmed accidental local duplicate registrations removed
- None in this session.

## Potential/known historical duplicates retained (not removed)
- Prefix compatibility aliases guarded at runtime (bonk/highfive/intelligence collision guards) ? intentional/guarded, not removed.
  - Evidence: `bot/cogs/social/interactions.py`, `bot/cogs/fun/ratings.py`

## Remote-only stale registrations
- `/status` (stale top-level) ? previously observed; **not remotely verified and not removed** (no Discord API access).

## Full audit status (honest)
- Full 1,097-command individual security/functionality audit NOT completed.
- Tracker: {"completed": 206, "passed": 183, "warnings": 22, "failed": 0, "not_verified": 0, "not_started": 891, "last_completed_command_id": "slash:/modmail close"}
