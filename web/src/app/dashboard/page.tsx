"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { motion } from "framer-motion";
import { Shield, ArrowLeft, LogIn, Server, Lock, CheckCircle2, Loader2 } from "lucide-react";
import { API_BASE, AuthUser, GuildSummary, apiFetch } from "@/lib/api";

export default function DashboardGuildSelectorPage() {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [guilds, setGuilds] = useState<GuildSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [authStage, setAuthStage] = useState<"session" | "ownership" | "ready">("session");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    async function load() {
      setLoading(true);
      setAuthStage("session");
      const me = await apiFetch<AuthUser>("/api/auth/me");
      if (!me.ok || !me.data) {
        setError("Sign in with Discord to manage servers you own.");
        setLoading(false);
        return;
      }
      setUser(me.data);
      setAuthStage("ownership");
      const gRes = await apiFetch<{ guilds: GuildSummary[] }>("/api/auth/guilds");
      if (gRes.ok && gRes.data) {
        // Strict Owner-Only Policy: only actual Discord Server Owners (g.owner === true)
        const owned = (gRes.data.guilds || []).filter((g) => Boolean(g.owner));
        setGuilds(owned);
        setAuthStage("ready");
      } else {
        setError(gRes.error || "Could not load owned servers.");
      }
      setLoading(false);
    }
    load();
  }, []);

  return (
    <div className="min-h-screen bg-[#080A12] cyber-grid">
      <div className="max-w-5xl mx-auto px-6 py-10">
        <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 pb-5 mb-8">
          <div className="flex items-center gap-3">
            <Link href="/" className="text-[#94A3B8] hover:text-[#F8FAFC] transition">
              <ArrowLeft className="w-5 h-5" />
            </Link>
            <Shield className="w-6 h-6 text-[#8B5CF6]" />
            <div>
              <h1 className="text-2xl font-bold text-[#F8FAFC]">Owned Servers</h1>
              <p className="text-xs text-[#94A3B8] inline-flex items-center gap-1 mt-0.5">
                <Lock className="w-3 h-3 text-[#22D3EE]" /> Strict Owner-Only Policy Active
              </p>
            </div>
          </div>
          {user ? (
            <span className="text-sm px-3 py-1 rounded-full bg-[#171D2E] border border-slate-700 text-[#22D3EE]">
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
          <div className="space-y-5">
            <div className="rounded-xl bg-[#101421] border border-slate-800 p-4 flex flex-wrap items-center gap-4 text-xs font-mono">
              <span className="inline-flex items-center gap-2 text-[#22D3EE]">
                {authStage === "session" ? (
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                ) : (
                  <CheckCircle2 className="w-3.5 h-3.5 text-[#22C55E]" />
                )}
                1. Checking OAuth2 Session
              </span>
              <span className="text-slate-700">→</span>
              <span
                className={`inline-flex items-center gap-2 ${
                  authStage === "ownership"
                    ? "text-[#8B5CF6]"
                    : authStage === "ready"
                      ? "text-[#22C55E]"
                      : "text-[#94A3B8]"
                }`}
              >
                {authStage === "ownership" ? (
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                ) : authStage === "ready" ? (
                  <CheckCircle2 className="w-3.5 h-3.5" />
                ) : (
                  <Lock className="w-3.5 h-3.5" />
                )}
                2. Verifying guild.owner === true
              </span>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
              {[1, 2, 3].map((n) => (
                <div key={n} className="h-28 rounded-xl bg-[#171D2E] border border-slate-800 animate-pulse" />
              ))}
            </div>
          </div>
        ) : error ? (
          <motion.div
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            className="rounded-xl bg-[#171D2E] border border-slate-800 p-6 text-[#F8FAFC]"
          >
            <p className="text-sm text-[#94A3B8] mb-4">{error}</p>
            <a
              href={`${API_BASE}/login`}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-[#8B5CF6] hover:bg-[#7C3AED] text-white text-sm font-medium transition"
            >
              <LogIn className="w-4 h-4" /> Continue with Discord OAuth2
            </a>
          </motion.div>
        ) : guilds.length === 0 ? (
          <div className="rounded-xl bg-[#171D2E] border border-slate-800 p-6 text-sm text-[#94A3B8]">
            No servers found where you are the Discord Server Owner. Administrators and moderators are
            restricted under KROVEX&apos;s Owner-Only security policy.
          </div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {guilds.map((g, idx) => (
              <motion.div
                key={g.id}
                initial={{ opacity: 0, y: 12 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.25, delay: idx * 0.04 }}
                whileHover={{ y: -3 }}
              >
                <Link
                  href={`/dashboard/${g.id}`}
                  className="rounded-xl bg-[#171D2E] border border-slate-800 hover:border-[#22D3EE] p-5 transition flex flex-col justify-between h-full"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <h2 className="font-semibold text-[#F8FAFC] truncate">{g.name}</h2>
                      <p className="text-xs font-mono text-[#94A3B8] mt-1">ID: {g.id}</p>
                    </div>
                    <Server className="w-4 h-4 text-[#8B5CF6] shrink-0 mt-1" />
                  </div>
                  <span className="mt-4 text-xs font-medium text-[#22D3EE]">
                    Open Security Console →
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
