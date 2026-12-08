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
  ChevronDown,
} from "lucide-react";
import { API_BASE, INVITE_URL, apiFetch } from "@/lib/api";
import { PublicNavbar } from "@/components/PublicNavbar";
import { CyberCanvas } from "@/components/CyberCanvas";

const RESPONSE_LEVELS = [
  {
    lvl: 0,
    name: "Level 0 — Monitor Only",
    badge: "Passive",
    color: "#22D3EE",
    desc: "Logs suspicious events to the incident timeline without modifying roles or channels.",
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

const PILLARS = [
  { step: "01", title: "Prevention", desc: "Least-privilege invites, Joingate quarantine, and permission escalation guards." },
  { step: "02", title: "Detection", desc: "Audit-log target/recency correlation, 0–100 join risk score, and homoglyph scans." },
  { step: "03", title: "Containment", desc: "Staged Response Levels 0–4, quarantine anti-bypass, and per-guild async locks." },
  { step: "04", title: "Recovery", desc: "Overwrite-restoring unlockdown, 15m auto-unlock, and Vault encrypted snapshots." },
  { step: "05", title: "Verification", desc: "SHA-256 integrity checks, live diff previews, and repeatable security test suites." },
];

const FAQS = [
  {
    q: "Why does KROVEX restrict the web dashboard to Server Owners only?",
    a: "If a moderator or administrator account is compromised, an attacker must not be able to disable anti-nuke or whitelist themselves via the web dashboard. KROVEX verifies guild.owner === true via Discord OAuth2.",
  },
  {
    q: "Does KROVEX require Discord Administrator permission?",
    a: "No. KROVEX invites with least-privilege permissions (bitmask 1374690864374, Administrator = false). Just place KROVEX's role above member and moderator roles.",
  },
  {
    q: "Will /security unlockdown break my read-only #rules or #announcements channels?",
    a: "No. Before locking any channel, KROVEX backs up each channel's existing @everyone send_messages overwrite in SQLite and restores the exact prior state on unlockdown.",
  },
  {
    q: "How are backups and structure snapshots protected?",
    a: "Vault database backups use Fernet AES-128-CBC + HMAC-SHA256 encryption with SHA-256 verification and fail-closed startup recovery. Structure snapshots run delta checks every 6 hours.",
  },
];

export default function HomePage() {
  const [apiOnline, setApiOnline] = useState<boolean | null>(null);
  const [selectedLevel, setSelectedLevel] = useState<number>(3);
  const [openFaq, setOpenFaq] = useState<number | null>(0);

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
    <div className="min-h-screen flex flex-col relative cyber-grid bg-[#080A12]">
      <CyberCanvas />
      <div className="pointer-events-none fixed inset-0 overflow-hidden -z-10">
        <div className="animate-float-slow absolute -top-32 left-1/4 w-96 h-96 rounded-full bg-[#8B5CF6]/15 blur-[120px]" />
        <div className="animate-float-slow absolute top-1/3 right-1/5 w-80 h-80 rounded-full bg-[#22D3EE]/12 blur-[120px]" />
      </div>

      <PublicNavbar />

      <main className="flex-1">
        <section className="max-w-6xl mx-auto px-6 pt-20 pb-14 text-center">
          <motion.div
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.45 }}
            className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-[#101421]/90 border border-slate-800 text-xs mb-7"
          >
            {apiOnline === null ? (
              <span className="text-[#94A3B8] inline-flex items-center gap-1.5">
                <Activity className="w-3.5 h-3.5 animate-pulse text-[#22D3EE]" /> Checking Render API...
              </span>
            ) : apiOnline ? (
              <span className="inline-flex items-center gap-1.5 text-[#22C55E]">
                <CheckCircle2 className="w-3.5 h-3.5" /> API Online • krovex-bot.onrender.com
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
            transition={{ duration: 0.5, delay: 0.08 }}
            className="text-4xl sm:text-6xl font-extrabold tracking-tight text-[#F8FAFC] mb-6"
          >
            Enterprise Discord{" "}
            <span className="text-transparent bg-clip-text bg-gradient-to-r from-[#8B5CF6] via-[#22D3EE] to-[#8B5CF6]">
              Security Platform
            </span>
          </motion.h1>

          <motion.p
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.5, delay: 0.16 }}
            className="max-w-2xl mx-auto text-[#94A3B8] text-lg mb-10"
          >
            Prevention, Detection, Safe Containment, Encrypted Recovery, and Live Verification —
            built for Discord Server Owners with zero-trust safeguards.
          </motion.p>

          <motion.div
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.5, delay: 0.24 }}
            className="flex flex-wrap items-center justify-center gap-4"
          >
            <a
              href={INVITE_URL}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-2 px-6 py-3 rounded-lg bg-[#8B5CF6] hover:bg-[#7C3AED] text-white font-semibold transition shadow-[0_0_24px_rgba(139,92,246,0.4)] hover:scale-[1.02]"
            >
              Add to Discord <ArrowRight className="w-4 h-4" />
            </a>
            <Link
              href="/features"
              className="inline-flex items-center gap-2 px-6 py-3 rounded-lg bg-[#171D2E] hover:bg-[#1E263B] border border-slate-700 text-[#F8FAFC] font-semibold transition hover:border-[#22D3EE]"
            >
              Explore Features
            </Link>
            <a
              href={`${API_BASE}/login`}
              className="inline-flex items-center gap-2 px-5 py-3 rounded-lg border border-slate-800 text-sm text-[#94A3B8] hover:text-[#F8FAFC] transition"
            >
              Owner Login
            </a>
          </motion.div>
        </section>

        {/* 5-Pillar Security Workflow */}
        <section className="max-w-6xl mx-auto px-6 pb-14">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
            {PILLARS.map((p, idx) => (
              <motion.div
                key={p.step}
                initial={{ opacity: 0, y: 14 }}
                whileInView={{ opacity: 1, y: 0 }}
                viewport={{ once: true }}
                transition={{ duration: 0.35, delay: idx * 0.06 }}
                className="cyber-card rounded-xl border border-slate-800 p-4"
              >
                <div className="font-mono text-xs text-[#22D3EE] font-bold">{p.step}</div>
                <div className="text-sm font-bold text-[#F8FAFC] mt-1">{p.title}</div>
                <p className="text-xs text-[#94A3B8] mt-1.5 leading-relaxed">{p.desc}</p>
              </motion.div>
            ))}
          </div>
        </section>

        {/* Interactive Response Level Simulator */}
        <section className="max-w-5xl mx-auto px-6 pb-14">
          <div className="cyber-card rounded-xl border border-slate-800 p-6 sm:p-8">
            <div className="flex flex-wrap items-center justify-between gap-4 mb-5">
              <div>
                <div className="inline-flex items-center gap-2 text-xs font-semibold text-[#22D3EE] uppercase tracking-wider">
                  <Zap className="w-4 h-4" /> Interactive Policy Preview
                </div>
                <h2 className="text-xl font-bold text-[#F8FAFC] mt-1">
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
                        : "bg-[#101421] border-slate-700 text-[#94A3B8] hover:text-[#F8FAFC]"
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
                initial={{ opacity: 0, y: 6 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -6 }}
                transition={{ duration: 0.18 }}
                className="rounded-lg bg-[#101421] border border-slate-800 p-5"
              >
                <div className="flex items-center gap-3">
                  <span className="text-base font-bold text-[#F8FAFC]">{activeSim.name}</span>
                  <span
                    className="text-xs px-2.5 py-0.5 rounded-full font-semibold"
                    style={{ backgroundColor: `${activeSim.color}22`, color: activeSim.color }}
                  >
                    {activeSim.badge}
                  </span>
                </div>
                <p className="text-sm text-[#94A3B8] mt-2">{activeSim.desc}</p>
              </motion.div>
            </AnimatePresence>
          </div>
        </section>

        {/* Verified Feature Cards */}
        <section className="max-w-6xl mx-auto px-6 pb-16 grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
          {features.map((f, i) => (
            <motion.div
              key={f.title}
              initial={{ opacity: 0, y: 18 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true }}
              transition={{ duration: 0.35, delay: i * 0.05 }}
              whileHover={{ y: -3 }}
              className="cyber-card rounded-xl border border-slate-800 p-6"
            >
              <div className="w-10 h-10 rounded-lg bg-[#8B5CF6]/15 border border-[#8B5CF6]/30 flex items-center justify-center mb-4">
                <f.icon className="w-5 h-5 text-[#22D3EE]" />
              </div>
              <h3 className="text-base font-semibold text-[#F8FAFC] mb-2">{f.title}</h3>
              <p className="text-sm text-[#94A3B8] leading-relaxed">{f.desc}</p>
            </motion.div>
          ))}
        </section>

        {/* Interactive FAQ Accordion */}
        <section className="max-w-4xl mx-auto px-6 pb-20">
          <h2 className="text-2xl font-bold text-[#F8FAFC] text-center mb-6">
            Security Architecture FAQ
          </h2>
          <div className="space-y-3">
            {FAQS.map((item, idx) => {
              const isOpen = openFaq === idx;
              return (
                <div
                  key={item.q}
                  className="rounded-xl bg-[#171D2E] border border-slate-800 overflow-hidden"
                >
                  <button
                    onClick={() => setOpenFaq(isOpen ? null : idx)}
                    className="w-full px-5 py-4 flex items-center justify-between text-left text-sm font-semibold text-[#F8FAFC] hover:text-[#22D3EE] transition cursor-pointer"
                  >
                    <span>{item.q}</span>
                    <ChevronDown
                      className={`w-4 h-4 shrink-0 transition-transform duration-200 ${
                        isOpen ? "rotate-180 text-[#8B5CF6]" : ""
                      }`}
                    />
                  </button>
                  <AnimatePresence initial={false}>
                    {isOpen && (
                      <motion.div
                        initial={{ height: 0, opacity: 0 }}
                        animate={{ height: "auto", opacity: 1 }}
                        exit={{ height: 0, opacity: 0 }}
                        transition={{ duration: 0.2 }}
                        className="overflow-hidden"
                      >
                        <p className="px-5 pb-4 text-sm text-[#94A3B8] leading-relaxed">
                          {item.a}
                        </p>
                      </motion.div>
                    )}
                  </AnimatePresence>
                </div>
              );
            })}
          </div>
        </section>
      </main>

      <footer className="border-t border-slate-800/80 bg-[#101421] py-6 text-center text-xs text-[#94A3B8]">
        KROVEX SECURITY • Cyber Void Architecture • Owner-Only Security Operations
      </footer>
    </div>
  );
}
