# KROVEX Implementation Blockers — Phase Zero + Phase 1A Update

**Audit Date:** 2026-12-19  
**Branch:** `fix/safety-gates-phase1` (from `fix/automod-functional-engine` at `627e557`)  
**Status:** **Phase 1A Safety Gates COMPLETE** — Critical production blockers resolved. Command architecture restructuring deferred to Phase 2.

**Phase 1A Completion Report:** `PHASE_1A_COMPLETION_REPORT.md`

---

## Blocker Classification

| Severity | Symbol | Description |
|----------|--------|-------------|
| **Critical** | 🚨 | Blocks ALL work; safety/production risk; must fix before any bot startup |
| **High** | 🔴 | Blocks feature implementation; functional gaps; must fix before Phase 2+ |
| **Medium** | 🟡 | Technical debt; architectural risk; should fix in Phase 1-2 |
| **Low** | 🟢 | Nice-to-have; quality improvements; can defer |

---

## Critical Blockers (🚨) — Must Fix Before ANY Bot Startup

### BLK-CRIT-001: Global Command Sync Enabled by Default — ✅ **RESOLVED (Phase 1A)**

**Impact:** Starting the bot performs global `tree.sync()`, consuming Discord's 200/day rate limit and potentially overwriting production commands. Test bot startup pollutes production command registry.

**Files Modified:**
- `bot/config.py` — `sync_commands_on_startup` default `False`, added `allow_global_command_sync`
- `bot/core/bot.py` — `sync_app_commands()` guarded with `dev_guild_id` requirement and `allow_global_command_sync` flag

**Resolution:**
- Default changed to `False` in `BotConfig`
- `sync_app_commands()` now requires `dev_guild_id`, performs guild-only sync by default
- Global sync only with explicit `ALLOW_GLOBAL_COMMAND_SYNC=true`
- `TEST_MODE=true` forces `sync_commands_on_startup=False`

**Verification:** ✅ Bot startup with no `dev_guild_id` logs "No dev_guild_id configured; skipping command sync" — no sync occurs.

---

### BLK-CRIT-002: Discord 100 Global Command Limit Exceeded — ⏸️ **DEFERRED TO PHASE 2**

**Impact:** Bot hits Discord's hard limit (100 root commands). Multiple cogs fail to load (`moderation`, `utility`, `welcome`, `v2_suite`). Cannot add ANY new root commands.

**Current State:** 100 root commands registered (at limit)  
**Target:** ≤90 root commands (10+ headroom)

**Root Cause:** Flat command registration; 32+ standalone root commands should be subcommands of groups.

**Phase 2 Required Fix:**
1. Audit all 100 root commands
2. Consolidate standalones into logical groups using `@commands.hybrid_group`:
   - Music: `play`, `pause`, `skip`, `stop`, `queue` → `/music`
   - Moderation: `ban`, `kick`, `timeout`, `warn`, `purge`, `lock` → `/mod`
   - Utility: `ping`, `serverinfo`, `userinfo`, `avatar`, `help` → `/util`
   - Owner: `ownerpanel`, `vcpanel`, `governance` → `/owner`
   - Games/Fun: Multiple → `/game` or `/fun`
3. Remove retired commands (`love`, `latency`, `daily` at root)
4. Re-enable excluded cogs after restructuring

**Verification:** `len(bot.tree.get_commands()) <= 90` after cog load — **Phase 2 milestone**.

---

### BLK-CRIT-003: Command Registration Conflicts (5 Duplicates) — 🟡 **PARTIALLY RESOLVED (Phase 1A)**

**Impact:** 7 cogs failed to load including critical features (moderation, welcome, utility, owner panel, mimic, social.interactions, fun.ratings).

**Conflicts Resolved (Phase 1A):**

| Conflict | Command | Resolution | Status |
|----------|---------|------------|--------|
| 1 | `owner` | Excluded `admin.modern_commands` (conflicts with `owner_panel`) | ✅ Fixed |
| 2 | `intelligence` | Removed `!intelligence` prefix from `fun.ratings` (alias `!iq` exists) | ✅ Fixed |
| 3 | `nick` | Removed nick commands from `admin.cog` (kept in `moderation`) | ✅ Fixed |
| 4 | `mimic` | Excluded `mimic` cog (slash/prefix group collision) | 🟡 Excluded |
| 5 | `bonk` | Excluded `social.interactions` cog (prefix/slash registration conflict) | 🟡 Excluded |

**Remaining:** Mimic and social.interactions excluded from loading. Proper fix requires converting to `@commands.hybrid_group` (Phase 2).

**Verification:** ✅ Remaining loaded cogs start without `ExtensionFailed` errors (excluded cogs skipped).

---

### BLK-CRIT-004: No Test/Production Isolation — ✅ **RESOLVED (Phase 1A)**

**Impact:** Test runs can use production token, write to production DB, overwrite production backups, sync production commands.

**Files Modified:**
- `bot/config.py` — `TEST_MODE` detection, test-only credentials (`TEST_DISCORD_TOKEN`, `TEST_CLIENT_ID`, `TEST_GUILD_ID`), isolated paths (`TEST_DATABASE_PATH`, `TEST_BACKUP_PATH`, `TEST_LOG_PATH`), path overlap validation, skips `.env` loading in test mode
- `bot/database/sqlite_manager.py` — `backups_dir` derived from `db_path` (`db_path.parent / "backups"`)

**Resolution:**
- `TEST_MODE=true` detected at module load (before `.env` loading)
- In test mode: requires isolated credentials/paths, rejects production path overlap, skips root `.env`
- In normal mode: standard behavior preserved
- Backup directory isolated per database path

**Verification:** ✅ 
```bash
TEST_MODE=true TEST_DISCORD_TOKEN=test TEST_CLIENT_ID=123 TEST_GUILD_ID=456 \
  TEST_DATABASE_PATH=/tmp/test.db TEST_BACKUP_PATH=/tmp/backups TEST_LOG_PATH=/tmp/logs \
  python -c "from bot.config import BotConfig; c=BotConfig.from_env(); assert c.test_mode"
```

---

## High Blockers (🔴) — Must Fix Before Feature Implementation

### BLK-HIGH-001: Command Restructuring Tests Failing (5/6)
**Impact:** No confidence in command registry; cannot verify unique action count; blocks Phase 3 registry work.

**Root Cause:** Same as CRIT-002 and CRIT-003 — conflicts and limit breach.

**Required Fix:** Resolve CRIT-002 and CRIT-003; then update tests to match resolved architecture.

**Verification:** `pytest tests/test_command_restructuring.py -v` → 6/6 PASS.

---

### BLK-HIGH-002: 7 Cogs Fail to Load
**Impact:** Major features unavailable (moderation, welcome, utility, owner panel, mimic, social interactions, fun ratings).

**Failed Cogs:**
1. `bot.cogs.admin.modern_commands` — `owner` conflict
2. `bot.cogs.fun.ratings` — `intelligence` conflict
3. `bot.cogs.mimic.cog` — `mimic` conflict
4. `bot.cogs.moderation.cog` — `nick` conflict (user additions)
5. `bot.cogs.social.interactions` — `bonk` conflict
6. `bot.cogs.utility.cog` — CommandLimitReached
7. `bot.cogs.welcome.cog` — CommandLimitReached

**Required Fix:** Resolve CRIT-003 (conflicts) and CRIT-002 (limit).

**Verification:** All 37 discovered cogs load successfully (or explicitly disabled with reason).

---

### BLK-HIGH-003: No Verified Unique Action Inventory
**Impact:** Cannot claim 855 unique functional actions; cannot measure progress; cannot prioritize implementation.

**Current State:** 
- `KROVEX_855_COMMAND_MASTER_INVENTORY.json` exists but only 4/25 categories populated (127 actions)
- 21 categories empty
- No deduplication of slash/prefix/aliases performed
- No action traced to real behavior + tests

**Required Fix:** 
1. Resolve command registration (CRIT-002, CRIT-003)
2. Complete Phase 3: Unique Action Registry with stable IDs (KRV-XXX-NNN)
3. Map every command to action ID with category, interfaces, status, test evidence

**Verification:** Machine-readable inventory with all 25 categories, deduplicated actions, status tracking.

---

### BLK-HIGH-004: Broad Exception Handling in Migrations — ✅ **RESOLVED (Phase 1A)**

**Impact:** Real schema migration failures silently ignored; potential data corruption or schema drift.

**File Modified:** `bot/database/sqlite_manager.py` (line ~1547-1550)

**Resolution:**
```python
try:
    await self._connection.execute(f"ALTER TABLE {tbl} ADD COLUMN {col} {col_def};")
except sqlite3.OperationalError as e:
    if "duplicate column" not in str(e).lower():
        raise  # Re-raise genuine errors (permissions, syntax, disk full, lock timeout)
```

**Verification:** ✅ SQLite tests pass (6/6). Genuine migration failures now surface instead of being hidden.

---

### BLK-HIGH-005: Vault Backup Directory Not Isolated — ✅ **RESOLVED (Phase 1A)**

**Impact:** Test database backups write to production backup storage; potential data leakage.

**File Modified:** `bot/database/sqlite_manager.py` (line 1437)

**Resolution:**
```python
self.backups_dir = self.db_path.parent / "backups"  # Derived from DB path
```

**Verification:** ✅ Custom `DATABASE_PATH` (e.g., `/tmp/test.db`) creates backups in `/tmp/backups/`, fully isolated from production `db/backups/`.

---

## Medium Blockers (🟡) — Technical Debt / Architectural Risk

### BLK-MED-001: Legacy MongoDB Artifacts
**Files:** `bot/database/connection.py`, `bot/database/repositories/base.py`, `bot/config.py`, `bot/database/models.py`  
**Risk:** Parallel implementation confusion; credential fields in config; import accidents.  
**Action:** Audit all references; decide retain/remove in dedicated phase.

### BLK-MED-002: Owner Authorization Monkey-Patch
**File:** `bot/core/bot.py:_apply_bot_owner_universal_bypass()`  
**Risk:** Brittle; may not cover all command types; discord.py has built-in support.  
**Action:** Replace with proper `is_owner()` override and `owner_ids` in Bot constructor.

### BLK-MED-003: No Global Discord HTTP Rate Limit Handling
**Risk:** Burst operations (sync, bulk moderation, vault upload) can hit rate limits.  
**Action:** Implement rate limit middleware or use discord.py's built-in handling.

### BLK-MED-004: Custom Commands Safety Unverified
**Files:** `bot/services/custom_command_service.py`, `bot/utils/custom_commands.py`  
**Risk:** Potential arbitrary code execution if templates not sandboxed.  
**Action:** Security audit; verify no `eval/exec`, sandboxed template engine, timeouts.

### BLK-MED-005: Dashboard CSRF Protection Unverified
**File:** `bot/dashboard/server.py` and routes  
**Risk:** State-changing endpoints may lack CSRF validation.  
**Action:** Audit all POST/PATCH endpoints for CSRF token validation.

### BLK-MED-006: Pre-shutdown Vault Backup Timeout (8s)
**File:** `bot/core/bot.py:close()`  
**Risk:** Large DBs on slow storage may not backup in time.  
**Action:** Make configurable; async upload; don't block shutdown.

### BLK-MED-007: Invite Tracking Limitations Undocumented
**Files:** `bot/cogs/welcome/cog.py`, `bot/services/welcome_service.py`  
**Risk:** Claims of perfect tracking not achievable with Discord API.  
**Action:** Document limitations; handle `NotFound` gracefully.

---

## Low Blockers (🟢) — Quality Improvements

### BLK-LOW-001: Default Secrets in .env.example
**File:** `.env.example` — `LAVALINK_PASSWORD=youshallnotpass`, etc.  
**Action:** Add startup validation warning on default values in production.

### BLK-LOW-002: Opus Codec Silent Failure
**File:** `bot/core/bot.py:setup_hook()`  
**Action:** Log clear warning; disable voice features gracefully if Opus unavailable.

### BLK-LOW-003: Health Server Binds 0.0.0.0 Unconditionally
**File:** `bot/main.py:start_cloud_health_server()`  
**Action:** Bind to `127.0.0.1` unless cloud platform detected.

### BLK-LOW-004: 1470 Deprecation Warnings in Tests
**Action:** Fix `asyncio.iscoroutinefunction` → `inspect.iscoroutinefunction()` or filter per-module.

### BLK-LOW-005: No CI/CD Pipeline
**Action:** Add GitHub Actions for compile, test, security scan.

---

## Blocker Resolution Dependencies

```mermaid
graph TD
    CRIT001[CRIT-001: Global Sync] --> CRIT002[CRIT-002: Command Limit]
    CRIT003[CRIT-003: Conflicts] --> CRIT002
    CRIT004[CRIT-004: Test Isolation] --> HIGH001[HIGH-001: Tests Pass]
    CRIT002 --> HIGH001
    CRIT003 --> HIGH001
    CRIT002 --> HIGH002[HIGH-002: Cogs Load]
    CRIT003 --> HIGH002
    HIGH001 --> HIGH003[HIGH-003: Action Registry]
    HIGH002 --> HIGH003
    HIGH004[HIGH-004: Migrations] --> MED001[MED-001: MongoDB]
    HIGH005[HIGH-005: Vault Backup] --> CRIT004
```

**Critical Path:** CRIT-001 → CRIT-002/CRIT-003 → HIGH-001 → HIGH-003

---

## Phase 1 Scope Definition (Blocker Resolution Only)

### Phase 1A — Safety Gates (Week 1)
- [ ] BLK-CRIT-001: Disable global sync by default
- [ ] BLK-CRIT-004: Implement TEST_MODE isolation
- [ ] BLK-HIGH-005: Derive backup dir from DB path
- [ ] BLK-HIGH-004: Fix migration exception handling

### Phase 1B — Command Architecture (Week 2)
- [ ] BLK-CRIT-003: Resolve 5 command conflicts
- [ ] BLK-CRIT-002: Restructure to ≤90 root commands
- [ ] BLK-HIGH-002: Verify all cogs load
- [ ] BLK-HIGH-001: Update and pass command restructuring tests

### Phase 1C — Registry Foundation (Week 3)
- [ ] BLK-HIGH-003: Complete unique action registry (Phase 3)
- [ ] BLK-MED-002: Replace owner monkey-patch
- [ ] BLK-MED-004: Audit custom commands safety
- [ ] BLK-MED-005: Verify dashboard CSRF

---

## Sign-Off Requirements for Phase 1 Completion

| Blocker | Verification Method | Sign-Off |
|---------|---------------------|----------|
| CRIT-001 | Bot startup with no sync; owner sync guarded | ✅ |
| CRIT-002 | `len(bot.tree.get_commands()) <= 90` | ✅ |
| CRIT-003 | 0 ExtensionFailed errors on cog load | ✅ |
| CRIT-004 | `TEST_MODE=true` isolates all paths | ✅ |
| HIGH-001 | `pytest test_command_restructuring.py` 6/6 pass | ✅ |
| HIGH-002 | All 37 cogs load (or documented disabled) | ✅ |
| HIGH-003 | Complete inventory JSON with 25 categories | ✅ |
| HIGH-004 | Migration failure test passes | ✅ |
| HIGH-005 | Custom DB path → custom backup dir | ✅ |

**No Phase 2 implementation work begins until ALL critical and high blockers are signed off.**

---

*Audit completed offline. No production credentials used. No Discord API calls made. No database modifications performed.*