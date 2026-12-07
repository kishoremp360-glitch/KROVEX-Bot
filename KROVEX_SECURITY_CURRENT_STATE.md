# KROVEX Security — Current State Inventory (V3)

**Repository:** `kishorerai390/krovex` (`origin`), `kishoremp360-glitch/KROVEX-Bot` (`glitch`), `theerealrai/KROVEX` (`space`)  
**Branch / HEAD:** `main` @ `61dcd91`  
**Working Tree:** Clean  
**Runtime Stack:** Python 3.14, `discord.py[voice]>=2.5.0`, `aiosqlite>=0.22.0`, `cryptography>=44.0.0`, `aiohttp>=3.11.0`, `wavelink>=3.4.0`

---

## 1. Feature Classification Summary

| Feature | Classification | Exact File / Class / Function | Verified Test Coverage |
|---|---|---|---|
| Anti-Nuke Event Listeners (ban, kick, channel del/create/update, role del/create/update, member admin grant, guild update, webhook create) | **IMPLEMENTED AND VERIFIED** | `bot/services/security_service.py` → `SecurityService` (`_resolve_audit_actor`, `_handle_nuke_action`, `on_*`) | `tests/test_security_cog.py`, `tests/test_phase_02_security_execution.py` |
| Response Levels `0–4` + Per-Guild Lock | **IMPLEMENTED AND VERIFIED** | `bot/services/security_service.py` → `_get_guild_lock`, `_handle_nuke_action`; `bot/cogs/security/cog.py` → `!securitylevel` | `tests/test_security_cog.py` |
| Sovereign & Whitelist Immunity (Guild Owner, Bot Owner, User Whitelist, Role Whitelist, Bot Self-Immunity) | **IMPLEMENTED AND VERIFIED** | `bot/services/security_service.py` → `_is_whitelisted`, `_apply_punishment` | `tests/test_security_whitelist_immunity.py` |
| Safe Lockdown & Overwrite-Restoring Unlockdown | **IMPLEMENTED AND VERIFIED** | `bot/services/security_service.py` → `safe_lockdown_guild`, `safe_unlockdown_guild`; `bot/cogs/security/cog.py`; `lockdown_channel_backups` table | `tests/test_security_cog.py` |
| Anti-Raid Join Rate + Composite Risk Scoring + Auto-Lockdown Expiry | **IMPLEMENTED AND VERIFIED** | `bot/services/security_service.py` → `compute_join_risk_score`, `on_member_join`, `process_expired_lockdowns` | `tests/test_security_cog.py`, `tests/test_security_attack_simulation.py` |
| Voice Channel-Hopping Disruption Security | **IMPLEMENTED AND VERIFIED** | `bot/services/security_service.py` → `on_voice_state_update` | `tests/test_security_attack_simulation.py` |
| Anti-Impersonation Lookalike Detection (Join Alert) | **IMPLEMENTED AND VERIFIED** | `bot/services/security_service.py` → `normalize_impersonation_name`, `is_impersonation_lookalike`, `on_member_join` | `tests/test_security_cog.py` |
| Joingate Interactive Verification | **IMPLEMENTED BUT UNVERIFIED** *(in this session)* | `bot/cogs/security/joingate.py` → `Joingate`; `bot/cogs/security/_joingate_views.py` | Exists in repo; not executed in V3 sweep |
| AutoMod Pipeline (`on_message`, `on_message_edit`, TTL cache, dangerous attachments, sticker spam, duplicate spam, 24h ladder) | **IMPLEMENTED AND VERIFIED** | `bot/services/automod_service.py` → `AutoModService`; `bot/cogs/automod/cog.py` → `AutoMod` | `tests/test_security_cog.py` |
| Threat Intelligence (Blacklist, Feed, Typosquat, Unicode Homoglyphs, Punycode, Shorteners) | **IMPLEMENTED AND VERIFIED** | `bot/services/threat_intelligence.py` → `ThreatIntelligenceService`, `normalize_confusable_domain` | `tests/test_threat_intel.py`, `tests/test_security_cog.py` |
| Moderation Core (`/ban`, `/unban`, `/kick`, `/timeout`, `/untimeout`, `/warn`, `/warnings`, `/clearwarns`, `/purge`, `/lock`, `/unlock`, `/slowmode`, `/softban`, `/case`, `/modhistory`, `/modstats`) | **IMPLEMENTED AND VERIFIED** *(core & P2 commands)* | `bot/cogs/moderation/cog.py` → `Moderation` | `tests/test_security_cog.py` (P2), moderation tests |
| Moderation Appeals | **IMPLEMENTED BUT UNVERIFIED** *(in this session)* | `bot/cogs/moderation/appeals.py` → `ModerationAppeals` | Not executed in V3 sweep |
| Least-Privilege OAuth2 Invite Permissions | **IMPLEMENTED AND VERIFIED** | `bot/utils/permissions.py` → `get_krovex_invite_permissions` (`1374690864374`, `administrator=False`) | `tests/test_utility_cog.py` |
| Vault Encrypted Backup, Fail-Closed DR & Guild Structure Snapshot/Diff | **IMPLEMENTED AND VERIFIED** | `bot/cogs/vault/cog.py` → `VaultCog` (`!vault snapshot/diff`); `bot/services/vault_restorer.py` | `tests/test_vault_cog.py`, `tests/test_vault_key_protection.py`, `tests/test_vault_recovery.py` |
| Security Dashboard API (`get_security_dashboard_data`) | **IMPLEMENTED AND VERIFIED** | `bot/dashboard/router.py` → `DashboardAPI.get_security_dashboard_data` | `tests/test_security_cog.py` |
| Security Dashboard HTML/Web Frontend | **MISSING** | `bot/dashboard/panels.py`, `bot/dashboard/server.py` | N/A |
| Discord Native AutoMod API Sync | **MISSING** | N/A | N/A |
| Timed-Ban Auto-Expiry & Live Guild Structure Auto-Restore Execution | **PARTIALLY IMPLEMENTED** *(snapshot + diff exist; automated Discord recreate execution not yet built)* | `bot/services/security_service.py` → `capture_guild_structure_snapshot`, `diff_guild_structure` | Snapshot/diff tested |
| Incident & Whitelist Tables | **DUPLICATED** | `security_logs` vs. `security_incidents`; `security_settings.whitelist_users` vs. `trusted_users` | `bot/database/sqlite_manager.py` |

---

## 2. Dependency & Supply-Chain Register (`requirements.txt`)

- `discord.py[voice]>=2.5.0` (MIT) — Core Discord gateway/REST & voice.
- `aiosqlite>=0.22.0` (MIT) — Primary async SQLite WAL persistence.
- `motor>=3.7.0` / `pymongo>=4.11.0` (Apache-2.0) — Legacy/optional dependency in `requirements.txt` (do **not** use for security; KROVEX runs SQLite).
- `python-dotenv>=1.0.1` (BSD-3-Clause) — `.env` loading.
- `aiohttp>=3.11.0` (Apache-2.0) — Async HTTP client & dashboard server.
- `cryptography>=44.0.0` (Apache-2.0 / BSD) — Vault Fernet AES-128-CBC + HMAC-SHA256 encryption.
- `spotipy>=2.25.0`, `PyNaCl>=1.5.0`, `davey>=0.1.6`, `yt-dlp>=2025.1.0`, `imageio-ffmpeg>=0.5.1`, `wavelink>=3.4.0`, `psutil>=7.0.0`, `Pillow>=11.0.0` — Music V2, voice, metrics, welcome cards.
- `pytest>=8.3.0`, `pytest-asyncio>=0.24.0` — Test runner.
