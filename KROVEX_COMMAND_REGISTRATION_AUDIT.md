# KROVEX Command Registration Audit — Phase Zero

**Audit Date:** 2026-12-19  
**Branch:** `fix/automod-functional-engine`  
**Commit:** `627e557522ae668d80378c98a5d22578e3b9e509`  
**Method:** Offline bot instantiation with temporary SQLite database; no Discord login, gateway connection, or command synchronization performed.

---

## Executive Summary

The current command registration system is **blocked by critical failures**:

1. **Discord 100 global command limit exceeded** — 100 root commands registered (at hard limit)
2. **5 command registration conflicts** — Duplicate command names prevent 7 cogs from loading
3. **Command restructuring tests failing** — 5 of 6 tests fail; expected tree ≠ actual tree
4. **No deduplication of slash/prefix/aliases** — Unique action count cannot be established

**Zero unique functional actions can be verified** until these blockers are resolved.

---

## Current Registration State (Offline Measurement)

### Loaded Extensions
| Status | Count | Details |
|--------|-------|---------|
| Successfully loaded | 30 | All cogs except 7 failed |
| Failed to load | 7 | 5 due to conflicts, 2 due to command limit |
| Total discovered | 37 | 33 feature dirs, some with multiple cog files |

### Slash Command Tree (Root Level)
- **Total root commands:** 100 (Discord hard limit)
- **Headroom:** 0 — **cannot add any new root commands**
- **Structure:** Mix of command groups and standalone commands
- **Expected (per tests):** 68 root commands (33 groups + 35 standalones)
- **Actual:** 100 root commands (exceeds test expectation by 32)

### Prefix Commands
- Not fully measurable offline (requires guild context for dynamic prefix)
- `bot.get_command()` shows many missing (e.g., `!ship` missing because `social.interactions` failed to load)
- Legacy aliases likely present but unmeasured

---

## Registration Conflicts (Blocking Cog Loads)

| Conflict | Command | Type | Source A (Loaded) | Source B (Failed) | Failed Cog |
|----------|---------|------|-------------------|-------------------|------------|
| 1 | `owner` | CommandAlreadyRegistered | `admin.owner_panel` | `admin.modern_commands` | `bot.cogs.admin.modern_commands` |
| 2 | `intelligence` | CommandRegistrationError | `admin.intelligence` | `fun.ratings` | `bot.cogs.fun.ratings` |
| 3 | `mimic` | CommandRegistrationError | Unknown (likely `admin.cog`) | `mimic.cog` | `bot.cogs.mimic.cog` |
| 4 | `nick` | CommandRegistrationError | Unknown (likely `utility.cog`) | `moderation.cog` | `bot.cogs.moderation.cog` |
| 5 | `bonk` | CommandRegistrationError | Unknown (likely `fun.cog`) | `social.interactions` | `bot.cogs.social.interactions` |

### Conflict Analysis

**Conflict 1: `owner` command**
- `admin/owner_panel.py` — Registers `/owner` group (or command) for owner dashboard
- `admin/modern_commands.py` — Also registers `owner` command
- **Resolution:** Rename one; `modern_commands` appears to be newer/experimental

**Conflict 2: `intelligence` command**
- `admin/intelligence.py` — Registers `/intelligence` group for diagnostics
- `fun/ratings.py` — Registers `intelligence` command (likely `/rate intelligence` or similar)
- **Resolution:** Move `fun/ratings` command under `/rate` group or rename

**Conflict 3: `mimic` command**
- `mimic/cog.py` — Primary mimic functionality
- Another cog (likely `admin/cog.py` or `utility/cog.py`) registers `mimic`
- **Resolution:** Audit all `mimic` registrations; consolidate to `mimic` cog

**Conflict 4: `nick` command**
- `moderation/cog.py` — **User additions** added `nick` prefix + slash commands
- Another cog (likely `utility/cog.py`) already registers `nick`
- **Resolution:** Remove duplicate from `moderation` OR remove from other cog; moderation is more appropriate home

**Conflict 5: `bonk` command**
- `social/interactions.py` — Registers `/interact bonk` (25 interaction commands)
- Another cog (likely `fun/cog.py`) registers `bonk` as standalone or under different group
- **Resolution:** Consolidate interaction commands under `/interact` group; remove standalone `bonk`

---

## Command Limit Breach (Discord 100 Root Command Limit)

### Current: 100 Root Commands
The bot has hit Discord's **hard limit of 100 global application commands** at the root level.

### Failed Loads Due to Limit
| Cog | Error |
|-----|-------|
| `bot.cogs.utility.cog` | `CommandLimitReached: maximum number of slash commands exceeded 100 globally` |
| `bot.cogs.welcome.cog` | `CommandLimitReached: maximum number of slash commands exceeded 100 globally` |

### Root Cause Analysis
The cog loader change (loading all cogs instead of only `social` + `automod`) exposed:
1. **Previously dormant command conflicts** (5 duplicates)
2. **Command sprawl** — Too many root-level commands/groups
3. **No command tree architecture** — Flat registration instead of hierarchical groups

### Discord Limits Reference
| Limit | Value | Current | Status |
|-------|-------|---------|--------|
| Global root commands | 100 | 100 | **AT LIMIT** |
| Subcommands per group | 25 | Varies | Check per group |
| Subcommand groups per group | 25 | Varies | Check per group |
| Command name length | 32 chars | OK | — |
| Description length | 100 chars | OK | — |

---

## Command Restructuring Test Results

**File:** `tests/test_command_restructuring.py`  
**Purpose:** Validates intended command tree structure against actual registration

| Test | Expected | Actual | Result | Root Cause |
|------|----------|--------|--------|------------|
| `test_root_command_count_and_headroom` | 68 roots, ≤100 limit | 100 roots | ❌ FAIL | Limit exceeded; too many roots |
| `test_retained_standalone_commands` | 32 specific standalones | Completely different set | ❌ FAIL | Tree structure mismatch; cogs failed |
| `test_retained_and_new_groups` | 33 specific groups | Different groups (uno, intelligence, echo, etc.) | ❌ FAIL | Wrong cogs loading; conflicts |
| `test_duplicate_retirements_from_tree` | `/love`, `/latency`, `/daily` retired | `/interact` group missing | ❌ FAIL | `social.interactions` failed to load |
| `test_prefix_backward_compatibility` | `!ship` with aliases exists | `!ship` missing | ❌ FAIL | `social.interactions` failed to load |
| `test_mimic_nick_collision_resolved` | No mimic/nick collision at root | Passes | ✅ PASS | Only test passing |

### Test Expectations vs Reality
The tests encode an **intended command architecture** that the current codebase does not match:
- **Intended:** 68 roots, 33 groups, 32 standalones, specific command names
- **Actual:** 100 roots, conflicts, missing cogs, limit breaches

**Conclusion:** Tests are **aspirational specifications**, not current reality validators. They must be updated to match the resolved architecture, or the architecture must be fixed to match tests.

---

## Slash/Prefix/Alias Deduplication Status

### Not Performed
No systematic deduplication has been done. The following overlap categories exist:

| Overlap Type | Example | Status |
|--------------|---------|--------|
| Slash + Prefix same action | `/ban` + `!ban` | Not deduplicated |
| Multiple prefixes | `!ban`, `.ban` | Not deduplicated |
| Aliases | `!nick` + `!nickname` | Not deduplicated |
| Slash group + standalone | `/nick` (group?) + `!nick` | Conflicting |
| Subcommand vs standalone | `/mod nick` vs `!nick` | Unknown |

### Required for Unique Action Count
To establish the 855 unique action target, every command must be mapped to a **stable action ID** (e.g., `KRV-MOD-001`) with:
- Primary interface (slash command path)
- Secondary interfaces (prefix, aliases)
- Category assignment
- Deduplication across interfaces

**Current unique action count: UNKNOWN (cannot be computed)**

---

## Cog Loading Architecture Issues

### Current Loader (`bot/core/bot.py:load_cogs`)
```python
for py_file in cogs_dir.rglob("*.py"):
    if py_file.name.startswith("_"): continue
    module_name = f"bot.{'.'.join(relative_parts)}"
    if module_name.startswith("bot.cogs.automod_v2."): continue
    # NO OTHER FILTERS — loads everything
    await self.load_extension(module_name)
```

### Problems
1. **No feature flag integration** — `ModuleRegistry`/`FeatureFlagService` exist but not used for loading
2. **No dependency ordering** — Cogs load in filesystem order; services may not be ready
3. **No conflict detection** — Duplicate commands crash loading (no graceful handling)
4. **No limit awareness** — Continues loading until Discord rejects (CommandLimitReached)
5. **No test-mode filtering** — Loads all cogs even in test environment

### Recommended Loader Architecture
```python
# 1. Load feature registry from DB (ModuleRegistry)
# 2. Respect feature flags (FeatureFlagService)
# 3. Define load order: core → services → features
# 4. Handle conflicts gracefully (log, skip, continue)
# 5. Enforce command limit headroom (stop at 90 roots)
# 6. Support test-mode selective loading
```

---

## Synchronization Safety Audit

### Startup Sync (`bot/core/bot.py:358-359`)
```python
if getattr(self.config, "sync_commands_on_startup", True):  # DEFAULT TRUE
    await self.sync_app_commands()
```

### Sync Implementation (`bot/core/bot.py:507-519`)
```python
async def sync_app_commands(self) -> None:
    if self.config.dev_guild_id:
        dev_guild = discord.Object(id=self.config.dev_guild_id)
        self.tree.clear_commands(guild=dev_guild)
        await self.tree.sync(guild=dev_guild)  # Guild sync (OK)
    
    synced = await self.tree.sync()  # 🚨 GLOBAL SYNC — NO GUILD ARGUMENT
```

### Owner Manual Sync (`bot/cogs/admin/owner_panel.py`)
- Prefix command `syncslash` calls `bot.sync_app_commands()`
- Same global sync path
- No authorization beyond owner check

### Risk Matrix
| Trigger | Sync Scope | Rate Limit Impact | Production Risk |
|---------|------------|-------------------|-----------------|
| Bot startup (default) | Global + Guild | 1 global + 1 guild per startup | 🚨 HIGH — 200/day global limit |
| Owner `!syncslash` | Global + Guild | 1 global + 1 guild per call | 🚨 HIGH — No confirmation |
| Test bot startup | Global + Guild | Pollutes production commands | 🚨 CRITICAL |

### Required Fixes
1. **Default `sync_commands_on_startup` to `False`**
2. **Guard `sync_app_commands()`** — Require explicit `dev_guild_id`, only guild-sync unless `ALLOW_GLOBAL_COMMAND_SYNC=true`
3. **Add test-mode gate** — `TEST_MODE=true` forces `sync_commands_on_startup=false`
4. **Owner sync command** — Require confirmation, default to guild-only, global opt-in flag

---

## Recommendations Priority Order

### P0 — Must Fix Before Any Implementation
1. **Disable global sync by default** — Config change + sync guard
2. **Resolve 5 command conflicts** — Rename/consolidate duplicate commands
3. **Reduce root commands to ≤90** — Restructure to subcommand groups, remove standalones
4. **Fix cog loader** — Add conflict handling, limit awareness, feature flag integration

### P1 — Must Fix Before Unique Action Registry
5. **Implement test mode isolation** — Separate DB, backup, config, credentials
6. **Update command restructuring tests** — Match resolved architecture
7. **Run full test suite green** — All registration tests pass

### P2 — Architecture Improvements
8. **Audit legacy MongoDB artifacts** — Decide retain/remove
9. **Narrow migration exception handling** — Don't swallow real errors
10. **Derive backup path from DB path** — Fix isolation gap

---

## Verification Checklist for Phase 1 Completion

- [ ] `sync_commands_on_startup` defaults to `False`
- [ ] `sync_app_commands()` refuses global sync without explicit opt-in
- [ ] All 5 command conflicts resolved (renamed/consolidated)
- [ ] Root command count ≤ 90 with ≥10 headroom
- [ ] All 33 feature directory cogs load without errors
- [ ] `test_command_restructuring.py` — 6/6 tests pass
- [ ] `TEST_MODE` environment variable recognized and enforced
- [ ] Test DB path derives separate backup/log paths
- [ ] No production `.env` loaded in test mode
- [ ] Unique action ID registry design approved

---

*Audit completed offline. No Discord API calls. No production credentials used. No database modifications.*