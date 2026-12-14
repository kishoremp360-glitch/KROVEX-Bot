# KROVEX — Current State Architecture Audit (Phase 0)

**Branch:** `feature/krovex-all-in-one-expansion` (branched from `main` at `b371814a0a787e91436864c87e2f8ab4312d8614`)  
**Runtime:** Python 3.14 / `discord.py` / `aiohttp` / SQLite (`WAL` mode)  
**Hosting:** Render (`render.yaml` → `krovex-bot`, `python main.py`)  
**Baseline Syntax Check:** `python -m compileall -q bot` exited `0`.

---

## 1. Existing Module Inventory

### Core (`bot/core/`)
- `bot.py` (`DeathBot`): Central bot lifecycle, extension auto-discovery (`bot/cogs/**/*.py`), repository initialization, `LoggingService` & `BotRoleService` loading, global error handler wiring, `DashboardServer` startup, `VaultCog` pre-shutdown backup hook.
- `checks.py`, `context.py` (`UnifiedContext`), `error_handler.py` (`GlobalErrorHandler` → dispatches `bot_error` to `krovex_audit_event`), `event_handler.py`.

### Cogs (`bot/cogs/`)
- **Admin & Setup:** `admin/cog.py`, `admin/owner_panel.py`, `admin/setup_wizard.py` (`/setup` group: `auto`, `server`, `roles`, `logging`, `welcome`, `goodbye`, `reactionroles`, `rollback`, plus `,autosetup` / `,setuproles` and `on_guild_join`).
- **Security & Moderation:** `security/cog.py`, `security/joingate.py`, `security/panel.py`, `security/_joingate_views.py`, `automod/cog.py`, `moderation/cog.py`, `moderation/appeals.py`.
- **Logging & Vault:** `logging/cog.py` (`/logs` group: `channel`, `logstatus` + `test_channel`, `autolog` interactive category picker, `delete`, `reset`, `disable`, `enable`, `logtoggle`, `logignorechannel`, `logignorerole`, `logfilter`, `loghistory`), `vault/cog.py`.
- **AI (SOUL):** `soul/cog.py` (`/soul` group + standalone `/ask`, `/rewrite`, `/summarize`).
- **Music V2:** `music/cog.py` (uses `bot/services/music/{backend, lavalink_manager, lyrics, player, resolver, source, spotify_client, views}.py`).
- **Voice & OwnerVC:** `voice/cog.py`, `ownervc/{cog, dashboard, voice_centre, bulk_engine, staff_panel, temp_actions}.py`.
- **Community & Utility:** `leveling/{cog, card}.py` (includes auto-promotion milestones Level 5 `✨ Member`, Level 15 `💜 Regular`), `economy/{cog, views}.py`, `shop/{cog, views}.py`, `giveaways/cog.py`, `tickets/{cog, transcript, views}.py`, `reactionroles/cog.py`, `starboard/cog.py`, `booster/cog.py`, `welcome/cog.py`, `mimic/cog.py`, `utility/{cog, help, suggestions, system}.py`.
- **Fun & Social:** `fun/{cog, ratings, _ratings_data}.py`, `social/{cog, interactions, _anime_data}.py`, `minigames/{cog, views}.py`.

### Services (`bot/services/`)
- `ai/{base_provider, gemini_provider, intent_resolver, personality, session_manager, soul_service, tools}.py` (`ToolRegistry` with permission/voice/owner/confirmation guards).
- `music/{backend, lavalink_manager, lyrics, player, resolver, source, spotify_client, views}.py`.
- `logging_manifest.py` (12 categories, 77 channels), `logging_setup.py`, `logging_service.py` (81 event routes + durable outbox + silent notification support).
- `role_setup_service.py` (20-role hierarchy, `AUTO_ROLE_SETUP=false` default, rollback), `bot_role_service.py`, `security_service.py`, `automod_service.py`, `threat_intelligence.py`, `dm_queue_service.py`, `mention_service.py`, `custom_command_service.py`, `vault_restorer.py`, `voice_service.py`, `welcome_service.py`, `music_service.py`.

---

## 2. Existing Command Inventory Summary
- **Root Slash Items:** `62` registered (`38` headroom below Discord's `100` root limit, verified by `tests/test_command_restructuring.py`).
- **Root Groups (`29`):** `admin`, `setup`, `automod`, `eco`, `rate`, `level`, `logs`, `game`, `mimic`, `music`, `playlist`, `vc`, `rr`, `security`, `shop`, `soul`, `interact`, `react`, `ticket`, `util`, `welcome`, `mentions`, `starboard`, `appeal`, `joingate`, `giveaway`, `social`, `booster`, `suggest`.
- **Standalone Root Slash Commands (`33`):** Music playback (`play`, `pause`, `skip`, `stop`, `queue`), Utility (`ping`, `serverinfo`, `userinfo`, `avatar`, `help`), Control (`ownerpanel`, `vcpanel`, `governance`), Moderation (`ban`, `unban`, `kick`, `timeout`, `untimeout`, `warn`, `warnings`, `clearwarns`, `purge`, `lock`, `unlock`, `slowmode`, `softban`, `tempban`, `case`, `modhistory`, `modstats`), SOUL (`ask`, `rewrite`, `summarize`).

---

## 3. Database Schema & Repository Inventory
- **Engine:** `SQLiteDatabaseManager` (`bot/database/sqlite_manager.py`, WAL mode, `foreign_keys=ON`, automated 30-min backups).
- **Repositories (`bot/database/repositories/`):** `sqlite_repos.py` + domain repos (`custom_command_repo`, `guild_repo`, `moderation_repo`, `music_repo`, `playlist_repo`, `soul_repo`, `user_repo`, `voice_repo`, `welcome_repo`, `command_usage_repo`).
- **Key Existing Tables Reusable for Expansion:**
  - `moderation_logs`, `warnings`, `moderation_appeal_settings`, `moderation_appeals`
  - `guild_structure_snapshots`, `lockdown_channel_backups`, `server_role_setup`
  - `logging_settings`, `logging_channel_destinations`, `logging_delivery_outbox`, `audit_logs`
  - `soul_sessions`, `soul_messages`, `soul_guild_settings`
  - `tickets`, `ticket_settings`, `suggestions`, `suggestion_settings`
  - `member_levels`, `level_rewards`, `server_economy`, `economy_transactions`, `user_marriages`, `reputation_logs`
  - `owner_dashboard_audit`

---

## 4. Background Task Inventory
| Module | Task / Loop | Purpose |
|---|---|---|
| `bot/cogs/giveaways/cog.py` | `@tasks.loop(seconds=15)` | Giveaway expiry & winner draw |
| `bot/cogs/leveling/cog.py` | `@tasks.loop(minutes=1.0)` (`voice_xp_loop`) | Voice XP progression |
| `bot/cogs/moderation/cog.py` | `_tempban_task` | Tempban expiration |
| `bot/cogs/music/cog.py` | `_lavalink_task` | Lavalink connection monitor |
| `bot/cogs/ownervc/temp_actions.py` | `_loop_task` | OwnerVC temporary action expiry |
| `bot/cogs/vault/cog.py` | `_startup_backup_task`, `@tasks.loop(hours=6)`, `@tasks.loop(hours=24)` | Encrypted Vault backups & retention |
| `bot/database/sqlite_manager.py` | `_backup_task` | 30-min SQLite local backup |
| `bot/services/automod_service.py` | `_feed_task` | Threat intelligence domain feed refresh |
| `bot/services/dm_queue_service.py` | `_worker_task` | Rate-limited DM delivery queue |
| `bot/services/logging_service.py` | `_outbox_task` | Durable audit log retry/dead-letter worker |
| `bot/services/security_service.py` | `_expiry_task` | Security quarantine / temp state expiry |
| `bot/services/voice_service.py` | `_rewards_task` | Voice rewards loop |
| `bot/services/music/player.py` | `_inactivity_task` | Music player inactivity disconnect |

---

## 5. Overlaps, Gaps, Security & Test Notes
1. **Overlaps Identified:**
   - `bot/services/bot_role_service.py` (KROVEX bot-authority roles) vs `bot/services/role_setup_service.py` (20-role community/staff hierarchy) — keep both separated by concern.
   - `bot/database/connection.py` exists alongside `bot/database/sqlite_manager.py` — new schemas must target `sqlite_manager.py` only.
   - Multiple `on_message` listeners (`leveling`, `soul`, `logging`, `automod`, `custom_commands`) — new Workflow/Automation Engine must hook into a single typed event bus rather than adding more `on_message` listeners.
   - Multiple expiry tasks (`moderation._tempban_task`, `security._expiry_task`, `ownervc._loop_task`) — avoid duplicating workers; register lifecycle hooks cleanly.
2. **Gaps for Target Architecture:**
   - No centralized typed `EventBus` or `ModuleRegistry` / `FeatureFlag` registry yet (currently using `bot.dispatch("krovex_audit_event", ...)`).
   - No centralized `Workflow` (Trigger → Condition → Action) automation engine.
   - No unified `/server` intelligence group (`blueprint`, `audit`, `diff`, `health`, `permissions`).
   - No `modmail`, `evidence` attachments, or `modcase` notes on `moderation_logs`.
   - SOUL lacks per-server `knowledge_base` retrieval and per-guild usage quotas.
   - Developer plugin registry / API status views are not yet exposed.
3. **Security & Testing:**
   - `bot/dashboard/server.py` enforces OAuth2 PKCE, HMAC/Fernet state cookies, CSRF (`X-CSRF-Token`), guild owner/admin checks, and Liquid Glass UI.
   - `tests/` contains 92 test files; `.github/workflows/logging-regression.yml` runs focused logging tests + `python -m pytest -q`.
   -Note: Several tests (`test_phase_09`, `test_command_restructuring`) spawn bot/loop objects that leave non-daemon threads at process exit on Windows Python 3.14; focused suites exit cleanly.
