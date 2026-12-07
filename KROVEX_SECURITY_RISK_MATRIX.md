# KROVEX Security — Threat Model & Risk Matrix

## Risk Matrix

| Threat | Likelihood | Impact | Existing Protection (`61dcd91`) | Risk Level | Recommendation |
|---|---|---|---|---|---|
| Compromised Admin / Rogue Mod Mass-Delete | Medium | Critical | `_resolve_audit_actor`, Response Levels 0–4, per-guild lock, `quarantine` | **Low–Medium** | Add quarantine-bypass re-application (`on_member_update` role removal guard) |
| Unsafe Lockdown Overwrite Loss | Low | High | Fixed via `lockdown_channel_backups` + `safe_unlockdown_guild` | **Low** | Keep regression tests in CI |
| Coordinated Bot/Alt Raid Burst | High | High | Composite risk score (0–100), auto-lockdown + 15m expiry, Joingate | **Medium** | Add invite-code spike correlation & raid-mode verification gate |
| Phishing / Unicode Homoglyph / Shortened Scam URLs | High | High | `ThreatIntelligenceService` homoglyph/punycode + shortener context + `on_message_edit` | **Low–Medium** | Add configurable per-guild domain allowlist command |
| Unbounded In-Memory Flood/Action Trackers | Medium | Medium | Window pruning on active keys (`_prune_window`) | **Medium** | Add periodic sweep of stale guild/user keys (>1h idle) |
| Cross-Guild Data Leakage | Low | Critical | Guild-scoped SQLite `WHERE guild_id = ?` + `DashboardAPI.get_security_dashboard_data` | **Low** | Add dedicated cross-guild authorization integration tests |
| Universal Bot Owner Bypass Misuse | Low | High | `_apply_bot_owner_universal_bypass` (`bot.config.owner_ids`) | **Medium** | Log all owner-bypassed privileged command executions to audit log |
| Missing Web Security Dashboard Auth | Medium | High | `DashboardAPI.verify_oauth_user` / `verify_guild_permission` exist; HTML routes missing | **Medium** | Implement Cyber Void web UI with CSRF + execution-time OAuth checks |
| Backup Tampering / Key Exposure | Low | Critical | Fernet + SHA-256 verification, fail-closed `VaultDisasterRestorer` | **Low** | Never log keys; keep env-isolated Vault tests |
| Discord API 429 / 403 / Partial Objects | High | Medium | `discord.Forbidden` & exception catches in `_apply_punishment` | **Medium** | Add bounded exponential backoff + structured `execution_result` recording |
