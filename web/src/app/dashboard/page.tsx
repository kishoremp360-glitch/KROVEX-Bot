"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { Shield, ArrowLeft, LogIn } from "lucide-react";
import { API_BASE, AuthUser, GuildSummary, apiFetch } from "@/lib/api";

export default function DashboardGuildSelectorPage() {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [guilds, setGuilds] = useState<GuildSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    async function load() {
      setLoading(true);
      const me = await apiFetch<AuthUser>("/api/auth/me");
      if (!me.ok || !me.data) {
        setError("Sign in with Discord to manage your servers.");
        setLoading(false);
        return;
      }
      setUser(me.data);
      const gRes = await apiFetch<{ guilds: GuildSummary[] }>("/api/auth/guilds");
      if (gRes.ok && gRes.data) {
        const manageable = (gRes.data.guilds || []).filter(
          (g) => g.owner || (Number(g.permissions) & 0x20) === 0x20 || (Number(g.permissions) & 0x8) === 0x8
        );
        setGuilds(manageable);
      } else {
        setError(gRes.error || "Could not load servers.");
      }
      setLoading(false);
    }
    load();
  }, []);

  return (
    <div className="min-h-screen max-w-5xl mx-auto px-6 py-10">
      <div className="flex items-center justify-between border-b border-zinc-800 pb-5 mb-8">
        <div className="flex items-center gap-3">
          <Link href="/" className="text-zinc-400 hover:text-white transition">
            <ArrowLeft className="w-5 h-5" />
          </Link>
          <Shield className="w-6 h-6 text-[#8B5CF6]" />
          <h1 className="text-2xl font-bold text-white">Select a Server</h1>
        </div>
        {user ? (
          <span className="text-sm text-[#22D3EE]">Signed in as {user.username}</span>
        ) : (
          <a
            href={`${API_BASE}/login`}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-[#8B5CF6] hover:bg-[#7C3AED] text-sm font-medium text-white"
          >
            <LogIn className="w-4 h-4" /> Login with Discord
          </a>
        )}
      </div>

      {loading ? (
        <div className="text-zinc-400">Loading your Discord servers...</div>
      ) : error ? (
        <div className="rounded-xl bg-[#18181B] border border-zinc-800 p-6 text-zinc-300">
          <p className="mb-4">{error}</p>
          <a
            href={`${API_BASE}/login`}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-[#8B5CF6] text-white text-sm font-medium"
          >
            <LogIn className="w-4 h-4" /> Continue with Discord OAuth2
          </a>
        </div>
      ) : guilds.length === 0 ? (
        <div className="rounded-xl bg-[#18181B] border border-zinc-800 p-6 text-zinc-400">
          No servers found where you hold Manage Server or Administrator permissions.
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {guilds.map((g) => (
            <Link
              key={g.id}
              href={`/dashboard/${g.id}`}
              className="rounded-xl bg-[#18181B] border border-zinc-800 hover:border-[#22D3EE] p-5 transition flex flex-col justify-between"
            >
              <div>
                <h2 className="font-semibold text-white truncate">{g.name}</h2>
                <p className="text-xs text-zinc-500 mt-1">ID: {g.id}</p>
              </div>
              <span className="mt-4 text-xs font-medium text-[#22D3EE]">
                Open Security Panel →
              </span>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
