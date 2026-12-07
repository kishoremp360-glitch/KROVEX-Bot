# KROVEX Security — Competitor Benchmark Comparison

Benchmarking KROVEX (`main` @ `61dcd91`) against publicly documented capabilities of **Wick**, **Dyno**, **Carl-bot**, **Sapphire**, and **Beemo**.

| Capability | Wick | Beemo | Sapphire | Carl-bot / Dyno | KROVEX (Current `61dcd91`) |
|---|---|---|---|---|---|
| **Anti-Nuke (Channels/Roles/Bans/Kicks/Webhooks/Perms)** | Dual minute/hour limits + Quarantine + anti-bypass | Focuses on anti-raid | No dedicated anti-nuke | Basic logging / manual lock | **Strong:** Verified audit-log correlation, Response Levels 0–4, role/member perm escalation, `@everyone` channel guard, bot self-immunity |
| **Anti-Raid & Join Protection** | Joingate filters + Heat Panic Mode + Verification | Silent background userbot wave detection & mass-ban | Basic join controls | Basic / manual lock | **Strong:** Composite 0–100 join risk score, Joingate quarantine, auto-lockdown with 15m auto-expiry & overwrite backup |
| **Discord Native AutoMod Integration** | Partial | No | **Best-in-class** native AutoMod preset & rule manager + action layering | Partial | **Missing** (uses local `AutoModService` only) |
| **Anti-Phishing & Homoglyphs** | Link/scam filters | No | Link filters | Invite/domain filters | **Strong:** Curated + live feed + Discord/Steam typosquatting + Unicode homoglyph/punycode + shortened URL context |
| **Message Edit Bypass Protection** | Yes | No | Yes (native) | Yes | **Implemented** (`AutoModService.on_message_edit`) |
| **Moderation & Case System** | Mod commands + logs | Basic (Max tier) | Strikes + logs | **Strong** cases, timed punishments, logs | **Strong:** `/ban`, `/kick`, `/timeout`, `/warn`, `/softban`, `/case`, `/modhistory`, `/modstats`, `/appeal` |
| **Encrypted DB & Structure Snapshots** | Cloud dashboard backups | Cloud | Cloud | Cloud | **Unique Advantage:** Fernet-encrypted Vault DR + SHA-256 `guild_structure_snapshots` + diff preview |
| **All-in-One Integration (Music V2 + AI + Utility)** | Security-focused only | Security-focused only | Multi-purpose (no music) | Multi-purpose (no music) | **Unique Advantage:** Full all-in-one (Security + Music V2 + Lavalink + Vault + Economy/Tickets/Social) |

## Key Takeaways
1. **Where KROVEX already matches or beats competitors:** Encrypted Vault disaster recovery, Cyber Void all-in-one architecture, composite join risk scoring, and safe overwrite-preserving `/lockdown` + `/unlockdown`.
2. **Where competitors still lead:**
   - **Sapphire:** Native Discord AutoMod API integration.
   - **Wick:** Web dashboard UI for non-technical server owners and anti-quarantine-bypass re-application.
   - **Carl-bot / Dyno:** Web dashboard moderation/case browser and scheduled tempban expiry.
