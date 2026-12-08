# KROVEX Security — Render Hosting & Deployment Architecture

## 1. Topology Comparison: Combined vs. Separate Services

| Criterion | Combined (Single Render Service) | Separate Frontend (`krovex-web`) + Bot API (`krovex-bot`) *(Current)* |
|---|---|---|
| **Render Cost / Free Tier** | 1 Web Service (`$PORT`) | 2 Web Services (Bot+API on Account A, Next.js on Account B) |
| **UI Iteration Speed** | Bot restarts on every UI change | Frontend deploys independently without restarting Discord Gateway |
| **Cookie / CORS Complexity** | Same-origin (`SameSite=Lax`) | Cross-origin (`SameSite=None; Secure`, `ENVIRONMENT=production`, CORS allowlist) |
| **Failure Isolation** | UI build failure blocks bot | Bot/Security stays online even if frontend is redeploying |

**Assessment:** Both topologies are supported. Since KROVEX already runs `krovex-bot` (Python + SQLite + Vault DR) and `krovex-web` (`kishorerai390/krovex-web`, Next.js 15), the **Separate Services** topology is clean and isolates Discord Gateway uptime from UI deploys.

## 2. Production Architecture Diagram

```mermaid
flowchart LR
    USR["Server Owner Browser"] -->|HTTPS| WEB["krovex-web.onrender.com (Next.js 15)"]
    USR -->|OAuth2 / API + Cookies| API["krovex-bot.onrender.com ($PORT DashboardServer)"]
    WEB -->|NEXT_PUBLIC_API_URL| API
    API -->|OAuth2 Token Exchange| DISC["Discord API"]
    API -->|Guild-Isolated Queries| DB["SQLite WAL + Vault DR"]
    BOT["DeathBot Gateway + SecurityService"] --> DB
```

## 3. Production Requirements Checklist
- **Bot Service (`krovex-bot`):** `DASHBOARD_ENABLED=true`, `ENVIRONMENT=production`, `DISCORD_CLIENT_SECRET`, `DASHBOARD_REDIRECT_URI=https://krovex-bot.onrender.com/callback`, `DASHBOARD_FRONTEND_URL=https://krovex-web.onrender.com`.
- **Web Service (`krovex-web`):** `NEXT_PUBLIC_API_URL=https://krovex-bot.onrender.com`, `NEXT_PUBLIC_DISCORD_CLIENT_ID=1570428426974662718`.
- **Discord Developer Portal:** Redirect URI `https://krovex-bot.onrender.com/callback` saved by the Discord Team Owner.
- **Health Checks:** `krovex-bot` serves `GET /health` -> `200 {"status": "ok"}`; `krovex-web` serves `GET /` -> `200 OK`.
- **Database Persistence:** SQLite WAL on Render with encrypted Vault DR startup recovery (`VaultDisasterRestorer`).
