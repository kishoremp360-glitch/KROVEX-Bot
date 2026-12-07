# KROVEX Lavalink v4 Server

This folder contains a ready-to-deploy **Lavalink v4** server with:

- `dev.lavalink.youtube:youtube-plugin` (YouTube + YouTube Music)
- `com.github.topi314.lavasrc:lavasrc-plugin` (Spotify bridge)
- SoundCloud, Bandcamp, Twitch, Vimeo, and HTTP direct sources

---

## Step 1: Deploy Lavalink (Railway Recommended, or Render Docker)

### Option A — Deploy on Railway (Recommended for Discord Voice UDP)

1. Go to [Railway](https://railway.app/) → **New Project → Deploy from GitHub repo** → select `kishoremp360-glitch/KROVEX-Bot` (or `kishorerai390/krovex`).
2. In Service **Settings**:
   - **Root Directory:** `/lavalink`
   - **Builder:** `Dockerfile`
3. In Service **Variables**, add:
   - `LAVALINK_PASSWORD` = `<choose a strong password>`
   - `SPOTIFY_CLIENT_ID` = `<your Spotify client ID>`
   - `SPOTIFY_CLIENT_SECRET` = `<your Spotify client secret>`
4. In **Settings → Networking**, click **Generate Domain** (e.g., `krovex-lavalink.up.railway.app`).

### Option B — Deploy Locally / VPS with Docker

```bash
cd lavalink
docker build -t krovex-lavalink .
docker run -d -p 2333:2333 \
  -e LAVALINK_PASSWORD=your_strong_password \
  -e SPOTIFY_CLIENT_ID=your_id \
  -e SPOTIFY_CLIENT_SECRET=your_secret \
  krovex-lavalink
```

---

## Step 2: Connect KROVEX Bot (on Render) to Your Lavalink Server

In **Render Dashboard → `krovex-bot` → Environment**, add:

```env
LAVALINK_ENABLED=true
LAVALINK_URI=https://krovex-lavalink.up.railway.app:443
LAVALINK_PASSWORD=<same LAVALINK_PASSWORD from Step 1>
```

*(If running locally on the same machine, use `LAVALINK_URI=http://127.0.0.1:2333`.)*

Click **Save Changes** on Render. Once KROVEX restarts:

- Run **`/music lavalink`** in Discord to confirm `🟢 Connected (krovex-primary)`.
- Run **`/play <song>`** — audio will stream through your Lavalink v4 server!
