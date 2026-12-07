# KROVEX Security — Architecture Proposal (V3)

## 1. Design Principles
- **Strict Engine Isolation:** `SecurityService`, `AutoModService`, `Moderation`, and `VaultCog` operate independently from `Music V2`, `Economy`, `Fun`, and `Soul`. A failure in YouTube/Lavalink resolution never interrupts anti-nuke or anti-raid enforcement.
- **Per-Guild Concurrency & SQLite WAL:** Every guild security burst is serialized via `SecurityService._get_guild_lock(guild_id)` and persisted with parameterized `aiosqlite` queries (`WHERE guild_id = ?`).
- **Least Privilege & Fail-Closed Authorization:** Every command, button, and dashboard route validates guild ownership, role hierarchy, or OAuth2 guild permissions at execution time.

## 2. Event & Incident Flow

```mermaid
flowchart LR
    GW["Discord Gateway Event"] --> COL["SecurityService / AutoModService"]
    COL --> COR["_resolve_audit_actor (target_id + recency)"]
    COR --> IMM{"Owner / Bot / Whitelist?"}
    IMM -- Yes --> SKIP["Skip Containment"]
    IMM -- No --> POL["Response Level Policy (0..4) & Risk Score"]
    POL --> ACT["_apply_punishment / safe_lockdown_guild"]
    ACT --> LOG["security_incidents + Security Log Channel"]
    LOG --> DASH["DashboardAPI + Vault Snapshots"]
```

## 3. Core Services & Responsibilities
- **Security Core (`bot/services/security_service.py`):** Audit-log correlation, sliding-window tracking, Response Levels `0–4`, per-guild locks, `safe_lockdown_guild` / `safe_unlockdown_guild`, `compute_join_risk_score`, anti-impersonation, voice disruption, and guild structure snapshot/diff.
- **AutoMod & Threat Intel (`bot/services/automod_service.py`, `bot/services/threat_intelligence.py`):** TTL-cached per-guild rules, `on_message` + `on_message_edit`, homoglyph/punycode phishing scanner, dangerous attachments, sticker/duplicate spam, and 24h escalation ladder.
- **Moderation (`bot/cogs/moderation/cog.py`, `appeals.py`):** Hierarchy-checked sanctions, `/softban`, `/case`, `/modhistory`, `/modstats`, and interactive appeals.
- **Vault DR (`bot/cogs/vault/cog.py`, `bot/services/vault_restorer.py`):** Fernet-encrypted DB backups, fail-closed startup gate, and `!vault snapshot` / `!vault diff` structure recovery previews.
- **Dashboard (`bot/dashboard/router.py`):** `DashboardAPI.get_security_dashboard_data(guild_id)` with Cyber Void theme (`#8B5CF6`, `#22D3EE`, `#22C55E`, `#EF4444`).
