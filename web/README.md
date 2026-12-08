# KROVEX Web Dashboard (Next.js)

Cyber Void frontend for the KROVEX Discord Security & All-in-One Bot, backed by KROVEX's Render REST/OAuth2 API (`https://krovex-bot.onrender.com`).

## Local Development

```bash
cd web
cp .env.example .env.local
npm install
npm run dev
```

## Option A — Deploy on Another Render Account (Recommended)

1. In your second **Render** account, click **New + → Web Service** and connect `kishoremp360-glitch/KROVEX-Bot` (or `kishorerai390/krovex`).
2. Configure the service:
   - **Name:** `krovex-web`
   - **Root Directory:** `web`
   - **Runtime:** `Node`
   - **Build Command:** `npm install && npm run build`
   - **Start Command:** `npm run start`
3. Add **Environment Variables**:
   - `NEXT_PUBLIC_API_URL` = `https://krovex-bot.onrender.com`
   - `NEXT_PUBLIC_DISCORD_CLIENT_ID` = `1570428426974662718`
4. Click **Create Web Service**. Once live (e.g., `https://krovex-web.onrender.com`):
   - On your **bot Render account (`krovex-bot` → Environment)**, set:
     - `DASHBOARD_ENABLED=true`
     - `DISCORD_CLIENT_SECRET=<your Discord app client secret>`
     - `DASHBOARD_REDIRECT_URI=https://krovex-bot.onrender.com/callback`
     - `DASHBOARD_FRONTEND_URL=https://krovex-web.onrender.com`
   - In **Discord Developer Portal → OAuth2 → Redirects**, add `https://krovex-bot.onrender.com/callback`.

## Option B — Deploy on Vercel

1. Import the repo in **Vercel → Add New Project**, set **Root Directory** to `web`.
2. Add `NEXT_PUBLIC_API_URL` and `NEXT_PUBLIC_DISCORD_CLIENT_ID`, then deploy.
