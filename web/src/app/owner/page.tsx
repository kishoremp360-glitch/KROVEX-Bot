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
    <div className="min-h-screen flex flex-col bg-[#F5F7FB] text-[#172033] cyber-grid">
      <PublicNavbar />

      <main className="flex-1 max-w-6xl w-full mx-auto px-6 py-12 space-y-10">
        {/* Bot Owner Header */}
        <motion.div
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.3, ease: [0.16, 1, 0.3, 1] }}
          className="rounded-xl border border-slate-200/90 bg-[#FFFFFF] p-6 sm:p-8 flex flex-col lg:flex-row lg:items-center justify-between gap-6"
        >
          <div className="space-y-2 max-w-2xl">
            <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-[#6D5CE7]/15 border border-[#6D5CE7]/40 text-xs font-mono text-[#5144B5]">
              <Lock className="w-3.5 h-3.5" /> BOT OWNER PORTAL (OPERATOR ONLY)
            </div>
            <h1 className="text-3xl font-semibold tracking-tight text-[#172033]">
              KROVEX Bot Owner Console
            </h1>
            <p className="text-sm text-[#5B6475] leading-relaxed">
              This portal is reserved for the <strong className="text-[#172033]">KROVEX Bot Owner</strong>{" "}
              (global bot operations &amp; Render diagnostics). Discord Server Owners should use{" "}
              <Link href="/features" className="text-[#4F46E5] hover:underline">
                Feature Pages
              </Link>{" "}
              or the{" "}
              <Link href="/dashboard" className="text-[#4F46E5] hover:underline">
                Server Dashboard
              </Link>
              .
            </p>
          </div>

          <div className="shrink-0">
            {loading ? (
              <div className="px-4 py-2.5 rounded-lg bg-[#FFFFFF] border border-slate-200 text-xs text-[#5B6475]">
                Verifying Bot Owner session...
              </div>
            ) : !user ? (
              <a
                href={`${API_BASE}/login`}
                className="inline-flex items-center gap-2 px-5 py-3 rounded-lg bg-[#6D5CE7] hover:bg-[#5B4BD8] text-white text-sm font-medium transition"
              >
                <LogIn className="w-4 h-4" /> Sign in as Bot Owner
              </a>
            ) : isBotOwner ? (
              <div className="rounded-lg bg-[#FFFFFF] border border-[#22C55E]/40 p-4 space-y-1.5 min-w-[240px]">
                <div className="flex items-center justify-between gap-2 text-xs">
                  <span className="text-[#5B6475]">Operator</span>
                  <span className="inline-flex items-center gap-1 text-[#15803D] font-medium">
                    <CheckCircle2 className="w-3.5 h-3.5" /> Authenticated
                  </span>
                </div>
                <div className="text-sm font-semibold text-[#172033]">{user.username}</div>
                <div className="text-[11px] font-mono text-[#5B6475]">ID: {user.id}</div>
              </div>
            ) : (
              <div className="rounded-lg bg-[#EF4444]/10 border border-[#EF4444]/40 p-4 space-y-1 min-w-[260px]">
                <div className="flex items-center gap-1.5 text-xs font-semibold text-[#EF4444]">
                  <ShieldAlert className="w-4 h-4" /> Bot Owner Access Required
                </div>
                <p className="text-xs text-[#5B6475]">
                  Signed in as {user.username}, which is not the configured Bot Owner ID.
                </p>
                <Link
                  href="/dashboard"
                  className="inline-flex items-center gap-1 text-xs text-[#4F46E5] hover:underline pt-1"
                >
                  Go to Server Owner Dashboard <ArrowRight className="w-3 h-3" />
                </Link>
              </div>
            )}
          </div>
        </motion.div>

        {/* Global Service Telemetry */}
        <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <div className="rounded-xl border border-slate-200 bg-[#FFFFFF] p-5">
            <div className="flex items-center gap-2 text-xs font-mono text-[#5B6475]">
              <Activity className="w-4 h-4 text-[#4F46E5]" /> Render Bot API
            </div>
            <div className="text-base font-semibold text-[#172033] mt-2">
              {apiOnline === null ? "Checking..." : apiOnline ? "Online (200 OK)" : "Waking / Offline"}
            </div>
            <div className="text-[11px] font-mono text-[#5B6475] mt-1 truncate">{API_BASE}</div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-[#FFFFFF] p-5">
            <div className="flex items-center gap-2 text-xs font-mono text-[#5B6475]">
              <KeyRound className="w-4 h-4 text-[#6D5CE7]" /> Discord Client ID
            </div>
            <div className="text-sm font-mono font-semibold text-[#172033] mt-2 truncate">
              {DISCORD_CLIENT_ID}
            </div>
            <div className="text-[11px] text-[#5B6475] mt-1">OAuth2 Application</div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-[#FFFFFF] p-5">
            <div className="flex items-center gap-2 text-xs font-mono text-[#5B6475]">
              <Server className="w-4 h-4 text-[#15803D]" /> OAuth2 Callback
            </div>
            <div className="text-xs font-mono text-[#4F46E5] mt-2 break-all">
              {API_BASE}/callback
            </div>
            <div className="text-[11px] text-[#5B6475] mt-1">Required in Developer Portal</div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-[#FFFFFF] p-5">
            <div className="flex items-center gap-2 text-xs font-mono text-[#5B6475]">
              <Database className="w-4 h-4 text-[#B45309]" /> Access Separation
            </div>
            <div className="text-sm font-semibold text-[#172033] mt-2">
              Bot Owner ≠ Server Owner
            </div>
            <div className="text-[11px] text-[#5B6475] mt-1">Explicitly separated policies</div>
          </div>
        </section>

        {/* Bot Owner Operations Checklist */}
        <section className="space-y-5">
          <h2 className="text-xl font-semibold text-[#172033]">Bot Owner Operations Checklist</h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 border-t border-l border-slate-200/80">
            {BOT_OWNER_CHECKS.map((item, idx) => (
              <ScrollReveal
                key={item.step}
                delay={idx * 0.05}
                className="p-5 border-r border-b border-slate-200/80 bg-[#FFFFFF]"
              >
                <div className="text-xs font-mono text-[#4F46E5] mb-2">{item.step}</div>
                <h3 className="text-sm font-semibold text-[#172033] mb-1.5">{item.title}</h3>
                <p className="text-xs text-[#5B6475] leading-relaxed">{item.desc}</p>
              </ScrollReveal>
            ))}
          </div>
        </section>
      </main>
    </div>
  );
}
