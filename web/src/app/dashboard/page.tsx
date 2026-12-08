"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { motion } from "framer-motion";
import { Shield, ArrowLeft, LogIn, Server } from "lucide-react";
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
    <div className="min-h-screen cyber-grid">
      <div className="max-w-5xl mx-auto px-6 py-10">
        <div className="flex items-center justify-between border-b border-zinc-800 pb-5 mb-8">
          <div className="flex items-center gap-3">
            <Link href="/" className="text-zinc-400 hover:text-white transition">
              <ArrowLeft className="w-5 h-5" />
            </Link>
            <Shield className="w-6 h-6 text-[#8B5CF6]" />
            <h1 className="text-2xl font-bold text-white">Select a Server</h1>
          </div>
          {user ? (
            <span className="text-sm px-3 py-1 rounded-full bg-zinc-900 border border-zinc-800 text-[#22D3EE]">
              {user.username}
            </span>
          ) : (
            <a
              href={`${API_BASE}/login`}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-[#8B5CF6] hover:bg-[#7C3AED] text-sm font-medium text-white transition"
            >
              <LogIn className="w-4 h-4" /> Login with Discord
            </a>
          )}
        </div>

        {loading ? (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {[1, 2, 3].map((n) => (
              <div key={n} className="h-28 rounded-xl bg-[#18181B] border border-zinc-800 animate-pulse" />
            ))}
          </div>
        ) : error ? (
          <motion.div
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            className="rounded-xl bg-[#18181B] border border-zinc-800 p-6 text-zinc-300"
          >
            <p className="mb-4">{error}</p>
            <a
              href={`${API_BASE}/login`}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-[#8B5CF6] hover:bg-[#7C3AED] text-white text-sm font-medium transition"
            >
              <LogIn className="w-4 h-4" /> Continue with Discord OAuth2
            </a>
          </motion.div>
        ) : guilds.length === 0 ? (
          <div className="rounded-xl bg-[#18181B] border border-zinc-800 p-6 text-zinc-400">
            No servers found where you hold Manage Server or Administrator permissions.
          </div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {guilds.map((g, idx) => (
              <motion.div
                key={g.id}
                initial={{ opacity: 0, y: 14 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.3, delay: idx * 0.04 }}
                whileHover={{ y: -3 }}
              >
                <Link
                  href={`/dashboard/${g.id}`}
                  className="rounded-xl bg-[#18181B] border border-zinc-800 hover:border-[#22D3EE] p-5 transition flex flex-col justify-between h-full"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <h2 className="font-semibold text-white truncate">{g.name}</h2>
                      <p className="text-xs text-zinc-500 mt-1">ID: {g.id}</p>
                    </div>
                    <Server className="w-4 h-4 text-[#8B5CF6] shrink-0 mt-1" />
                  </div>
                  <span className="mt-4 text-xs font-medium text-[#22D3EE]">
                    Open Security Panel →
                  </span>
                </Link>
              </motion.div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
