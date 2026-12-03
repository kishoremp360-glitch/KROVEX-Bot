# KROVEX Lavalink v4 Server

This folder contains a ready-to-deploy **Lavalink v4** server with:
- `dev.lavalink.youtube:youtube-plugin` (YouTube + YouTube Music)
- `com.github.topi314.lavasrc:lavasrc-plugin` (Spotify bridge)
- SoundCloud, Bandcamp, Twitch, Vimeo, and HTTP direct sources

## Option 1: Deploy Your Own Lavalink Node (Docker / Railway / Render / VPS)

```bash
cd lavalink
docker build -t krovex-lavalink .
docker run -d -p 2333:2333 \
  -e LAVALINK_PASSWORD=your_strong_password \
  -e SPOTIFY_CLIENT_ID=your_id \
  -e SPOTIFY_CLIENT_SECRET=your_secret \
  krovex-lavalink
```

Then set these environment variables on your **KROVEX bot** (`.env` or Render):
```env
LAVALINK_ENABLED=true
LAVALINK_URI=https://your-lavalink-host:443   # or http://127.0.0.1:2333 locally
LAVALINK_PASSWORD=your_strong_password
```

## Option 2: Public Lavalink v4 Nodes (Zero-Setup Fallback)

If `LAVALINK_ENABLED=true` and no private `LAVALINK_URI` is set (or `LAVALINK_PUBLIC_FALLBACK=true`), KROVEX automatically fetches live public Lavalink v4 nodes and connects to the first healthy node.
