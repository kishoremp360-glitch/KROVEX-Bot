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
  Cpu,
  Layers,
} from "lucide-react";
import { API_BASE, INVITE_URL, apiFetch } from "@/lib/api";
import { PublicNavbar } from "@/components/PublicNavbar";
import { CyberCanvas } from "@/components/CyberCanvas";
import { ScrambleText } from "@/components/ScrambleText";
import { ThreatHudSimulator } from "@/components/ThreatHudSimulator";
import { SpotlightCard } from "@/components/SpotlightCard";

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
  {
    step: "01",
    title: "Prevention",
    short: "Least-Privilege & Joingate",
    desc: "Least-privilege invites (Administrator = false), Joingate quarantine, and permission escalation guards stop blast radius before an incident begins.",
    checks: ["Bitmask 1374690864374", "Role hierarchy guard", "Anti-bypass quarantine"],
  },
  {
    step: "02",
    title: "Detection",
    short: "Correlated Signals",
    desc: "Audit-log target and recency correlation paired with 0–100 composite join risk scoring and Unicode homoglyph normalization.",
    checks: ["Audit-log correlation", "0–100 join risk score", "Punycode & edit-bypass scan"],
  },
  {
    step: "03",
    title: "Containment",
    short: "Staged Levels 0–4",
    desc: "Deterministic per-guild async locks execute staged response levels from passive monitoring up to emergency channel lockdown.",
    checks: ["Per-guild async locks", "Non-destructive Level 2", "Instant owner DM alerts"],
  },
  {
    step: "04",
    title: "Recovery",
    short: "Zero-Breakage Restore",
    desc: "Channel overwrite backups in SQLite ensure /security unlockdown never corrupts read-only #rules or #announcements.",
    checks: ["SQLite overwrite backups", "15m auto-unlock timer", "Vault AES-128-CBC backups"],
  },
  {
    step: "05",
    title: "Verification",
    short: "Integrity & Audit",
    desc: "SHA-256 startup verification, 6-hour delta structure snapshots with live diff previews, and automated attack simulation suites.",
    checks: ["SHA-256 vault verify", "6h structure snapshots", "24+ attack sim tests"],
  },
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
  const [activePillar, setActivePillar] = useState<number>(0);
  const [openFaq, setOpenFaq] = useState<number | null>(0);

  useEffect(() => {
    apiFetch<{ status: string }>("/health").then((res) => {
      setApiOnline(res.ok);
    });
  }, []);

  const activeSim = RESPONSE_LEVELS[selectedLevel];
  const currentPillar = PILLARS[activePillar];

  return (
    <div className="min-h-screen flex flex-col relative cyber-grid bg-[#080A12]">
      <CyberCanvas />
      <div className="pointer-events-none fixed inset-0 overflow-hidden -z-10">
        <div className="animate-float-slow absolute -top-32 left-1/4 w-96 h-96 rounded-full bg-[#8B5CF6]/16 blur-[130px]" />
        <div className="animate-float-slow absolute top-1/3 right-1/6 w-80 h-80 rounded-full bg-[#22D3EE]/12 blur-[130px]" />
      </div>

      <PublicNavbar />

      <main className="flex-1">
        {/* Asymmetric Command Center Hero */}
        <section className="max-w-6xl mx-auto px-6 pt-14 pb-16 lg:pt-20 lg:pb-20">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-10 items-center">
            {/* Left Column: Editorial Copy + CTAs */}
            <div className="lg:col-span-6 text-left">
              <motion.div
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.4 }}
                className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-[#101421]/90 border border-slate-800 text-xs mb-6"
              >
                {apiOnline === null ? (
                  <span className="text-[#94A3B8] inline-flex items-center gap-1.5">
                    <Activity className="w-3.5 h-3.5 animate-pulse text-[#22D3EE]" /> Checking Render API...
                  </span>
                ) : apiOnline ? (
                  <span className="inline-flex items-center gap-1.5 text-[#22C55E]">
                    <CheckCircle2 className="w-3.5 h-3.5" /> Live API Online • krovex-bot.onrender.com
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1.5 text-[#F59E0B]">
                    <AlertCircle className="w-3.5 h-3.5" /> API Waking ({API_BASE})
                  </span>
                )}
              </motion.div>

              <motion.div
                initial={{ opacity: 0, y: 14 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.48, delay: 0.05 }}
              >
                <div className="text-xs font-mono tracking-[0.22em] uppercase text-[#22D3EE] mb-3">
                  <ScrambleText text="SECURITY V3 // OWNER-ONLY CONTROL PLANE" />
                </div>
                <h1 className="text-4xl sm:text-5xl lg:text-[54px] font-bold tracking-tight text-[#F8FAFC] leading-[1.08]">
                  Autonomous Discord{" "}
                  <span className="bg-gradient-to-r from-[#8B5CF6] via-[#A78BFA] to-[#22D3EE] bg-clip-text text-transparent">
                    Cyber Defense
                  </span>
                </h1>
              </motion.div>

              <motion.p
                initial={{ opacity: 0, y: 12 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.5, delay: 0.12 }}
                className="mt-5 text-[#94A3B8] text-base sm:text-lg leading-relaxed max-w-xl"
              >
                Engineered like a real Security Operations Center. KROVEX pairs audit-log correlated Anti-Nuke,
                0–100 composite Anti-Raid scoring, and Fernet Vault recovery with a strict{" "}
                <span className="text-[#F8FAFC] font-medium">Server Owner-Only</span> dashboard.
              </motion.p>

              <motion.div
                initial={{ opacity: 0, y: 12 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.5, delay: 0.18 }}
                className="mt-8 flex flex-wrap items-center gap-3.5"
              >
                <a
                  href={INVITE_URL}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-2 px-5 py-3 rounded-xl bg-[#8B5CF6] hover:bg-[#7C3AED] text-white font-semibold transition shadow-[0_0_28px_rgba(139,92,246,0.4)]"
                >
                  Add to Discord <ArrowRight className="w-4 h-4" />
                </a>
                <Link
                  href="/dashboard"
                  className="inline-flex items-center gap-2 px-5 py-3 rounded-xl bg-[#101421] border border-slate-700 hover:border-[#22D3EE] text-[#F8FAFC] font-semibold transition"
                >
                  Open Owner Dashboard
                </Link>
                <Link
                  href="/features"
                  className="inline-flex items-center gap-1.5 px-3 py-3 text-sm text-[#94A3B8] hover:text-[#22D3EE] transition"
                >
                  Explore Capabilities <ArrowRight className="w-3.5 h-3.5" />
                </Link>
              </motion.div>

              {/* Architectural Verification Strip */}
              <div className="mt-9 pt-6 border-t border-slate-800/80 grid grid-cols-3 gap-4 text-xs">
                <div>
                  <div className="font-mono text-[#22D3EE] font-semibold">Least-Privilege</div>
                  <div className="text-[#94A3B8] mt-0.5">No Admin Bit (8)</div>
                </div>
                <div>
                  <div className="font-mono text-[#8B5CF6] font-semibold">AES-128-CBC</div>
                  <div className="text-[#94A3B8] mt-0.5">Fernet + SHA-256</div>
                </div>
                <div>
                  <div className="font-mono text-[#22C55E] font-semibold">Owner Verified</div>
                  <div className="text-[#94A3B8] mt-0.5">guild.owner === true</div>
                </div>
              </div>
            </div>

            {/* Right Column: Interactive Threat HUD Simulator */}
            <motion.div
              initial={{ opacity: 0, scale: 0.97 }}
              animate={{ opacity: 1, scale: 1 }}
              transition={{ duration: 0.55, delay: 0.1 }}
              className="lg:col-span-6"
            >
              <ThreatHudSimulator />
            </motion.div>
          </div>
        </section>

        {/* Interactive Staged Response Levels 0–4 */}
        <section className="max-w-6xl mx-auto px-6 pb-16">
          <div className="rounded-2xl border border-slate-800/90 bg-[#101421]/90 backdrop-blur-md p-6 md:p-8 shadow-2xl">
            <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 mb-6">
              <div>
                <div className="inline-flex items-center gap-1.5 text-xs font-mono uppercase tracking-wider text-[#22D3EE] mb-1">
                  <Zap className="w-3.5 h-3.5" /> Staged Response Engine
                </div>
                <h2 className="text-2xl font-bold text-[#F8FAFC]">Inspect Containment Levels 0–4</h2>
              </div>
              <div className="flex flex-wrap gap-2">
                {RESPONSE_LEVELS.map((r) => (
                  <button
                    key={r.lvl}
                    type="button"
                    onClick={() => setSelectedLevel(r.lvl)}
                    className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold border transition ${
                      selectedLevel === r.lvl
                        ? "bg-[#8B5CF6]/20 border-[#8B5CF6] text-[#F8FAFC] shadow-[0_0_16px_rgba(139,92,246,0.28)]"
                        : "bg-[#171D2E]/70 border-slate-800 text-[#94A3B8] hover:border-slate-700"
                    }`}
                  >
                    Level {r.lvl}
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
                transition={{ duration: 0.22 }}
                className="rounded-xl bg-[#080A12]/90 border border-slate-800 p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4"
              >
                <div className="space-y-1.5">
                  <div className="flex items-center gap-2.5 flex-wrap">
                    <span className="text-base font-semibold text-[#F8FAFC]">{activeSim.name}</span>
                    <span
                      className="text-[11px] font-medium px-2 py-0.5 rounded-full border"
                      style={{
                        color: activeSim.color,
                        borderColor: `${activeSim.color}40`,
                        backgroundColor: `${activeSim.color}15`,
                      }}
                    >
                      {activeSim.badge}
                    </span>
                  </div>
                  <p className="text-sm text-[#94A3B8]">{activeSim.desc}</p>
                </div>
                <div className="text-xs font-mono text-[#22D3EE] shrink-0 bg-[#171D2E] px-3 py-2 rounded-lg border border-slate-800">
                  Response Mode: L{activeSim.lvl}
                </div>
              </motion.div>
            </AnimatePresence>
          </div>
        </section>

        {/* Asymmetric Spotlight Bento Grid */}
        <section className="max-w-6xl mx-auto px-6 pb-16">
          <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3 mb-7">
            <div>
              <div className="text-xs font-mono uppercase tracking-wider text-[#8B5CF6] mb-1">
                VERIFIED SECURITY STACK
              </div>
              <h2 className="text-2xl sm:text-3xl font-bold text-[#F8FAFC]">
                Built for Real Threats, Not Decorative Badges
              </h2>
            </div>
            <Link
              href="/features"
              className="text-sm text-[#22D3EE] hover:underline inline-flex items-center gap-1"
            >
              Full feature matrix <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-6 gap-5">
            {/* Flagship Wide Bento Card */}
            <SpotlightCard className="md:col-span-4 p-6 flex flex-col justify-between">
              <div>
                <div className="flex items-center justify-between gap-3 mb-4">
                  <div className="w-11 h-11 rounded-xl bg-[#171D2E] border border-slate-700/80 flex items-center justify-center text-[#8B5CF6]">
                    <Shield className="w-5 h-5" />
                  </div>
                  <span className="text-[11px] font-mono px-2.5 py-1 rounded-full bg-[#8B5CF6]/15 border border-[#8B5CF6]/40 text-[#A78BFA]">
                    AUDIT-LOG CORRELATED
                  </span>
                </div>
                <h3 className="text-xl font-bold text-[#F8FAFC] mb-2">Anti-Nuke Engine (Levels 0–4)</h3>
                <p className="text-sm text-[#94A3B8] leading-relaxed max-w-xl">
                  Correlates channel deletions, role wipes, dangerous permission escalations, and rogue webhook
                  creation against Discord audit logs in real time with per-guild async locks.
                </p>
              </div>
              <div className="mt-6 grid grid-cols-3 gap-2.5 text-xs font-mono">
                <div className="rounded-lg bg-[#080A12]/80 border border-slate-800 px-3 py-2 text-[#22D3EE]">
                  Target Match
                </div>
                <div className="rounded-lg bg-[#080A12]/80 border border-slate-800 px-3 py-2 text-[#8B5CF6]">
                  Recency Window
                </div>
                <div className="rounded-lg bg-[#080A12]/80 border border-slate-800 px-3 py-2 text-[#22C55E]">
                  Safe Containment
                </div>
              </div>
            </SpotlightCard>

            {/* Vault Card */}
            <SpotlightCard className="md:col-span-2 p-6 flex flex-col justify-between">
              <div>
                <div className="w-11 h-11 rounded-xl bg-[#171D2E] border border-slate-700/80 flex items-center justify-center text-[#22D3EE] mb-4">
                  <Database className="w-5 h-5" />
                </div>
                <h3 className="text-lg font-bold text-[#F8FAFC] mb-2">Vault Disaster Recovery</h3>
                <p className="text-sm text-[#94A3B8] leading-relaxed">
                  Fernet AES-128-CBC + HMAC-SHA256 encrypted backups with fail-closed startup recovery and 6h delta
                  structure snapshots.
                </p>
              </div>
              <div className="mt-5 text-[11px] font-mono text-[#22C55E] bg-[#080A12]/80 border border-slate-800 rounded-lg px-3 py-2">
                SHA-256 Checksum Verified
              </div>
            </SpotlightCard>

            {/* Anti-Raid */}
            <SpotlightCard className="md:col-span-2 p-6">
              <div className="w-10 h-10 rounded-xl bg-[#171D2E] border border-slate-700/80 flex items-center justify-center text-[#F59E0B] mb-4">
                <Radar className="w-5 h-5" />
              </div>
              <h3 className="text-lg font-bold text-[#F8FAFC] mb-2">Composite Anti-Raid</h3>
              <p className="text-sm text-[#94A3B8] leading-relaxed">
                0–100 join risk scoring with SQLite channel-overwrite backups and automatic 15-minute unlockdown.
              </p>
            </SpotlightCard>

            {/* Phishing */}
            <SpotlightCard className="md:col-span-2 p-6">
              <div className="w-10 h-10 rounded-xl bg-[#171D2E] border border-slate-700/80 flex items-center justify-center text-[#22D3EE] mb-4">
                <Lock className="w-5 h-5" />
              </div>
              <h3 className="text-lg font-bold text-[#F8FAFC] mb-2">Zero-Day Phishing</h3>
              <p className="text-sm text-[#94A3B8] leading-relaxed">
                Detects Unicode homoglyphs, punycode lookalikes, shortened scam URLs, .exe/.ps1 payloads, and edit
                bypasses.
              </p>
            </SpotlightCard>

            {/* Least Privilege */}
            <SpotlightCard className="md:col-span-2 p-6">
              <div className="w-10 h-10 rounded-xl bg-[#171D2E] border border-slate-700/80 flex items-center justify-center text-[#8B5CF6] mb-4">
                <KeyRound className="w-5 h-5" />
              </div>
              <h3 className="text-lg font-bold text-[#F8FAFC] mb-2">Quarantine Guard</h3>
              <p className="text-sm text-[#94A3B8] leading-relaxed">
                Runs without Administrator (8) and auto-reapplies quarantine if removed by a compromised staff role.
              </p>
            </SpotlightCard>

            {/* Isolated Core Wide Strip */}
            <SpotlightCard className="md:col-span-6 p-5 flex flex-col md:flex-row md:items-center justify-between gap-4">
              <div className="flex items-start gap-4">
                <div className="w-10 h-10 rounded-xl bg-[#171D2E] border border-slate-700/80 flex items-center justify-center text-[#22D3EE] shrink-0">
                  <Music className="w-5 h-5" />
                </div>
                <div>
                  <h3 className="text-base font-bold text-[#F8FAFC]">Isolated All-in-One Core</h3>
                  <p className="text-sm text-[#94A3B8] mt-0.5">
                    Music V2 (Lavalink + FFmpeg), Moderation, Appeals, Tickets, and Economy run completely isolated from
                    the Security &amp; Vault engine.
                  </p>
                </div>
              </div>
              <Link
                href="/docs"
                className="shrink-0 inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-[#171D2E] border border-slate-700 hover:border-[#22D3EE] text-xs font-semibold text-[#F8FAFC] transition"
              >
                Read Architecture Docs <ArrowRight className="w-3.5 h-3.5" />
              </Link>
            </SpotlightCard>
          </div>
        </section>

        {/* Interactive 5-Pillar Defense Matrix */}
        <section className="max-w-6xl mx-auto px-6 pb-16">
          <div className="rounded-2xl border border-slate-800/90 bg-[#101421]/85 p-6 md:p-8">
            <div className="flex items-center gap-2 text-xs font-mono uppercase tracking-wider text-[#22D3EE] mb-2">
              <Layers className="w-3.5 h-3.5" /> 5-Pillar Defense Lifecycle
            </div>
            <h2 className="text-2xl font-bold text-[#F8FAFC] mb-6">Click Any Pillar to Inspect Guarantees</h2>

            <div className="grid grid-cols-2 sm:grid-cols-5 gap-2.5 mb-6">
              {PILLARS.map((p, idx) => {
                const isSelected = activePillar === idx;
                return (
                  <button
                    key={p.step}
                    type="button"
                    onClick={() => setActivePillar(idx)}
                    className={`text-left rounded-xl p-3.5 border transition ${
                      isSelected
                        ? "bg-[#171D2E] border-[#8B5CF6] shadow-[0_0_20px_rgba(139,92,246,0.22)]"
                        : "bg-[#080A12]/70 border-slate-800 hover:border-slate-700"
                    }`}
                  >
                    <div className="text-[11px] font-mono text-[#22D3EE]">{p.step}</div>
                    <div className="font-semibold text-sm text-[#F8FAFC] mt-0.5">{p.title}</div>
                    <div className="text-[11px] text-[#94A3B8] mt-0.5 truncate">{p.short}</div>
                  </button>
                );
              })}
            </div>

            <AnimatePresence mode="wait">
              <motion.div
                key={currentPillar.step}
                initial={{ opacity: 0, y: 6 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -6 }}
                transition={{ duration: 0.2 }}
                className="rounded-xl bg-[#080A12]/90 border border-slate-800 p-5 grid grid-cols-1 md:grid-cols-12 gap-5 items-center"
              >
                <div className="md:col-span-7">
                  <div className="flex items-center gap-2 text-xs font-mono text-[#8B5CF6] mb-1">
                    <Cpu className="w-3.5 h-3.5" /> PILLAR {currentPillar.step} // {currentPillar.title.toUpperCase()}
                  </div>
                  <p className="text-sm text-[#94A3B8] leading-relaxed">{currentPillar.desc}</p>
                </div>
                <div className="md:col-span-5 flex flex-wrap gap-2 md:justify-end">
                  {currentPillar.checks.map((c) => (
                    <span
                      key={c}
                      className="inline-flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg bg-[#171D2E] border border-slate-700/70 text-[#F8FAFC]"
                    >
                      <CheckCircle2 className="w-3.5 h-3.5 text-[#22C55E]" /> {c}
                    </span>
                  ))}
                </div>
              </motion.div>
            </AnimatePresence>
          </div>
        </section>

        {/* Interactive FAQ Accordion */}
        <section className="max-w-4xl mx-auto px-6 pb-20">
          <div className="text-center mb-8">
            <h2 className="text-2xl font-bold text-[#F8FAFC]">Frequently Asked Questions</h2>
            <p className="text-sm text-[#94A3B8] mt-1">
              Key architectural guarantees of KROVEX Security &amp; Owner-Only OAuth2.
            </p>
          </div>
          <div className="space-y-3">
            {FAQS.map((item, idx) => {
              const isOpen = openFaq === idx;
              return (
                <div
                  key={item.q}
                  className="rounded-xl border border-slate-800/90 bg-[#101421]/90 overflow-hidden"
                >
                  <button
                    type="button"
                    onClick={() => setOpenFaq(isOpen ? null : idx)}
                    className="w-full px-5 py-4 flex items-center justify-between gap-4 text-left"
                  >
                    <span className="text-sm font-semibold text-[#F8FAFC]">{item.q}</span>
                    <ChevronDown
                      className={`w-4 h-4 text-[#22D3EE] shrink-0 transition-transform duration-200 ${
                        isOpen ? "rotate-180" : ""
                      }`}
                    />
                  </button>
                  <AnimatePresence initial={false}>
                    {isOpen && (
                      <motion.div
                        initial={{ height: 0, opacity: 0 }}
                        animate={{ height: "auto", opacity: 1 }}
                        exit={{ height: 0, opacity: 0 }}
                        transition={{ duration: 0.22 }}
                        className="overflow-hidden"
                      >
                        <p className="px-5 pb-4 text-sm text-[#94A3B8] leading-relaxed border-t border-slate-800/60 pt-3">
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

      <footer className="border-t border-slate-800/80 py-8 text-center text-xs text-[#94A3B8]">
        <div className="max-w-6xl mx-auto px-6 flex flex-col sm:flex-row items-center justify-between gap-3">
          <span>KROVEX Security • Cyber Void Operations</span>
          <div className="flex items-center gap-5">
            <Link href="/features" className="hover:text-[#F8FAFC]">Features</Link>
            <Link href="/docs" className="hover:text-[#F8FAFC]">Documentation</Link>
            <Link href="/support" className="hover:text-[#F8FAFC]">Support</Link>
            <Link href="/dashboard" className="hover:text-[#22D3EE]">Owner Dashboard</Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
