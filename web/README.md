# KROVEX Web Dashboard (Next.js + Vercel)

Cyber Void frontend for the KROVEX Discord Security & All-in-One Bot, backed by KROVEX's Render REST/OAuth2 API.

## Local Development

```bash
cd web
cp .env.example .env.local
npm install
npm run dev
```

## Deploy to Vercel

1. Import the GitHub repository in **Vercel → Add New Project**.
2. Set **Root Directory** to `web`.
3. Add Environment Variables:
   - `NEXT_PUBLIC_API_URL` = `https://krovex-bot.onrender.com`
   - `NEXT_PUBLIC_DISCORD_CLIENT_ID` = `1570428426974662718`
4. On **Render (`krovex-bot` → Environment)**, ensure:
   - `DASHBOARD_ENABLED=true`
   - `DISCORD_CLIENT_SECRET=<your Discord app client secret>`
   - `DASHBOARD_REDIRECT_URI=https://krovex-bot.onrender.com/callback`
   - `DASHBOARD_FRONTEND_URL=https://<your-vercel-app>.vercel.app`
5. In **Discord Developer Portal → OAuth2 → Redirects**, add `https://krovex-bot.onrender.com/callback`.
