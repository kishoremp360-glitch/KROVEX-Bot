# KROVEX — Complete Security Audit & Architecture Assessment (Phase 1)

**Audit Scope:** Read-only assessment of the existing KROVEX (`DeathBot`) codebase  
**Repository State at Audit:** Branch `main` (`29aa795`), with local uncommitted changes in `bot/services/security_service.py`, `tests/test_security_cog.py`, and `lavalink/README.md` from prior session work.  
**Constraint:** **AUDIT ONLY.** No existing cogs were deleted, no production services were rewritten, and no deployment or merge actions were taken.

---

## 1. Executive Summary

KROVEX already possesses a substantial, modular Discord security, moderation, logging, and encrypted Vault disaster-recovery foundation built on `discord.py` (`AutoShardedBot`) and `aiosqlite` (`SQLiteDatabaseManager`). Unlike bare-bones bots, KROVEX already includes:
- Event-driven anti-nuke & anti-raid (`SecurityService` + `Security` cog + `Joingate`),
- A multi-stage message filter + threat-intelligence URL scanner (`AutoModService` + `ThreatIntelligenceService`),
- Moderation commands with role-hierarchy enforcement and appeals (`Moderation` + `ModerationAppeals`),
- Granular event logging (`Logging` + `LoggingService`),
- Fernet-encrypted database backup & fail-closed startup recovery (`VaultCog` + `VaultDisasterRestorer`).

However, to operate reliably as an **enterprise-grade security platform for large public communities**, the audit identified **confirmed safety gaps** (most notably: destructive/non-restorative `/unlockdown`, missing lockdown levels 0–4, missing anti-impersonation/homoglyph detection, missing `on_message_edit` AutoMod scanning, default `Administrator (8)` invite permissions, and dual/overlapping incident & whitelist tables) alongside **untested failure paths** (429/403 resilience, concurrent raid bursts, and live-guild structure snapshot/restore).

---

## 2. Existing Security Feature Inventory

| Feature | Classification | Exact Location |
|---|---|---|
| Anti-Nuke Event Engine (bans, kicks, channel/role del/create, role/member perm escalation, guild update, webhooks) | **Partially implemented** *(core listeners present; missing per-guild response levels 0–4, deduplication lock, and live structure restore)* | `bot/services/security_service.py` → `SecurityService` (`_handle_nuke_action`, `_resolve_audit_actor`, `_newly_granted_dangerous_perms`, `on_*`) |
| Security Configuration & Panels | **Fully implemented** *(22+ slash/prefix commands + interactive views)* | `bot/cogs/security/cog.py` → `Security`; `bot/cogs/security/panel.py` → `SecurityWhitelistView` |
| Anti-Raid Join-Rate & Account-Age Gate | **Partially implemented** *(tracks `join_rate_max`/`join_rate_seconds` and `account_age_threshold_hours`, but lacks automatic staged lockdown levels & auto-expiry)* | `bot/services/security_service.py` → `SecurityService.on_member_join` |
| Joingate Onboarding / Quarantine | **Implemented** *(assigns `unverified_role_id` on join, interactive setup/toggle/post)* | `bot/cogs/security/joingate.py` → `Joingate`; `bot/cogs/security/_joingate_views.py` |
| Server Lockdown / Unlockdown | **Implemented but unsafe** *(`_execute_unlockdown` resets `@everyone` `send_messages = None` across all text channels without restoring prior overwrites)* | `bot/cogs/security/cog.py` → `Security._execute_lockdown`, `Security._execute_unlockdown` |
| Anti-Spam & Content Filtering | **Partially implemented** *(covers bad words, custom regex/word/domain, invites, links, caps, emojis, mentions, flood, zalgo + 24h escalation ladder; lacks `on_message_edit`, duplicate/cross-channel spam, sticker/attachment spam)* | `bot/services/automod_service.py` → `AutoModService` (`on_message`, `_apply_action`); `bot/cogs/automod/cog.py` → `AutoMod` |
| Anti-Phishing & Threat Intelligence | **Partially implemented** *(curated domain list + async feed fetch + Discord/Steam typosquatting + Nitro TLD; lacks Unicode homoglyph/punycode normalization & URL shortener expansion)* | `bot/services/threat_intelligence.py` → `ThreatIntelligenceService` (`check_url`, `scan_message`, `update_feed_async`) |
| Anti-Impersonation & Account Takeover | **Missing** | N/A |
| Voice Security (mass-join / disruption) | **Missing** *(VC management exists in `cogs/ownervc/`, not raid/disruption security)* | N/A |
| Security Dashboard Web UI | **Missing** *(OAuth2 + guild permission verification exists in `bot/dashboard/router.py`, but no security endpoints)* | `bot/dashboard/router.py` → `DashboardRouter` |

---

## 3. Existing Moderation Inventory

| Capability | Classification | Exact Location |
|---|---|---|
| `/ban`, `/unban`, `/kick` | **Fully implemented** *(with `_check_hierarchy`)* | `bot/cogs/moderation/cog.py` → `Moderation` |
| `/timeout`, `/untimeout` | **Fully implemented** *(with `moderate_members` & hierarchy checks)* | `bot/cogs/moderation/cog.py` → `Moderation` |
| `/warn`, `/warnings`, `/clearwarns` | **Fully implemented** *(persisted in `warnings` table)* | `bot/cogs/moderation/cog.py` → `Moderation` |
| `/purge`, `/lock`, `/unlock`, `/slowmode` | **Fully implemented** | `bot/cogs/moderation/cog.py` → `Moderation` |
| `/appeal setup|status|view` & modals | **Fully implemented** | `bot/cogs/moderation/appeals.py` → `ModerationAppeals`, `AppealStartView`, `AppealReviewView`, `AppealSubmitModal` |
| `/softban` | **Missing** | N/A |
| `/case` (unified case ID inspection), `/modhistory`, `/modstats` | **Missing / Partial** *(`moderation_logs` and `warnings` exist, but no unified `/case`, `/modhistory`, or `/modstats` commands)* | `bot/database/sqlite_manager.py` (`moderation_logs`, `warnings`) |
| Timed punishment auto-expiry (tempban) & evidence attachments | **Missing** *(Discord native timeout expires automatically; tempban scheduler & structured evidence refs not implemented)* | N/A |

---

## 4. Anti-Nuke Assessment

- **What works:**
  - `SecurityService` tracks per-actor sliding windows (`_track`, `_prune_window`), enforces 4-tier immunity (`guild.owner_id`, `bot.config.owner_ids`, `whitelist_users`, `whitelist_roles`), checks bot-vs-target role hierarchy (`pos_member >= pos_me`), and defaults to `not_configured` / `log_only` so unconfigured guilds aren't hit with blind auto-bans.
  - Hardened `_resolve_audit_actor` correlates `target_id` and `created_at <= 15s` across `limit=5` audit entries and enforces bot self-immunity (`bot.user.id`).
- **Gaps & Risks:**
  - **No response-level engine (Levels 0–4):** `event_punishments` maps directly to `warn`/`timeout`/`quarantine`/`kick`/`ban`/`log_only`, without staged containment (e.g. Level 2 strip dangerous roles vs. Level 4 emergency lockdown + owner DM).
  - **No per-guild async lock / deduplication:** Concurrent gateway events during a nuke burst can trigger overlapping `log_incident` + `_apply_punishment` calls.
  - **No quarantine role permission sync on new channels:** `_get_quarantine_role` sets channel overwrites when first creating `⚠️ Quarantined`, but newly created channels afterward are not automatically denied for the quarantine role.
  - **No guild structure backup/restore:** Cannot roll back deleted channels, roles, or overwritten permissions.

---

## 5. Anti-Raid Assessment

- **What works:**
  - `on_member_join` checks `account_age_threshold_hours` (default `24h`), `anti_bot` (`bot_add` audit log), and `join_rate_max` within `join_rate_seconds` (default `5` joins in `10s`), plus `Joingate` auto-assigns `unverified_role_id`.
- **Gaps & Risks:**
  - **Account-age false-positive risk:** Currently, if `event_punishments["account_age"]` is set to `kick`/`ban`, new legitimate accounts are immediately punished on a single signal (`account_age < threshold`) and `return` early before join-rate tracking. Account age should feed a **risk score** (combining join burst, username patterns, missing avatar, invite spike) rather than acting as a sole ban trigger.
  - **No automatic raid lockdown or auto-expiry:** Exceeding `join_rate_max` only punishes the triggering member(s) and does **not** automatically enable server lockdown / elevated verification / auto-unlock timer.
  - **No suspicious username or coordinated account clustering** detection.

---

## 6. Anti-Spam Assessment

- **What works:**
  - `AutoModService.on_message` implements a fast pipeline: phishing URLs (immediate 1h timeout), bad words, custom rules (`regex`/`word`/`domain`), Discord invites (respecting guild `vanity_url_code` + `invite_whitelist`), external links, caps %, emoji count, mass mentions, flood rate (`>5` msgs in `5 * flood_interval_seconds`), Zalgo combining chars, and a **24h rolling escalation ladder** via `automod_violations`.
- **Gaps & Risks:**
  - **No `on_message_edit` listener:** Attackers can post a clean message and edit in a phishing link, invite, or mass mention to bypass `AutoModService` completely.
  - **Missing spam vectors:** No repeated/duplicate message hash detection (same text across channels), no attachment spam / dangerous extension alerts (`.exe`, `.scr`, `.bat`, `.ps1`, `.vbs`), no sticker spam, and no reaction spam.
  - **Single exemption tier:** `_is_exempt` treats all `administrator` members and `exempt_roles` as fully exempt, with no graduated thresholds (new members vs. regular vs. trusted).
  - **No Discord Native AutoMod API sync:** Doesn't mirror/manage native Discord AutoMod rules (`guild.create_automod_rule`).

---

## 7. Permission and Role Security Assessment

- **Current state:**
  - `Security._execute_securityaudit` (`bot/cogs/security/cog.py`) inspects bot permissions and role hierarchy.
  - `SecurityService.on_guild_role_update` and `on_member_update` detect dangerous permission grants (`DANGEROUS_PERMISSIONS`).
  - `Moderation._check_hierarchy` blocks moderators from acting on equal/higher roles or owners.
- **Confirmed Risks:**
  - **Default `Administrator (8)` invite:** `bot/utils/permissions.py` → `get_krovex_invite_permissions()` returns `discord.Permissions(administrator=True)`.
  - **Universal Bot Owner Bypass:** `bot/core/bot.py` → `_apply_bot_owner_universal_bypass()` monkey-patches `commands.Command.can_run`, `app_commands.Command._check_can_run`, and `ContextMenu._check_can_run` so `config.owner_ids` bypass all permission/check predicates globally.
  - **Missing `@everyone` / channel overwrite guard:** `on_guild_channel_update` is not monitored for exposing private channels or granting `@everyone` `mention_everyone` / `manage_webhooks` / `administrator`-adjacent perms.

---

## 8. Phishing and Impersonation Assessment

- **Phishing (`ThreatIntelligenceService`):**
  - Strong foundation: curated list, async GitHub phishing domain feed, trusted official allowlist, Discord/Steam typosquatting regexes, and Nitro TLD matching.
  - **Gaps:** No **punycode (`xn--`) / Unicode confusable** normalization (`а` Cyrillic vs `a` Latin), no suspicious URL shortener flagging (`bit.ly`, `tinyurl.com`, `t.co`, etc. when combined with scam keywords), and no dangerous attachment filename checks.
- **Impersonation:**
  - **Missing:** No detection for members copying server owner/staff display names, usernames, or lookalike Unicode variants, and no fake support/webhook impersonation alerts.

---

## 9. Logging and Evidence Assessment

- **What works:**
  - `Logging` (`bot/cogs/logging/cog.py`) + `LoggingService` (`bot/services/logging_service.py`) support per-category channels, ignored channels/roles, keyword filters, and granular event toggles (`logging_settings`, `logging_event_toggles`, `logging_filters`, `audit_event_logs`).
  - `security_incidents` stores `id`, `guild_id`, `actor_id`, `action_type`, `details`, `punishment`, `timestamp`.
- **Gaps & Risks:**
  - **Duplicate incident tables:** Both `security_logs` (L250) and `security_incidents` (L510) exist in `sqlite_manager.py`.
  - **Incomplete incident schema:** `security_incidents` lacks `target_id`, `severity`, `evidence_ref`, `execution_result`, `recovery_status`, and configurable retention/pruning.

---

## 10. Vault and Recovery Assessment

- **What works:**
  - `VaultCog` (`bot/cogs/vault/cog.py`) + `VaultDisasterRestorer` (`bot/services/vault_restorer.py`) provide Fernet AES-128-CBC + HMAC-SHA256 encryption, SHA-256 integrity checks, multi-channel Discord backup storage, fail-closed preflight recovery (`execute_preflight_recovery`), and daily integrity drills.
  - Local `.vault_key` handling + `VAULT_ENCRYPTION_KEY` env var support (`VaultKeyConflictError` prevents silent key mismatch).
- **Gaps:**
  - Vault backs up the **SQLite database file**, not **Discord guild configuration snapshots** (roles, permissions, channel hierarchy, overwrites) needed for anti-nuke rollback.
  - No recovery preview diff or confirmation gate for live Discord guild restoration.

---

## 11. Discord API Permission & Intent Assessment

- **Intents (`bot/core/bot.py` L215–220):**
  - `discord.Intents.default()` + `members = True` (privileged), `message_content = True` (privileged), `voice_states = True`, `guilds = True`.
  - `default()` already includes `guilds`, `bans`/`moderation`, `emojis`, `integrations`, `webhooks`, `invites`, `voice_states`, `guild_messages`, `guild_reactions`.
  - **Note:** `members` and `message_content` are both required by `Joingate`/`SecurityService` and `AutoModService`, and must remain enabled in the Discord Developer Portal.
- **OAuth2 Invite Permissions (`bot/utils/permissions.py` L74–80):**
  - Currently requests `Administrator (8)` by default instead of granular least-privilege permissions (`view_channel`, `send_messages`, `read_message_history`, `manage_messages`, `moderate_members`, `kick_members`, `ban_members`, `manage_roles`, `manage_channels`, `view_audit_log`, `manage_webhooks`).
- **Rate-Limit & Error Handling:**
  - `SecurityService._apply_punishment` catches `discord.Forbidden` and generic `Exception`, but does not implement explicit `429` retry/backoff or structured execution result reporting back to the incident log.

---

## 12. Architecture and Isolation Assessment

- **Positive:** Security (`SecurityService`), AutoMod (`AutoModService`), Moderation (`Moderation`), Logging (`LoggingService`), and Vault (`VaultCog`) are already decoupled from `Music` V2, `Fun`, `Economy`, and `Welcome` cogs. A failure in `Music` will not stop `SecurityService`.
- **Weakness:**
  - `SecurityService._action_log` and `AutoModService._flood_tracker` are unbounded in-memory dicts per guild/user (pruned only on new events for that key, never swept globally if a guild goes idle or a raid hits thousands of unique user IDs).
  - `SecurityService` and `Security` cog share `security_settings` JSON blobs alongside `trusted_users` table; `AutoModService` queries `automod_settings` and `automod_rules` directly via `self.bot.db` on every message without an in-memory TTL cache.

---

## 13. Performance Assessment

- **Identified Bottlenecks:**
  1. **Per-message SQLite queries in `AutoModService.on_message`:** Runs `SELECT * FROM automod_settings` and `SELECT * FROM automod_rules` on **every single message** in every enabled guild. Under a raid/spam flood, this creates heavy SQLite read contention. Needs a short-lived per-guild TTL cache invalidated on settings/rule updates.
  2. **Audit-log API calls in `SecurityService`:** Every `on_member_remove`, `on_member_ban`, `on_guild_channel_*`, etc. issues `guild.audit_logs(...)`. Caching/throttling and skipping `on_member_remove` when `anti_nuke` is disabled for the guild avoids wasted API calls.
  3. **Unbounded `_flood_tracker` / `_action_log`:** Needs periodic TTL cleanup for stale guild/user keys.

---

## 14. Security Test Coverage

- **Existing tests executed (`pytest`):**
  - `tests/test_security_cog.py`, `tests/test_security_whitelist_immunity.py`, `tests/test_threat_intel.py`: **26 passed** (covering whitelist/role-whitelist precedence, guild isolation, sovereign/bot owner immunity, `log_only` safe default, audit-log correlation, role/member escalation, channel/role creation, guild updates, and threat URL matching).
  - `tests/test_vault_cog.py`, `tests/test_vault_key_protection.py`, `tests/test_vault_recovery.py`: **56 passed, 2 failed** (`test_vault_key_generation` and `test_missing_key_fails_closed_when_remote_backups_exist` fail locally because `.env` defines `VAULT_ENCRYPTION_KEY`, affecting env-isolation assumptions in those two tests).
- **Untested areas:** Raid bursts with concurrent joins, `429`/`403` partial failures, `AutoModService` escalation ladder under concurrency, `/lockdown` + `/unlockdown` permission restoration, and `on_message_edit` bypasses.

---

## 15. Confirmed Vulnerabilities

1. **[P0] Unsafe `/security unlockdown` overwrites pre-existing channel locks** (`bot/cogs/security/cog.py` L918–922): Sets `overwrite.send_messages = None` on every text channel without saving prior overwrites, exposing previously read-only channels (`#rules`, `#announcements`).
2. **[P1] `AutoModService` blind to `on_message_edit`** (`bot/services/automod_service.py`): Edited messages bypass phishing, invite, mention, and bad-word filters.
3. **[P1] Single-signal `account_age` punishment path** (`bot/services/security_service.py` L468–482): If configured with a destructive action, punishes solely on account age and skips join-rate tracking.
4. **[P1] Least-privilege violation in default invite URL** (`bot/utils/permissions.py` L74–80): Grants `Administrator (8)` by default.

---

## 16. Potential Vulnerabilities Requiring Further Investigation

1. **Test isolation in Vault tests:** `test_vault_key_generation` and `test_missing_key_fails_closed_when_remote_backups_exist` failed when `VAULT_ENCRYPTION_KEY` was loaded into `os.environ` from `.env` — verify whether `monkeypatch.delenv("VAULT_ENCRYPTION_KEY", raising=False)` is missing in test fixtures.
2. **Quarantine role drift:** Verify whether `⚠️ Quarantined` permissions are applied when new channels are created after initial quarantine role creation.
3. **`_apply_bot_owner_universal_bypass` scope:** Audit all guild-destructive commands to ensure bot owners cannot unintentionally bypass guild-specific safety confirmations.

---

## 17. Missing Features

- **Anti-Nuke:** Staged response levels (0–4), per-guild incident deduplication lock, `on_guild_channel_update` (`@everyone` exposure check), quarantine-role enforcement on new channels, and Discord guild structure backup/restore.
- **Anti-Raid:** Composite risk scoring (account age + avatar + username pattern + join burst), automatic raid lockdown with auto-expiry & safe recovery.
- **Anti-Spam / Phishing:** `on_message_edit` scanning, duplicate/cross-channel spam hash, attachment/sticker spam & dangerous extension alerts, Unicode confusable/punycode normalization, URL shortener heuristics, and native Discord AutoMod sync.
- **Anti-Impersonation & Voice Security:** Staff/owner lookalike detection and mass voice-join disruption protection.
- **Moderation:** `/softban`, `/case`, `/modhistory`, `/modstats`, timed-ban auto-expiry, and structured evidence references.
- **Dashboard:** Security overview, anti-nuke/anti-raid/anti-spam settings, incident viewer, permission diagnostics, and Vault recovery controls in Cyber Void (`#8B5CF6`, `#22D3EE`, `#22C55E`, `#EF4444`).

---

## 18. Duplicate Systems

1. **Incident/Log Tables:** `security_logs` (L250) and `security_incidents` (L510) in `bot/database/sqlite_manager.py` overlap in purpose; consolidate on `security_incidents` with full metadata columns.
2. **Whitelist Storage:** `security_settings.whitelist_users` (JSON column) vs. `trusted_users` table (`bot/database/sqlite_manager.py` L245 & L501) — both must stay synchronized.
3. **Channel Permission Backups:** `vc_channel_permission_backups` exists for `ownervc`, while `Security._execute_lockdown` lacks a channel overwrite backup table/store.

---

## 19. Priorities (P0 / P1 / P2 / P3)

- **P0 (Critical):** Safe `/lockdown` + `/unlockdown` overwrite backup/restore; per-guild async incident lock; `on_guild_channel_update` `@everyone` guard; quarantine-role enforcement on new channels; security settings/rules TTL cache; Vault test env isolation fix.
- **P1 (High):** Anti-nuke response levels (0–4); `on_message_edit` AutoMod hook; composite anti-raid risk scoring + auto-lockdown/auto-expiry; Unicode confusable & dangerous attachment checks; duplicate-message spam; enriched `security_incidents` schema.
- **P2 (Important):** Least-privilege OAuth2 invite permissions + `/security audit` risk report; anti-impersonation; `/softban`, `/case`, `/modhistory`, `/modstats`, tempban expiry; guild structure snapshot/restore in Vault; Security Dashboard endpoints & UI.
- **P3 (Enhancement):** Discord native AutoMod sync, voice-join raid protection, URL shortener expansion, incident analytics.

---

## 20. Recommended 8-Phase Implementation Roadmap

| Phase | Focus | Reuse | New / Modified | DB Changes | Dependencies | Commands / UI | Tests | Risks & Rollback |
|---|---|---|---|---|---|---|---|---|
| **1** | **Security Foundation & Permission Engine** | `SecurityService`, `permissions.py`, `sqlite_manager.py` | TTL cache in `AutoModService` & `SecurityRepository`, least-priv `get_krovex_invite_permissions()`, expanded `/security audit`, per-guild asyncio locks | Add `lockdown_channel_backups` table; enrich `security_incidents` (`target_id`, `severity`, `evidence_ref`, `execution_result`, `recovery_status`) | None | `/security audit` enhancements | Cache invalidation, permission matrix, lock concurrency, Vault env-isolation test fix | Risk: cache staleness → Rollback: bypass cache flag |
| **2** | **Anti-Nuke & Incident Detection** | `SecurityService` | Response Levels 0–4 engine, `on_guild_channel_update`, quarantine sync on `on_guild_channel_create` | `response_level` column on `security_settings` | Phase 1 | `/security level <0-4>` | Simulated channel/role/perm nuke bursts, delayed audit logs, 403/429 handling | Risk: false containment → Rollback: default Level 1 (Alert) |
| **3** | **Anti-Raid & Verification** | `SecurityService.on_member_join`, `Joingate`, `Security._execute_lockdown` | Composite join risk scorer, auto-lockdown + expiry task, safe overwrite-restoring `/unlockdown` | `lockdown_state` & `auto_unlock_at` in `security_settings` | Phase 1 | `/lockdown [level] [duration]` | 20+ concurrent join burst, pre-locked channel preservation on unlock | Risk: locking legitimate spikes → Rollback: `/unlockdown` + disable auto-lockdown |
| **4** | **Anti-Spam & Phishing Protection** | `AutoModService`, `ThreatIntelligenceService` | `on_message_edit`, duplicate hash tracker, attachment/sticker spam, punycode/confusable normalizer | None (uses `automod_violations`) | Phase 1 | `/automod filterattachments`, `/automod filterduplicates` | Edit-bypass, homoglyph URLs, attachment spam, concurrent flood | Risk: false positives on edits → Rollback: toggle new filters off |
| **5** | **Moderation & Case Management** | `Moderation`, `ModerationAppeals`, `moderation_logs` | `/softban`, `/case`, `/modhistory`, `/modstats`, timed-ban expiry loop, evidence URLs | Add `case_id`, `expires_at`, `evidence_url`, `reversed_by` to `moderation_logs` | Phase 1 | `/softban`, `/case`, `/modhistory`, `/modstats` | Case CRUD, tempban expiry, hierarchy checks | Risk: schema migration → Rollback: `ALTER TABLE` additive columns only |
| **6** | **Vault Recovery Integration** | `VaultCog`, `VaultDisasterRestorer` | Guild structure snapshotter (roles, overwrites, channels) encrypted with Vault key + preview diff | `guild_structure_snapshots` metadata | Phase 1, 2 | `/vault snapshot`, `/vault restore-guild` (owner-confirmed) | Snapshot round-trip, tampered payload rejection, preview diff | Risk: overwriting live perms → Rollback: confirmation gate + dry-run preview |
| **7** | **Security Dashboard** | `bot/dashboard/router.py`, `server.py`, `oauth.py` | Security overview, anti-nuke/raid/spam config, incident/case/audit viewers, Cyber Void UI (`#8B5CF6`, `#22D3EE`, `#22C55E`, `#EF4444`) | None | Phases 1–6 | Web dashboard routes `/dashboard/security/*` | OAuth guild-isolation tests (cross-guild access denied) | Risk: CSRF/cross-guild leak → Rollback: disable security routes |
| **8** | **Full Security Regression & Attack Simulation** | `tests/test_security_*.py`, `tests/test_vault_*.py` | Dedicated attack simulation & chaos suite (403, 429, DB outage, restart mid-incident) | None | Phases 1–7 | None | Full regression gate: 100% security pass, 0 bypasses, 0 cross-guild leaks | Risk: flaky async timing → Rollback: deterministic mocked clocks |

---

## 21. Exact Files Likely to Change (In Future Phases)

- `bot/services/security_service.py`
- `bot/cogs/security/cog.py`, `bot/cogs/security/panel.py`, `bot/cogs/security/joingate.py`
- `bot/services/automod_service.py`, `bot/cogs/automod/cog.py`
- `bot/services/threat_intelligence.py`
- `bot/cogs/moderation/cog.py`, `bot/cogs/moderation/appeals.py`
- `bot/database/sqlite_manager.py`, `bot/database/repositories/sqlite_repos.py`
- `bot/utils/permissions.py`
- `bot/cogs/vault/cog.py`, `bot/services/vault_restorer.py`
- `bot/dashboard/router.py`, `bot/dashboard/panels.py`, `bot/dashboard/server.py`
- `tests/test_security_cog.py`, `tests/test_security_whitelist_immunity.py`, `tests/test_vault_cog.py`, `tests/test_vault_recovery.py`

---

## 22. Regression Risks

- **Lockdown overwrite changes** could affect existing guilds using `/lockdown` if migration of `lockdown_channel_backups` isn't additive.
- **AutoMod caching** could serve stale rules for a few seconds if rule-edit commands don't explicitly invalidate the guild cache.
- **Least-privilege invite changes** only affect newly invited servers; existing guilds keep their granted permissions until re-invited.
- **Additive SQLite columns** must use `ALTER TABLE ... ADD COLUMN` safely inside `_run_migrations()` so existing Vault backups restore cleanly.

---

## 23. Rollback Plan

1. Every phase uses **additive SQLite migrations** (`CREATE TABLE IF NOT EXISTS`, `ALTER TABLE ADD COLUMN` with defaults) so rolling back code to a previous commit remains compatible with the database.
2. High-impact protections (Response Levels 2–4, auto-lockdown, `on_message_edit`, attachment filters) default to **safe/alert-only or explicit opt-in** per guild.
3. Git branch isolation per phase (e.g., `feat/security-phase-1` … `feat/security-phase-8`) with full `pytest` verification before merging.
