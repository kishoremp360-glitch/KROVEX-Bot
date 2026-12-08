"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { motion, AnimatePresence } from "framer-motion";
import {
  Shield,
  Lock,
  Radar,
  Database,
  Music,
  ArrowRight,
  CheckCircle2,
  AlertCircle,
  Zap,
  KeyRound,
  Activity,
} from "lucide-react";
import { API_BASE, INVITE_URL, apiFetch } from "@/lib/api";

const RESPONSE_LEVELS = [
  {
    lvl: 0,
    name: "Level 0 — Monitor Only",
    badge: "Passive",
    color: "#22D3EE",
    desc: "Logs suspicious events to the encrypted incident timeline without modifying roles or channels.",
  },
  {
    lvl: 1,
    name: "Level 1 — Alert Moderators",
    badge: "Advisory",
    color: "#22D3EE",
    desc: "Dispatches real-time security alerts to your log channel while respecting explicit per-event policies.",
  },
  {
    lvl: 2,
    name: "Level 2 — Safe Containment",
    badge: "Non-Destructive",
    color: "#8B5CF6",
    desc: "Automatically downgrades destructive bans/kicks to temporary timeouts to eliminate false-positive bans.",
  },
  {
    lvl: 3,
    name: "Level 3 — Configured Containment",
    badge: "Active Shield",
    color: "#22C55E",
    desc: "Executes configured quarantine, timeout, kick, or ban sanctions after verified audit-log correlation.",
  },
  {
    lvl: 4,
    name: "Level 4 — Emergency Lockdown",
    badge: "Maximum Defense",
    color: "#EF4444",
    desc: "Contains the actor, backs up & locks all text channels safely, and alerts the server owner via DM.",
  },
];

export default function HomePage() {
  const [apiOnline, setApiOnline] = useState<boolean | null>(null);
  const [selectedLevel, setSelectedLevel] = useState<number>(3);

  useEffect(() => {
    apiFetch<{ status: string }>("/health").then((res) => {
      setApiOnline(res.ok);
    });
  }, []);

  const features = [
    {
      icon: Shield,
      title: "Anti-Nuke Engine (Levels 0–4)",
      desc: "Audit-log correlated protection against mass channel/role deletions, permission escalation, and rogue webhooks.",
    },
    {
      icon: Radar,
      title: "Composite Anti-Raid & Lockdown",
      desc: "Multi-signal 0–100 join risk scoring with safe channel-overwrite backups and automatic 15-minute unlock.",
    },
    {
      icon: Lock,
      title: "Zero-Day Phishing & AutoMod",
      desc: "Blocks Unicode homoglyphs, punycode lookalikes, shortened scam URLs, .exe/.ps1 payloads, and edit bypasses.",
    },
    {
      icon: Database,
      title: "Vault Disaster Recovery",
      desc: "Fernet AES-128-CBC + SHA-256 encrypted backups with fail-closed startup recovery and 6h delta snapshots.",
    },
    {
      icon: KeyRound,
      title: "Least-Privilege & Quarantine Guard",
      desc: "Runs without Administrator (8) by default and auto-reapplies quarantine if removed by a rogue account.",
    },
    {
      icon: Music,
      title: "Isolated All-in-One Core",
      desc: "Music V2 (Lavalink + FFmpeg), Moderation, Appeals, Tickets, and Economy run independently from Security.",
    },
  ];

  const activeSim = RESPONSE_LEVELS[selectedLevel];

  return (
    <div className="min-h-screen flex flex-col relative cyber-grid">
      {/* Ambient Cyber Void Glow Orbs */}
      <div className="pointer-events-none fixed inset-0 overflow-hidden -z-10">
        <div className="animate-float-slow absolute -top-32 left-1/4 w-96 h-96 rounded-full bg-[#8B5CF6]/20 blur-[120px]" />
        <div className="animate-float-slow absolute top-1/3 right-1/5 w-80 h-80 rounded-full bg-[#22D3EE]/15 blur-[120px]" />
      </div>

      <header className="border-b border-zinc-800/80 bg-[#09090B]/80 backdrop-blur-md sticky top-0 z-20">
        <div className="max-w-6xl mx-auto px-6 h-16 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <span className="h-3 w-3 rounded-full bg-[#8B5CF6] shadow-[0_0_14px_#8B5CF6]" />
            <span className="font-bold tracking-wider text-lg text-white">KROVEX</span>
            <span className="text-xs px-2.5 py-0.5 rounded-full bg-zinc-900 border border-zinc-800 text-[#22D3EE]">
              Security V3
            </span>
          </div>
          <nav className="flex items-center gap-4 text-sm">
            <a
              href={INVITE_URL}
              target="_blank"
              rel="noreferrer"
              className="text-zinc-300 hover:text-white transition"
            >
              Invite Bot
            </a>
            <Link
              href="/dashboard"
              className="px-4 py-2 rounded-lg bg-[#8B5CF6] hover:bg-[#7C3AED] text-white font-medium transition shadow-[0_0_20px_rgba(139,92,246,0.35)]"
            >
              Open Dashboard
            </Link>
          </nav>
        </div>
      </header>

      <main className="flex-1">
        <section className="max-w-6xl mx-auto px-6 pt-20 pb-16 text-center">
          <motion.div
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.45 }}
            className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-zinc-900/90 border border-zinc-800 text-xs mb-7"
          >
            {apiOnline === null ? (
              <span className="text-zinc-400 inline-flex items-center gap-1.5">
                <Activity className="w-3.5 h-3.5 animate-pulse text-[#22D3EE]" /> Checking Render API...
              </span>
            ) : apiOnline ? (
              <span className="inline-flex items-center gap-1.5 text-[#22C55E]">
                <CheckCircle2 className="w-3.5 h-3.5" /> Live API Online • krovex-bot.onrender.com
              </span>
            ) : (
              <span className="inline-flex items-center gap-1.5 text-[#EF4444]">
                <AlertCircle className="w-3.5 h-3.5" /> API Waking Up (Render Cold Start)
              </span>
            )}
          </motion.div>

          <motion.h1
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.55, delay: 0.08 }}
            className="text-4xl sm:text-6xl font-extrabold tracking-tight text-white mb-6"
          >
            Enterprise Discord{" "}
            <span className="text-transparent bg-clip-text bg-gradient-to-r from-[#8B5CF6] via-[#22D3EE] to-[#8B5CF6]">
              Security Platform
            </span>
          </motion.h1>

          <motion.p
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.55, delay: 0.16 }}
            className="max-w-2xl mx-auto text-zinc-400 text-lg mb-10"
          >
            Prevention, Detection, Safe Containment, Encrypted Recovery, and Live Verification —
            built for serious Discord communities with zero-trust safeguards.
          </motion.p>

          <motion.div
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.55, delay: 0.24 }}
            className="flex flex-wrap items-center justify-center gap-4"
          >
            <a
              href={`${API_BASE}/login`}
              className="inline-flex items-center gap-2 px-6 py-3 rounded-xl bg-[#8B5CF6] hover:bg-[#7C3AED] text-white font-semibold transition shadow-[0_0_28px_rgba(139,92,246,0.45)] hover:scale-[1.02]"
            >
              Login with Discord <ArrowRight className="w-4 h-4" />
            </a>
            <Link
              href="/dashboard"
              className="inline-flex items-center gap-2 px-6 py-3 rounded-xl bg-zinc-900/90 hover:bg-zinc-800 border border-zinc-700 text-zinc-100 font-semibold transition hover:border-[#22D3EE]"
            >
              Manage Servers
            </Link>
          </motion.div>

          {/* Metrics Strip */}
          <motion.div
            initial={{ opacity: 0, y: 18 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.55, delay: 0.32 }}
            className="mt-14 grid grid-cols-2 sm:grid-cols-4 gap-4 max-w-4xl mx-auto"
          >
            {[
              { val: "127+", label: "Security & Vault Tests" },
              { val: "0–4", label: "Response Containment" },
              { val: "6h", label: "Auto Threat Feed Sync" },
              { val: "AES-128", label: "Encrypted Vault DR" },
            ].map((m) => (
              <div
                key={m.label}
                className="rounded-xl bg-[#18181B]/80 border border-zinc-800/90 py-4 px-3 backdrop-blur"
              >
                <div className="text-xl font-bold text-[#22D3EE]">{m.val}</div>
                <div className="text-xs text-zinc-400 mt-1">{m.label}</div>
              </div>
            ))}
          </motion.div>
        </section>

        {/* Interactive Response Level Simulator */}
        <section className="max-w-5xl mx-auto px-6 pb-16">
          <div className="rounded-2xl bg-[#18181B]/90 border border-zinc-800 p-6 sm:p-8 backdrop-blur">
            <div className="flex flex-wrap items-center justify-between gap-4 mb-6">
              <div>
                <div className="inline-flex items-center gap-2 text-xs font-semibold text-[#22D3EE] uppercase tracking-wider">
                  <Zap className="w-4 h-4" /> Interactive Policy Preview
                </div>
                <h2 className="text-xl font-bold text-white mt-1">
                  Anti-Nuke Response Engine (Levels 0–4)
                </h2>
              </div>
              <div className="flex gap-2">
                {RESPONSE_LEVELS.map((r) => (
                  <button
                    key={r.lvl}
                    onClick={() => setSelectedLevel(r.lvl)}
                    className={`px-3 py-1.5 rounded-lg text-xs font-semibold border transition cursor-pointer ${
                      selectedLevel === r.lvl
                        ? "bg-[#8B5CF6] border-[#8B5CF6] text-white shadow-[0_0_16px_rgba(139,92,246,0.4)]"
                        : "bg-[#09090B] border-zinc-800 text-zinc-400 hover:text-white"
                    }`}
                  >
                    L{r.lvl}
                  </button>
                ))}
              </div>
            </div>

            <AnimatePresence mode="wait">
              <motion.div
                key={activeSim.lvl}
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -8 }}
                transition={{ duration: 0.2 }}
                className="rounded-xl bg-[#09090B] border border-zinc-800 p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4"
              >
                <div>
                  <div className="flex items-center gap-3">
                    <span className="text-base font-bold text-white">{activeSim.name}</span>
                    <span
                      className="text-xs px-2.5 py-0.5 rounded-full font-semibold"
                      style={{
                        backgroundColor: `${activeSim.color}22`,
                        color: activeSim.color,
                      }}
                    >
                      {activeSim.badge}
                    </span>
                  </div>
                  <p className="text-sm text-zinc-400 mt-2">{activeSim.desc}</p>
                </div>
              </motion.div>
            </AnimatePresence>
          </div>
        </section>

        {/* Feature Cards */}
        <section className="max-w-6xl mx-auto px-6 pb-20 grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
          {features.map((f, i) => (
            <motion.div
              key={f.title}
              initial={{ opacity: 0, y: 20 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true }}
              transition={{ duration: 0.4, delay: i * 0.06 }}
              whileHover={{ y: -4 }}
              className="rounded-2xl bg-[#18181B]/90 border border-zinc-800 p-6 hover:border-[#8B5CF6]/70 transition shadow-lg"
            >
              <div className="w-10 h-10 rounded-xl bg-[#8B5CF6]/15 border border-[#8B5CF6]/30 flex items-center justify-center mb-4">
                <f.icon className="w-5 h-5 text-[#22D3EE]" />
              </div>
              <h3 className="text-lg font-semibold text-white mb-2">{f.title}</h3>
              <p className="text-sm text-zinc-400 leading-relaxed">{f.desc}</p>
            </motion.div>
          ))}
        </section>
      </main>

      <footer className="border-t border-zinc-800/80 py-6 text-center text-xs text-zinc-500">
        KROVEX Security V3 • Cyber Void Architecture • Built for Discord Communities
      </footer>
    </div>
  );
}
