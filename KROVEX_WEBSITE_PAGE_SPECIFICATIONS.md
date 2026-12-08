# KROVEX Security — Page Specifications & Backend Mapping

> **Critical Authorization Note:** Per Phase 2 directive, dashboard access is **Discord Server Owner only** (`guild.owner == True`). Currently, `bot/dashboard/server.py` (`has_manage_guild_permission`) and `web/src/app/dashboard/page.tsx` allow `Manage Server` / `Administrator`; tightening both to strict `owner == True` (plus an explicit separate bot-owner policy if configured) is a mandatory **Phase 3** change.

---

## 1. Public Website Pages

| Route | Sections | Verified Capabilities Shown | API Dependency |
|---|---|---|---|
| `/` (Home) | Hero (`Add to Discord` + `Explore Features`), Live API Status, 5-Pillar Workflow, Verified Capability Highlights, FAQ, Footer | Only verified features from `KROVEX_SECURITY_CURRENT_STATE.md` | `GET /health` |
| `/features` | Anti-Nuke (`L0–L4`), Anti-Raid (Composite Risk + Auto-Lockdown), Anti-Spam (`on_message_edit`, duplicates, `.exe`), Anti-Phishing (Homoglyphs/Punycode), Quarantine Anti-Bypass, Incident Lifecycle, Server Integrity (`!vault snapshot/diff`), Recovery System | Planned items (e.g. Web Snapshot Restore UI) explicitly labeled **Planned** | Static + `/health` |
| `/docs` | Getting Started, Bot Setup, Security Configuration, Least-Privilege Permissions (`1374690864374`, no `Administrator`), Troubleshooting, FAQ | Matches `bot/utils/permissions.py` & `lavalink/README.md` | Static |
| `/support` | Support Server Invite, Bug Reporting Guide, Feature Requests, Contact Info | N/A | Static |

---

## 2. Private Owner-Only Dashboard Pages

| Route | Purpose | Existing Backend Mapping | Planned Phase 3 Backend Needed |
|---|---|---|---|
| `/login` / Auth Error | Discord OAuth2 sign-in, logout, `401` / `403` Owner-Only access denied screen | `GET /login`, `GET /callback`, `POST /logout`, `GET /api/auth/me` | Separate explicit Bot-Owner policy (if enabled) |
| `/dashboard` | Owned-servers list (`guild.owner == True`), bot installation check, setup state | `GET /api/auth/guilds`, `GET /api/guilds/{id}/permissions` | Enforce `owner == True` in `server.py` & frontend filter |
| `/dashboard/[guildId]` (Overview) | Security status, active incidents, recent events, protection status, computed Health Score, quick actions | `GET /api/guilds/{id}/security` | `POST /api/guilds/{id}/security/lockdown` (with confirm modal) |
| `/dashboard/[guildId]/antinuke` | `anti_nuke` toggle, thresholds, `response_level` (`0–4`), trusted users/roles, log channel | `GET /api/guilds/{id}/security`, `POST /api/guilds/{id}/security/settings` | Threshold/whitelist CRUD endpoints |
| `/dashboard/[guildId]/antiraid` | Join rate (`join_rate_max`, `join_rate_seconds`), `account_age_threshold_hours`, Joingate verification, quarantine, `auto_lockdown_enabled` | `GET /api/guilds/{id}/security`, `POST /api/guilds/{id}/security/settings` | Joingate settings endpoint |
| `/dashboard/[guildId]/antispam` | Flood/mention/link/attachment filters, `phishing_allowlist`, sensitivity | `GET /api/guilds/{id}/security`, `POST /api/guilds/{id}/security/settings` | `POST /api/guilds/{id}/automod/settings` & allowlist CRUD |
| `/dashboard/[guildId]/incidents` | Incident table, severity filters (`critical`/`high`/`medium`), detail drawer, ack/close/evidence | `GET /api/guilds/{id}/security` (`incidents`) | `POST /api/guilds/{id}/incidents/{incId}/status` |
| `/dashboard/[guildId]/integrity` | Guild structure snapshots, history, difference preview, owner-confirmed restore | Snapshot/diff exist in `security_service.py` & `!vault snapshot/diff` | `GET/POST /api/guilds/{id}/snapshots` + `diff` |
| `/dashboard/[guildId]/activity` | Staff moderation cases (`moderation_logs`), permission escalations, audit events | `GET /api/guilds/{id}/security` (`moderation_cases`, `incidents`) | Audit event pagination endpoint |
| `/dashboard/[guildId]/settings` | Security log channel, notification settings, role/channel exemptions, preferences | `GET /api/guilds/{id}/security` | Log channel & exemption CRUD endpoint |
