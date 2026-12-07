# KROVEX Security — Implementation Roadmap & Release Gates (V3)

## Status of Completed Foundation (`main` @ `61dcd91`)
- **Completed & Pushed:** P0 (verified audit-log correlation, Response Levels `0–4`, safe `/lockdown` + `/unlockdown` overwrite backup/restore, `on_message_edit` AutoMod, TTL cache, least-privilege invite permissions), P1 (composite join risk scoring, 15m auto-lockdown expiry, Unicode homoglyph/punycode & shortener phishing, dangerous attachments/duplicate spam, enriched `security_incidents`), P2 (`/softban`, `/case`, `/modhistory`, `/modstats`, anti-impersonation lookalike detection, `guild_structure_snapshots` + `!vault snapshot/diff`, `DashboardAPI.get_security_dashboard_data`), P3 (voice-hopping disruption, attack simulation chaos tests, Vault test env isolation).

## Remaining Staged Roadmap

| Phase | Scope | Files Reused / Modified | Rollback Procedure | Acceptance Criteria |
|---|---|---|---|---|
| **A (Next)** | Quarantine Anti-Bypass + Stale Tracker Memory Sweep + Owner-Bypass Audit Logging | `bot/services/security_service.py`, `bot/services/automod_service.py`, `bot/core/bot.py` | Revert single commit; additive only | Quarantined member role removal re-applied unless whitelisted; stale tracker keys pruned |
| **B** | Incident Lifecycle (`/security incident view|ack|close`) & Timed-Ban (`/tempban`) Expiry Loop | `bot/cogs/security/cog.py`, `bot/cogs/moderation/cog.py`, `bot/database/sqlite_manager.py` | Disable expiry loop; additive DB columns | Tempban survives restart and auto-unbans cleanly; incidents transition `open -> ack -> closed` |
| **C** | Discord Native AutoMod Sync + Per-Guild Phishing Allowlist | `bot/cogs/automod/cog.py`, `bot/services/threat_intelligence.py` | Toggle sync off per guild | Native rules mirror custom word/mention filters without duplicate timeouts |
| **D** | Security Dashboard Web UI (Cyber Void `#8B5CF6`, `#22D3EE`, `#22C55E`, `#EF4444`) | `bot/dashboard/panels.py`, `bot/dashboard/server.py`, `bot/dashboard/router.py` | Disable `/dashboard/security/*` routes | OAuth2 + CSRF enforced; cross-guild access returns 403 |
| **E** | Pre-Existing Non-Security Test Cleanup & Final Release Gate | `tests/test_phase_06..10`, `tests/test_slash_*`, `tests/test_unified_context_reply.py` | N/A | 100% security, isolation, recovery, and regression tests passing |

## Mandatory Release Gates
- All P0/P1 security & authorization tests passing (**currently 43/43 + 111/111 security/vault passing**).
- Cross-guild isolation verified for all SQLite queries and `DashboardAPI` endpoints.
- No unbounded background tasks or unmasked secrets in logs.
- Explicit owner approval before production promotion.
