# KROVEX Security — User Flows (Mermaid)

## 1. Owner-Only Authentication & Server Access Flow

```mermaid
flowchart TD
    U["User visits krovex-web"] --> L["Clicks Login with Discord"]
    L --> OAUTH["GET krovex-bot.onrender.com/login -> Discord OAuth2"]
    OAUTH --> CB["GET /callback -> Sets HttpOnly SameSite=None Session Cookie"]
    CB --> DASH["Redirect to /dashboard"]
    DASH --> ME["GET /api/auth/me + /api/auth/guilds"]
    ME --> OWN{"guild.owner == true?"}
    OWN -- No --> DENY["403 Owner-Only Access Denied Screen"]
    OWN -- Yes --> INST{"KROVEX Installed?"}
    INST -- No --> INV["Show Invite KROVEX CTA (Least-Privilege)"]
    INST -- Yes --> CON["Open /dashboard/[guildId] Security Console"]
```

## 2. Destructive Security Action Flow (e.g. Level 4 / Lockdown / Restore)

```mermaid
flowchart LR
    ACT["Owner clicks Level 4 / Lockdown / Restore"] --> MOD["ConfirmDestructiveModal"]
    MOD -- Cancel --> ABORT["No API Call"]
    MOD -- Confirm --> API["POST /api/guilds/{id}/... + X-CSRF-Token"]
    API --> AUTH{"Session Valid AND guild.owner == true?"}
    AUTH -- No --> ERR403["403 Forbidden Banner"]
    AUTH -- Yes --> EXEC["Apply in SQLite / Discord + Refresh Telemetry"]
```
