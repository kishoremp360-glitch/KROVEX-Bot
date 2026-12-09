export const API_BASE = (
  process.env.NEXT_PUBLIC_API_URL || "https://krovex-bot.onrender.com"
).replace(/\/+$/, "");

export const DISCORD_CLIENT_ID =
  process.env.NEXT_PUBLIC_DISCORD_CLIENT_ID || "1570428426974662718";

export const BOT_OWNER_ID = process.env.NEXT_PUBLIC_BOT_OWNER_ID || "";

// Least-privilege permission bitmask (1374690864374, no Administrator)
export const INVITE_URL = `https://discord.com/oauth2/authorize?client_id=${DISCORD_CLIENT_ID}&permissions=1374690864374&scope=bot%20applications.commands`;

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
    const res = await fetch(`${API_BASE}${path}`, {
      ...init,
      credentials: "include",
      headers: {
        "Content-Type": "application/json",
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
