export const API_BASE = (
  process.env.NEXT_PUBLIC_API_URL || "https://krovex-bot.onrender.com"
).replace(/\/+$/, "");

export const DISCORD_CLIENT_ID =
  process.env.NEXT_PUBLIC_DISCORD_CLIENT_ID || "1570428426974662718";

export const BOT_OWNER_ID = process.env.NEXT_PUBLIC_BOT_OWNER_ID || "";

// Least-privilege permission bitmask (1374690864374, no Administrator)
export const INVITE_URL = `https://discord.com/oauth2/authorize?client_id=${DISCORD_CLIENT_ID}&permissions=1374690864374&scope=bot%20applications.commands`;

const SESSION_TOKEN_KEY = "krovex_session_token";

export function getSessionToken(): string | null {
  if (typeof window === "undefined") return null;
  // Opportunistically capture token from OAuth redirect fragment before any API call.
  try {
    const hash = window.location.hash || "";
    if (hash.includes("session=")) captureSessionTokenFromUrl();
  } catch {
    /* ignore */
  }
  try {
    return window.localStorage.getItem(SESSION_TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setSessionToken(token: string | null): void {
  if (typeof window === "undefined") return;
  try {
    if (token) window.localStorage.setItem(SESSION_TOKEN_KEY, token);
    else window.localStorage.removeItem(SESSION_TOKEN_KEY);
  } catch {
    /* ignore */
  }
}

export function captureSessionTokenFromUrl(): string | null {
  if (typeof window === "undefined") return null;
  const hash = window.location.hash || "";
  const handoff = hash.match(/(?:^#|[&#])handoff=([^&]+)/);
  const legacy = hash.match(/(?:^#|[&#])session=([^&]+)/);

  // Clean sensitive params from URL immediately.
  if (handoff || legacy) {
    const clean = hash
      .replace(/(?:^#|&)?handoff=[^&]*/g, "")
      .replace(/(?:^#|&)?session=[^&]*/g, "")
      .replace(/^&/, "#")
      .replace(/^#$/, "");
    const url = window.location.pathname + window.location.search + clean;
    window.history.replaceState(null, "", url);
  }

  // Preferred: one-time handoff code exchange (does not keep reusable token in URL).
  if (handoff) {
    const code = decodeURIComponent(handoff[1]);
    if (code) {
      // Fire-and-forget exchange; callers that need auth should retry after.
      void fetch(`${API_BASE}/api/auth/session/exchange`, {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ code }),
      })
        .then(async (res) => {
          const data = await res.json().catch(() => null);
          if (res.ok && data?.session_token) {
            setSessionToken(String(data.session_token));
            // Reload-less refresh: trigger a soft re-check by dispatching an event.
            window.dispatchEvent(new Event("krovex:session-ready"));
          } else if (legacy) {
            // Fallback to legacy token if exchange failed.
            const token = decodeURIComponent(legacy[1]);
            if (token) setSessionToken(token);
            window.dispatchEvent(new Event("krovex:session-ready"));
          } else {
            window.dispatchEvent(new CustomEvent("krovex:session-error", { detail: { message: data?.message || "Sign-in could not be completed. Please try again." } }));
          }
        })
        .catch(() => {
          if (legacy) {
            const token = decodeURIComponent(legacy[1]);
            if (token) setSessionToken(token);
            window.dispatchEvent(new Event("krovex:session-ready"));
          } else {
            window.dispatchEvent(new CustomEvent("krovex:session-error", { detail: { message: "Sign-in could not be completed. Please try again." } }));
          }
        });
      return "pending";
    }
  }

  if (!legacy) return null;
  const token = decodeURIComponent(legacy[1]);
  if (token) setSessionToken(token);
  return token;
}

export interface AuthUser {
  id: string;
  username: string;
  avatar?: string | null;
  csrf_token?: string;
}

export interface GuildSummary {
  id: string;
  name: string;
  icon?: string | null;
  owner: boolean;
  permissions: number;
}

export interface SecurityDashboardData {
  guild_id: number;
  diagnostics?: {
    bot_present: boolean;
    missing_perms: string[];
    bot_top_role_pos: number;
  };
  settings: Record<string, any>;
  trusted_users: Array<Record<string, any>>;
  incidents: Array<Record<string, any>>;
  automod_violations: Array<Record<string, any>>;
  moderation_cases: Array<Record<string, any>>;
}

export async function apiFetch<T>(
  path: string,
  init: RequestInit = {}
): Promise<{ ok: boolean; status: number; data?: T; error?: string }> {
  try {
    const token = getSessionToken();
    const res = await fetch(`${API_BASE}${path}`, {
      ...init,
      credentials: "include",
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...(init.headers || {}),
      },
    });
    const text = await res.text();
    let parsed: any = undefined;
    try {
      parsed = text ? JSON.parse(text) : undefined;
    } catch {
      parsed = undefined;
    }
    if (!res.ok) {
      if (res.status === 401) setSessionToken(null);
      return {
        ok: false,
        status: res.status,
        error: parsed?.message || parsed?.error || `HTTP ${res.status}`,
      };
    }
    return { ok: true, status: res.status, data: parsed as T };
  } catch (err: any) {
    return { ok: false, status: 0, error: err?.message || "Network error" };
  }
}
