"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { motion } from "framer-motion";
import {
  Lock,
  LogIn,
  ShieldAlert,
  CheckCircle2,
  Activity,
  Server,
  KeyRound,
  Database,
  ArrowRight,
} from "lucide-react";
import { API_BASE, AuthUser, BOT_OWNER_ID, DISCORD_CLIENT_ID, apiFetch } from "@/lib/api";
import { PublicNavbar } from "@/components/PublicNavbar";
import { ScrollReveal } from "@/components/ScrollReveal";

const BOT_OWNER_CHECKS = [
  {
    step: "01",
    title: "Separate Bot Owner Policy",
    desc: "Bot Owner access (/owner) is strictly separated from Discord Server Owner access (/dashboard).",
  },
  {
    step: "02",
    title: "OAuth2 Callback & Client ID",
    desc: `Verify https://krovex-bot.onrender.com/callback is registered under Client ID ${DISCORD_CLIENT_ID}.`,
  },
  {
    step: "03",
    title: "Fernet Vault & SQLite DR",
    desc: "Ensure VAULT_ENCRYPTION_KEY is set on Render for AES-128-CBC backups and fail-closed startup recovery.",
  },
  {
    step: "04",
    title: "Lavalink & Security Isolation",
    desc: "Confirm Music V2 (Lavalink + FFmpeg) and multipurpose cogs stay isolated from Security V3 locks.",
  },
];

export default function BotOwnerPortalPage() {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [apiOnline, setApiOnline] = useState<boolean | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function load() {
      setLoading(true);
      const [meRes, healthRes] = await Promise.all([
        apiFetch<AuthUser>("/api/auth/me"),
        apiFetch<{ status: string }>("/health"),
      ]);
      if (meRes.ok && meRes.data) {
        setUser(meRes.data);
      }
      setApiOnline(healthRes.ok);
      setLoading(false);
    }
    load();
  }, []);

  const isBotOwner =
    Boolean(user) && (!BOT_OWNER_ID || user?.id === BOT_OWNER_ID);

  return (
    <div className="min-h-screen flex flex-col bg-[#080A12] text-[#F8FAFC] cyber-grid">
      <PublicNavbar />

      <main className="flex-1 max-w-6xl w-full mx-auto px-6 py-12 space-y-10">
        {/* Bot Owner Header */}
        <motion.div
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.3, ease: [0.16, 1, 0.3, 1] }}
          className="rounded-xl border border-slate-800/90 bg-[#0D111C] p-6 sm:p-8 flex flex-col lg:flex-row lg:items-center justify-between gap-6"
        >
          <div className="space-y-2 max-w-2xl">
            <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-[#8B5CF6]/15 border border-[#8B5CF6]/40 text-xs font-mono text-[#C4B5FD]">
              <Lock className="w-3.5 h-3.5" /> BOT OWNER PORTAL (OPERATOR ONLY)
            </div>
            <h1 className="text-3xl font-semibold tracking-tight text-[#F8FAFC]">
              KROVEX Bot Owner Console
            </h1>
            <p className="text-sm text-[#94A3B8] leading-relaxed">
              This portal is reserved for the <strong className="text-[#F8FAFC]">KROVEX Bot Owner</strong>{" "}
              (global bot operations &amp; Render diagnostics). Discord Server Owners should use{" "}
              <Link href="/features" className="text-[#22D3EE] hover:underline">
                Feature Pages
              </Link>{" "}
              or the{" "}
              <Link href="/dashboard" className="text-[#22D3EE] hover:underline">
                Server Dashboard
              </Link>
              .
            </p>
          </div>

          <div className="shrink-0">
            {loading ? (
              <div className="px-4 py-2.5 rounded-lg bg-[#101421] border border-slate-800 text-xs text-[#94A3B8]">
                Verifying Bot Owner session...
              </div>
            ) : !user ? (
              <a
                href={`${API_BASE}/login`}
                className="inline-flex items-center gap-2 px-5 py-3 rounded-lg bg-[#8B5CF6] hover:bg-[#7C3AED] text-white text-sm font-medium transition"
              >
                <LogIn className="w-4 h-4" /> Sign in as Bot Owner
              </a>
            ) : isBotOwner ? (
              <div className="rounded-lg bg-[#101421] border border-[#22C55E]/40 p-4 space-y-1.5 min-w-[240px]">
                <div className="flex items-center justify-between gap-2 text-xs">
                  <span className="text-[#94A3B8]">Operator</span>
                  <span className="inline-flex items-center gap-1 text-[#22C55E] font-medium">
                    <CheckCircle2 className="w-3.5 h-3.5" /> Authenticated
                  </span>
                </div>
                <div className="text-sm font-semibold text-[#F8FAFC]">{user.username}</div>
                <div className="text-[11px] font-mono text-[#94A3B8]">ID: {user.id}</div>
              </div>
            ) : (
              <div className="rounded-lg bg-[#EF4444]/10 border border-[#EF4444]/40 p-4 space-y-1 min-w-[260px]">
                <div className="flex items-center gap-1.5 text-xs font-semibold text-[#EF4444]">
                  <ShieldAlert className="w-4 h-4" /> Bot Owner Access Required
                </div>
                <p className="text-xs text-[#94A3B8]">
                  Signed in as {user.username}, which is not the configured Bot Owner ID.
                </p>
                <Link
                  href="/dashboard"
                  className="inline-flex items-center gap-1 text-xs text-[#22D3EE] hover:underline pt-1"
                >
                  Go to Server Owner Dashboard <ArrowRight className="w-3 h-3" />
                </Link>
              </div>
            )}
          </div>
        </motion.div>

        {/* Global Service Telemetry */}
        <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <div className="rounded-xl border border-slate-800 bg-[#0D111C] p-5">
            <div className="flex items-center gap-2 text-xs font-mono text-[#94A3B8]">
              <Activity className="w-4 h-4 text-[#22D3EE]" /> Render Bot API
            </div>
            <div className="text-base font-semibold text-[#F8FAFC] mt-2">
              {apiOnline === null ? "Checking..." : apiOnline ? "Online (200 OK)" : "Waking / Offline"}
            </div>
            <div className="text-[11px] font-mono text-[#94A3B8] mt-1 truncate">{API_BASE}</div>
          </div>

          <div className="rounded-xl border border-slate-800 bg-[#0D111C] p-5">
            <div className="flex items-center gap-2 text-xs font-mono text-[#94A3B8]">
              <KeyRound className="w-4 h-4 text-[#8B5CF6]" /> Discord Client ID
            </div>
            <div className="text-sm font-mono font-semibold text-[#F8FAFC] mt-2 truncate">
              {DISCORD_CLIENT_ID}
            </div>
            <div className="text-[11px] text-[#94A3B8] mt-1">OAuth2 Application</div>
          </div>

          <div className="rounded-xl border border-slate-800 bg-[#0D111C] p-5">
            <div className="flex items-center gap-2 text-xs font-mono text-[#94A3B8]">
              <Server className="w-4 h-4 text-[#22C55E]" /> OAuth2 Callback
            </div>
            <div className="text-xs font-mono text-[#22D3EE] mt-2 break-all">
              {API_BASE}/callback
            </div>
            <div className="text-[11px] text-[#94A3B8] mt-1">Required in Developer Portal</div>
          </div>

          <div className="rounded-xl border border-slate-800 bg-[#0D111C] p-5">
            <div className="flex items-center gap-2 text-xs font-mono text-[#94A3B8]">
              <Database className="w-4 h-4 text-[#F59E0B]" /> Access Separation
            </div>
            <div className="text-sm font-semibold text-[#F8FAFC] mt-2">
              Bot Owner ≠ Server Owner
            </div>
            <div className="text-[11px] text-[#94A3B8] mt-1">Explicitly separated policies</div>
          </div>
        </section>

        {/* Bot Owner Operations Checklist */}
        <section className="space-y-5">
          <h2 className="text-xl font-semibold text-[#F8FAFC]">Bot Owner Operations Checklist</h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 border-t border-l border-slate-800/80">
            {BOT_OWNER_CHECKS.map((item, idx) => (
              <ScrollReveal
                key={item.step}
                delay={idx * 0.05}
                className="p-5 border-r border-b border-slate-800/80 bg-[#0D111C]"
              >
                <div className="text-xs font-mono text-[#22D3EE] mb-2">{item.step}</div>
                <h3 className="text-sm font-semibold text-[#F8FAFC] mb-1.5">{item.title}</h3>
                <p className="text-xs text-[#94A3B8] leading-relaxed">{item.desc}</p>
              </ScrollReveal>
            ))}
          </div>
        </section>
      </main>
    </div>
  );
}
