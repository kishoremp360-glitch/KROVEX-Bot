# KROVEX Security Baseline — Phase Zero

**Audit Date:** 2026-12-19  
**Branch:** `fix/automod-functional-engine`  
**Commit:** `627e557522ae668d80378c98a5d22578e3b9e509`  
**Scope:** Static source inspection; no penetration testing, no live Discord interaction, no production credential access.

---

## Security Posture Summary

| Domain | Status | Notes |
|--------|--------|-------|
| Authentication | ⚠️ Partial | Discord OAuth2 for dashboard; bot token only for gateway |
| Authorization | ✅ Good | Role hierarchy checks, permission decorators, owner bypass |
| Input Validation | ⚠️ Partial | Parameterized SQL; custom commands need audit |
| Secrets Management | ✅ Good | `.env` gitignored; `safe_repr()` masks secrets in logs |
| Encryption | ✅ Good | Fernet (AES-128) for Vault backups; TLS for Discord/API |
| Audit Logging | ⚠️ Partial | Structured logging exists; dashboard audit repo present |
| Rate Limiting | ❌ Missing | No global Discord HTTP rate limit middleware |
| Command Sync Safety | 🚨 Critical | Global sync enabled by default; no test-mode gate |
| Test/Prod Isolation | 🚨 Critical | No separation of DB, backups, config, credentials |

---

## Critical Security Findings

### CRIT-001: Global Command Synchronization Enabled by Default
**Location:** `bot/config.py:204, 363` → `bot/core/bot.py:358-359, 507-519`  
**Impact:** Every bot startup performs `tree.sync()` (global), consuming Discord's 200/day rate limit and potentially overwriting production commands.  
**Evidence:**
```python
# config.py
sync_commands_on_startup: bool = True  # DEFAULT TRUE
sync_commands_on_startup=parse_bool("SYNC_COMMANDS_ON_STARTUP", True)

# bot.py setup_hook()
if getattr(self.config, "sync_commands_on_startup", True):
    await self.sync_app_commands()

# bot.py sync_app_commands()
synced = await self.tree.sync()  # NO GUILD ARGUMENT = GLOBAL
```
**Remediation:** Default to `False`; require explicit `dev_guild_id`; guard global sync behind `ALLOW_GLOBAL_COMMAND_SYNC=true`.

### CRIT-002: No Test/Production Environment Isolation
**Location:** `bot/config.py` (loads `.env` automatically), `bot/database/sqlite_manager.py` (fixed backup dir)  
**Impact:** Test runs can use production token, write to production DB, overwrite production backups.  
**Missing Controls:**
- No `TEST_MODE` environment variable
- No `TEST_DISCORD_TOKEN`, `TEST_DATABASE_PATH`, `TEST_BACKUP_DIR`, `TEST_LOG_DIR`
- No path overlap detection (test DB path → production backup dir)
- No credential fallback rejection

### CRIT-003: Command Registration Conflicts Enable Privilege Escalation Risk
**Location:** Multiple cogs registering same command names (`owner`, `intelligence`, `mimic`, `nick`, `bonk`)  
**Impact:** Failed cog loads leave security features unregistered (moderation, welcome, utility). Owner commands may be overridden.  
**Evidence:** 7 cogs fail to load including `moderation`, `welcome`, `utility`, `admin.modern_commands`, `fun.ratings`, `mimic`, `social.interactions`.

---

## High Severity Findings

### HIGH-001: Broad Exception Handling in Schema Migrations
**Location:** `bot/database/sqlite_manager.py:_run_migrations`  
**Code:**
```python
try:
    await conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {col_def}")
except Exception:
    pass  # Swallows ALL exceptions
```
**Risk:** Genuine migration failures (disk full, permissions, syntax error, lock timeout) silently ignored. Schema drift possible.  
**Remediation:** Catch only `sqlite3.OperationalError` with "duplicate column" message; re-raise others.

### HIGH-002: Vault Backup Directory Not Isolated for Test Databases
**Location:** `bot/database/sqlite_manager.py:__init__`  
**Code:**
```python
self.backups_dir = BACKUPS_DIR  # Fixed to repo/db/backups
```
**Risk:** Test database backups overwrite production backup storage.  
**Remediation:** Derive `backups_dir` from `db_path` (e.g., `db_path.parent / "backups"`).

### HIGH-003: Legacy MongoDB Artifacts Create Architectural Confusion
**Location:** `bot/database/connection.py`, `bot/database/repositories/base.py`, `bot/config.py`, `bot/database/models.py`  
**Risk:** Parallel database implementation risk; developers may accidentally use MongoDB code; credential fields in config (`mongodb_uri`) encourage misconfiguration.  
**Remediation:** Audit all imports/references; remove or isolate in separate package with clear deprecation.

### HIGH-004: No Global Discord HTTP Rate Limit Handling
**Location:** Not found in codebase search  
**Risk:** Burst API calls (command sync, bulk moderation, vault uploads) can hit Discord global rate limits, causing temporary bans or failed operations.  
**Remediation:** Implement `aiohttp` middleware or `discord.py` HTTP override with bucket-aware rate limiting.

### HIGH-005: Custom Commands System — Arbitrary Code Execution Risk
**Location:** `bot/services/custom_command_service.py`, `bot/utils/custom_commands.py`  
**Risk:** If custom commands allow template execution with user input, potential for code injection.  
**Required Audit:** Verify:
- No `eval()`, `exec()`, `compile()` on user input
- Template engine is sandboxed (Jinja2 with `SandboxedEnvironment` or similar)
- Only safe built-ins exposed
- Execution timeout enforced
- Resource limits (memory, CPU) enforced

---

## Medium Severity Findings

### MED-001: Dashboard CSRF Protection Not Verified
**Location:** `bot/dashboard/server.py` and route handlers  
**Risk:** State-changing endpoints (POST/PATCH) may lack CSRF token validation.  
**Required:** Verify all mutating endpoints validate CSRF token from session.

### MED-002: Owner Authorization Relies on Monkey-Patch
**Location:** `bot/core/bot.py:_apply_bot_owner_universal_bypass()`  
**Risk:** Monkey-patching `Command.can_run` and `app_commands.Command._check_can_run` is brittle; may not cover all command types (context menus, autocomplete).  
**Remediation:** Use discord.py's built-in `owner_ids` and `is_owner()` override; remove monkey-patch.

### MED-003: Debug/Development Endpoints May Leak Information
**Location:** `bot/cogs/admin/developer.py`, `bot/cogs/admin/intelligence.py`, `bot/cogs/admin/ops.py`  
**Risk:** Diagnostic commands may expose internal state, config (even masked), stack traces.  
**Remediation:** Ensure all diagnostic commands require owner authorization; redact secrets in all outputs.

### MED-004: Pre-shutdown Vault Backup Timeout (8s) May Cause Data Loss
**Location:** `bot/core/bot.py:close()` — `asyncio.wait_for(_flush_shutdown_backup(), timeout=8.0)`  
**Risk:** Large databases on slow disks (Render ephemeral storage) may not complete backup in 8s.  
**Remediation:** Make timeout configurable; log warning but don't fail shutdown; consider async upload.

### MED-005: Invite Tracking Depends on Discord API Behavior Not Guaranteed
**Location:** `bot/cogs/welcome/cog.py`, `bot/services/welcome_service.py`  
**Risk:** Discord's invite tracking API has known limitations (vanity invites, expired invites, cached invites).  
**Remediation:** Document limitations clearly; don't claim perfect tracking; handle `NotFound` gracefully.

---

## Low Severity / Informational Findings

### LOW-001: Hardcoded Default Secrets in .env.example
**Location:** `.env.example` — `LAVALINK_PASSWORD=youshallnotpass`, `SESSION_SECRET_KEY=generate_a_random_32_character_secret_key_here`  
**Risk:** Developers may deploy without changing defaults.  
**Remediation:** Add startup validation that warns/errors on default values in production.

### LOW-002: Opus Codec Loading Falls Back Silently
**Location:** `bot/core/bot.py:setup_hook()` — Opus loading loop  
**Risk:** Voice features fail silently if Opus not available.  
**Remediation:** Log clear warning; disable voice features gracefully.

### LOW-003: Health Check Server Binds to 0.0.0.0 Unconditionally
**Location:** `bot/main.py:start_cloud_health_server()` — `"0.0.0.0"`  
**Risk:** In non-container environments, exposes health endpoint locally.  
**Remediation:** Bind to `127.0.0.1` unless `SPACE_ID`/`PORT` indicates cloud platform.

---

## Security Architecture Strengths

| Strength | Implementation |
|----------|----------------|
| **Parameterized SQL** | All repositories use `?` placeholders; no string interpolation in queries |
| **Secret Masking** | `BotConfig.safe_repr()` redacts tokens, API keys, secrets in logs/debug |
| **Vault Encryption** | Fernet (AES-128) for backup encryption; keys stored in `.env`/`.vault_key` |
| **Owner Bypass** | Universal authorization bypass for configured `owner_ids` (though monkey-patch) |
| **Role Hierarchy Checks** | Moderation commands validate `author.top_role > target.top_role` and bot permissions |
| **Ephemeral Responses** | Slash commands use `ephemeral=True` for sensitive outputs (audit logs, errors) |
| **Discord OAuth2** | Dashboard uses standard OAuth2 flow with state parameter |
| **Session Security** | Encrypted cookies via `SESSION_SECRET_KEY`; HttpOnly, Secure flags |
| **Fail-Closed Vault** | Remote backup upload failures don't block local operations; alerts sent |
| **Pre-flight Disaster Recovery** | Vault restorer attempts recovery before DB init; strict mode available |

---

## Compliance with Project Security Standards (AGENTS.md §8)

| Standard | Compliance | Evidence |
|----------|------------|----------|
| Never expose tokens/secrets | ✅ | `safe_repr()`, `.gitignore`, `.env.example` |
| Never hardcode credentials | ✅ | All secrets from environment |
| Never log sensitive config | ✅ | `safe_repr()` used in debug logging |
| Validate authorization server-side | ✅ | Permission checks in commands + services |
| Protect owner-only commands | ⚠️ | Monkey-patch works but brittle |
| Prevent privilege escalation | ⚠️ | Hierarchy checks exist; command conflicts weaken |
| Validate role hierarchy | ✅ | `_check_hierarchy()` in moderation |
| Validate bot permissions | ✅ | Checked before destructive actions |
| Prevent mass-action abuse | ✅ | Bulk commands require Admin; confirmation flags |
| Protect against SQL injection | ✅ | Parameterized queries throughout |
| Protect dashboard endpoints | ⚠️ | Auth + session; CSRF not verified |
| Preserve CSRF protection | ❓ | State param in OAuth; mutating endpoints need audit |
| Validate all external input | ⚠️ | Custom commands need audit |

---

## Test/Production Isolation Requirements (Per AGENTS.md §13)

| Requirement | Current State | Gap |
|-------------|---------------|-----|
| Test-only credentials | ❌ Missing | No `TEST_DISCORD_TOKEN` |
| Dedicated test application | ❌ Missing | No `TEST_CLIENT_ID` |
| Dedicated test guild | ❌ Missing | No `TEST_GUILD_ID` |
| Separate absolute DB path | ❌ Partial | `DATABASE_PATH` works but backup dir fixed |
| Separate backup path | ❌ Missing | Fixed `BACKUPS_DIR` |
| Separate log path | ❌ Missing | No `LOG_PATH` config |
| Reject production-path overlap | ❌ Missing | No validation |
| Disable production Vault/cloud | ❌ Missing | No `TEST_MODE` gate |
| Global sync disabled by default | ❌ Missing | Defaults to `True` |
| Startup sync disabled unless test guild | ❌ Missing | No test guild config |

---

## Recommended Security Remediation Order

### Phase 1A — Critical (Before Any Bot Startup)
1. [ ] Change `sync_commands_on_startup` default to `False`
2. [ ] Add `ALLOW_GLOBAL_COMMAND_SYNC` guard in `sync_app_commands()`
3. [ ] Implement `TEST_MODE` with separate credential/env requirements
4. [ ] Derive backup directory from database path

### Phase 1B — High (Before Feature Implementation)
5. [ ] Narrow migration exception handling
6. [ ] Resolve command registration conflicts (5 duplicates)
7. [ ] Audit custom commands for code execution safety
8. [ ] Verify dashboard CSRF on all mutating endpoints

### Phase 2 — Medium (Before Production Deploy)
9. [ ] Implement global Discord HTTP rate limit middleware
10. [ ] Replace owner monkey-patch with proper `is_owner()` override
11. [ ] Remove or isolate legacy MongoDB artifacts
12. [ ] Make pre-shutdown Vault backup timeout configurable
13. [ ] Add startup validation for default secret values
14. [ ] Document invite tracking limitations

---

## Sign-Off

**Auditor:** OpenCode AI Agent  
**Date:** 2026-12-19  
**Classification:** CONFIDENTIAL — Contains security architecture details  
**Distribution:** Project maintainers only  

**No production credentials were accessed. No live Discord API calls made. No penetration testing performed. This is a static source code security review only.**