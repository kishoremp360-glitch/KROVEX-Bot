# KROVEX Security — Ranked Feature Recommendations

| Feature | Current Status | Priority | Security Value | Complexity | Dependencies | Recommendation |
|---|---|---|---|---|---|---|
| Quarantine Anti-Bypass Guard (`on_member_update` re-apply if quarantined user removes role without whitelisted actor) | Missing | **P1** | Prevents rogue admin/self-unquarantine during active incident | Low | `SecurityService` | **Build** |
| Periodic Stale Tracker Memory Sweep (`_action_log`, `_flood_tracker`, `_duplicate_tracker`) | Partial | **P1** | Prevents slow memory growth on large multi-guild bots | Low | `SecurityService`, `AutoModService` | **Improve** |
| Incident Lifecycle Commands (`/security incident view|ack|close`) | Partial | **P1** | Turns logged incidents into actionable staff workflows | Medium | `security_incidents`, `Security` cog | **Build** |
| Security Dashboard Web UI (Cyber Void `#8B5CF6`/`#22D3EE`) | Partial (`DashboardAPI` ready) | **P2** | Makes all security/anti-nuke/snapshot tools accessible to non-technical owners | High | `bot/dashboard/*` | **Build** |
| Timed-Ban (`/tempban`) & Scheduled Expiry Persistence | Missing | **P2** | Ensures temporary bans survive restarts cleanly | Medium | `moderation_logs.expires_at` | **Build** |
| Discord Native AutoMod API Sync | Missing | **P2** | Offloads baseline word/mention blocking to Discord edge | Medium | `discord.py` AutoMod API | **Build** |
| Per-Guild Phishing Domain Allowlist Command | Missing | **P2** | Eliminates false positives for community-specific domains | Low | `ThreatIntelligenceService` | **Build** |
| Automated Guild Structure Restore (Owner-Confirmed Execution from `guild_structure_snapshots`) | Partial (snapshot & diff exist) | **P2** | Restores deleted channels/roles after anti-nuke incident | High | `VaultCog`, `SecurityService` | **Build** |
| Security Health Score (`0–100`) & Config Advisor | Missing | **P3** | Guides server owners to fix weak thresholds/hierarchy | Low | `Security` cog | **Build** |
| ML-based Chat Toxicity Classifier | Missing | **N/A** | High CPU/RAM cost & false-positive risk without clear ROI | High | External ML | **Do Not Build** |
