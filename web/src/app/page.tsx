"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { motion, AnimatePresence } from "framer-motion";
import {
  ArrowRight,
  Check,
  Copy,
  ChevronDown,
  Lock,
  Unlock,
  Shield,
  Database,
  Radar,
  KeyRound,
  Music,
  Terminal,
  Hash,
} from "lucide-react";
import { API_BASE, INVITE_URL, apiFetch } from "@/lib/api";
import { PublicNavbar } from "@/components/PublicNavbar";
import { MagneticButton } from "@/components/MagneticButton";
import { SpotlightCard } from "@/components/SpotlightCard";
import { InviteCommandBuilder } from "@/components/InviteCommandBuilder";

type PreviewTab = "policies" | "overwrites" | "commands";

const LEVELS = [
  {
    lvl: 0,
    label: "Level 0 — Monitor",
    mode: "Passive",
    desc: "Records audit-log anomalies and incident evidence in SQLite without modifying roles or channels.",
  },
  {
    lvl: 1,
    label: "Level 1 — Alert",
    mode: "Advisory",
    desc: "Sends real-time alerts to your security log channel while respecting per-event action policies.",
  },
  {
    lvl: 2,
    label: "Level 2 — Safe Contain",
    mode: "Non-Destructive",
    desc: "Downgrades destructive ban/kick sanctions to temporary timeouts to eliminate false-positive bans.",
  },
  {
    lvl: 3,
    label: "Level 3 — Enforced",
    mode: "Default",
    desc: "Applies configured quarantine, timeout, kick, or ban actions after 15s audit-log correlation.",
  },
  {
    lvl: 4,
    label: "Level 4 — Lockdown",
    mode: "Emergency",
    desc: "Contains the actor, snapshots and locks public text channels, and notifies the server owner via DM.",
  },
];

const CHANNELS = [
  { name: "rules", prior: "Deny", readonly: true },
  { name: "announcements", prior: "Deny", readonly: true },
  { name: "general", prior: "Allow", readonly: false },
  { name: "media", prior: "Allow", readonly: false },
];

const COMMANDS = [
  { cmd: "/security status", note: "Inspect active protection modules and bot role hierarchy" },
  { cmd: "!securitylevel 3", note: "Set guild containment policy (0–4)" },
  { cmd: "/security lockdown", note: "Snapshot @everyone overwrites and lock text channels" },
  { cmd: "/security unlockdown", note: "Restore pre-lockdown overwrites without breaking #rules" },
  { cmd: "!vault diff", note: "Preview role & channel changes against the latest 6h snapshot" },
];

const CAPABILITIES = [
  {
    icon: Shield,
    title: "Audit-Log Anti-Nuke",
    meta: "15s correlation window",
    desc: "Verifies actor and target in Discord audit logs before acting on mass channel/role deletions, permission escalations, or rogue webhooks.",
  },
  {
    icon: Radar,
    title: "Composite Anti-Raid",
    meta: "0–100 join risk score",
    desc: "Scores incoming joins across account age, avatar, username patterns, and burst rate with automatic 15-minute lockdown expiry.",
  },
  {
    icon: Lock,
    title: "Phishing & Edit-Bypass Scan",
    meta: "6h feed refresh",
    desc: "Normalizes Unicode homoglyphs and punycode lookalikes, blocks executable payloads, and re-scans edited messages.",
  },
  {
    icon: Database,
    title: "Encrypted Vault Recovery",
    meta: "AES-128-CBC + SHA-256",
    desc: "Fernet-encrypted database backups with fail-closed startup verification and 6-hour delta structure snapshots.",
  },
  {
    icon: KeyRound,
    title: "Least-Privilege & Quarantine",
    meta: "Administrator = false",
    desc: "Invites with bitmask 1374690864374 and automatically re-applies quarantine roles if removed by a rogue moderator.",
  },
  {
    icon: Music,
    title: "Isolated Core Modules",
    meta: "Lavalink + FFmpeg",
    desc: "Music V2, Moderation cases, Appeals, Tickets, and Economy operate independently from the Security & Vault engine.",
  },
];

const FAQS = [
  {
    q: "Why is the web dashboard restricted to Server Owners only?",
    a: "If a moderator or administrator account is compromised, an attacker must not be able to disable anti-nuke or whitelist themselves from the web. KROVEX enforces guild.owner === true via Discord OAuth2.",
  },
  {
    q: "Does KROVEX require Discord Administrator permission?",
    a: "No. KROVEX uses least-privilege permissions (bitmask 1374690864374, Administrator = false). Place KROVEX's role above member and moderator roles in Server Settings → Roles.",
  },
  {
    q: "Will /security unlockdown alter read-only #rules or #announcements channels?",
    a: "No. Before locking, KROVEX saves each channel's existing @everyone send_messages overwrite in SQLite and restores that exact prior state on unlockdown.",
  },
  {
    q: "How are database backups and structure snapshots secured?",
    a: "Vault backups use Fernet AES-128-CBC + HMAC-SHA256 encryption with SHA-256 checksum verification. Structure snapshots run delta checks every 6 hours.",
  },
];

export default function HomePage() {
  const [apiOnline, setApiOnline] = useState<boolean | null>(null);
  const [tab, setTab] = useState<PreviewTab>("policies");
  const [selectedLevel, setSelectedLevel] = useState(3);
  const [lockdownPreview, setLockdownPreview] = useState(false);
  const [copiedCmd, setCopiedCmd] = useState<string | null>(null);
  const [openFaq, setOpenFaq] = useState<number | null>(0);

  useEffect(() => {
    apiFetch<{ status: string }>("/health").then((res) => {
      setApiOnline(res.ok);
    });
  }, []);

  const copyCommand = (cmd: string) => {
    navigator.clipboard?.writeText(cmd);
    setCopiedCmd(cmd);
    window.setTimeout(() => setCopiedCmd(null), 1500);
  };

  const activeLevel = LEVELS[selectedLevel];

  return (
    <div className="min-h-screen flex flex-col bg-[#080A12] text-[#F8FAFC]">
      <PublicNavbar />

      <main className="flex-1">
        {/* Split-Pane Above-the-Fold Hero + Interactive Console */}
        <section className="max-w-7xl mx-auto px-6 pt-12 pb-14 lg:pt-16 lg:pb-16">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-10 items-start">
            <div className="lg:col-span-5 lg:pt-4">
              <motion.div
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.35, ease: [0.16, 1, 0.3, 1] }}
                className="inline-flex items-center gap-2 px-2.5 py-1 rounded-full bg-[#101421] border border-slate-800 text-xs text-[#94A3B8] mb-5"
              >
                <span
                  className={`w-2 h-2 rounded-full ${
                    apiOnline === null
                      ? "bg-[#22D3EE] animate-pulse"
                      : apiOnline
                        ? "bg-[#22C55E]"
                        : "bg-[#F59E0B]"
                  }`}
                />
                {apiOnline === null
                  ? "Checking Render API..."
                  : apiOnline
                    ? "API Online • krovex-bot.onrender.com"
                    : `API Waking (${API_BASE})`}
              </motion.div>

              <motion.h1
                initial={{ opacity: 0, y: 12 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.45, delay: 0.05, ease: [0.16, 1, 0.3, 1] }}
                className="text-3xl sm:text-4xl xl:text-[44px] font-semibold tracking-tight text-[#F8FAFC] leading-[1.1]"
              >
                Discord server security, built for server owners.
              </motion.h1>

              <motion.p
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.45, delay: 0.11, ease: [0.16, 1, 0.3, 1] }}
                className="mt-4 text-[#94A3B8] text-sm sm:text-base leading-relaxed"
              >
                Audit-log correlated Anti-Nuke, 0–100 composite Anti-Raid scoring, and Fernet-encrypted Vault recovery.
                Managed strictly by the verified <span className="text-[#F8FAFC]">guild.owner</span> without granting
                Discord Administrator.
              </motion.p>

              <motion.div
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.45, delay: 0.17, ease: [0.16, 1, 0.3, 1] }}
                className="mt-7 flex flex-wrap items-center gap-2.5"
              >
                <MagneticButton>
                  <Link
                    href="/owner"
                    className="inline-flex items-center gap-2 px-4 py-2.5 rounded-lg bg-[#8B5CF6] hover:bg-[#7C3AED] hover:-translate-y-0.5 text-white text-sm font-medium transition"
                  >
                    Owner Portal <ArrowRight className="w-4 h-4" />
                  </Link>
                </MagneticButton>
                <MagneticButton>
                  <Link
                    href="/dashboard"
                    className="inline-flex items-center gap-2 px-4 py-2.5 rounded-lg bg-[#101421] border border-slate-700/90 hover:border-slate-500 hover:-translate-y-0.5 text-[#F8FAFC] text-sm font-medium transition"
                  >
                    Dashboard
                  </Link>
                </MagneticButton>
                <a
                  href={INVITE_URL}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1.5 px-3 py-2.5 text-sm text-[#94A3B8] hover:text-[#F8FAFC] transition"
                >
                  Add to Discord
                </a>
              </motion.div>

              <div className="mt-8 pt-5 border-t border-slate-800/80 grid grid-cols-3 gap-3 text-xs">
                <div>
                  <div className="font-mono text-[#22C55E]">guild.owner</div>
                  <div className="text-[#94A3B8] mt-0.5">Owner-Only OAuth2</div>
                </div>
                <div>
                  <div className="font-mono text-[#22D3EE]">Admin = false</div>
                  <div className="text-[#94A3B8] mt-0.5">Least-Privilege</div>
                </div>
                <div>
                  <div className="font-mono text-[#8B5CF6]">AES-128-CBC</div>
                  <div className="text-[#94A3B8] mt-0.5">Vault Recovery</div>
                </div>
              </div>
            </div>

            {/* Right Column: Authentic Interactive Console Preview */}
            <motion.div
              initial={{ opacity: 0, y: 16 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.5, delay: 0.2, ease: [0.16, 1, 0.3, 1] }}
              className="lg:col-span-7 rounded-xl border border-slate-800/90 bg-[#0D111C] shadow-2xl overflow-hidden"
            >
            {/* Window Header & Tabs */}
            <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 border-b border-slate-800/80 bg-[#101421]">
              <div className="flex items-center gap-2 text-xs text-[#94A3B8] font-mono">
                <span className="w-2.5 h-2.5 rounded-full bg-slate-700" />
                <span className="w-2.5 h-2.5 rounded-full bg-slate-700" />
                <span className="w-2.5 h-2.5 rounded-full bg-slate-700" />
                <span className="ml-2 text-[#F8FAFC]">krovex-console</span>
                <span className="text-slate-600">/</span>
                <span>owner-preview</span>
              </div>

              <div className="flex items-center gap-1 text-xs">
                {[
                  { id: "policies", label: "Response Levels (0–4)" },
                  { id: "overwrites", label: "Lockdown Overwrites" },
                  { id: "commands", label: "Commands" },
                ].map((item) => {
                  const active = tab === item.id;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => setTab(item.id as PreviewTab)}
                      className={`relative px-3 py-1.5 rounded-md transition-colors z-10 ${
                        active ? "text-[#F8FAFC] font-medium" : "text-[#94A3B8] hover:text-[#F8FAFC]"
                      }`}
                    >
                      {active && (
                        <motion.span
                          layoutId="preview-tab-pill"
                          transition={{ type: "spring", stiffness: 380, damping: 30 }}
                          className="absolute inset-0 rounded-md bg-[#171D2E] border border-slate-700 -z-10"
                        />
                      )}
                      {item.label}
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Tab Content */}
            <div className="p-6">
              <AnimatePresence mode="wait">
                {tab === "policies" && (
                  <motion.div
                    key="policies"
                    initial={{ opacity: 0, y: 4 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0, y: -4 }}
                    transition={{ duration: 0.16 }}
                    className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start"
                  >
                    <div className="lg:col-span-5 space-y-1.5">
                      {LEVELS.map((l) => {
                        const selected = selectedLevel === l.lvl;
                        return (
                          <button
                            key={l.lvl}
                            type="button"
                            onClick={() => setSelectedLevel(l.lvl)}
                            className={`relative w-full flex items-center justify-between px-3.5 py-2.5 rounded-lg text-left text-xs transition-colors z-10 ${
                              selected ? "text-[#F8FAFC]" : "text-[#94A3B8] hover:bg-[#101421]"
                            }`}
                          >
                            {selected && (
                              <motion.span
                                layoutId="level-active-pill"
                                transition={{ type: "spring", stiffness: 380, damping: 30 }}
                                className="absolute inset-0 rounded-lg bg-[#171D2E] border border-[#8B5CF6]/70 -z-10"
                              />
                            )}
                            <span className="font-medium">{l.label}</span>
                            <span className="font-mono text-[11px] text-[#94A3B8]">{l.mode}</span>
                          </button>
                        );
                      })}
                    </div>

                    <div className="lg:col-span-7 rounded-lg bg-[#080A12] border border-slate-800/90 p-5 space-y-4">
                      <div className="flex items-center justify-between border-b border-slate-800/80 pb-3">
                        <div>
                          <div className="text-xs font-mono text-[#22D3EE]">SELECTED POLICY</div>
                          <div className="text-base font-semibold text-[#F8FAFC] mt-0.5">{activeLevel.label}</div>
                        </div>
                        <span className="text-xs font-mono px-2.5 py-1 rounded bg-[#171D2E] border border-slate-700 text-[#F8FAFC]">
                          {activeLevel.mode}
                        </span>
                      </div>
                      <p className="text-sm text-[#94A3B8] leading-relaxed">{activeLevel.desc}</p>
                      <div className="space-y-1.5">
                        <div className="flex justify-between text-[11px] font-mono text-[#94A3B8]">
                          <span>Containment Strictness</span>
                          <span className="text-[#F8FAFC]">{(activeLevel.lvl + 1) * 20}%</span>
                        </div>
                        <div className="h-1.5 rounded-full bg-[#101421] overflow-hidden">
                          <motion.div
                            animate={{ width: `${(activeLevel.lvl + 1) * 20}%` }}
                            transition={{ duration: 0.35, ease: [0.22, 1, 0.36, 1] }}
                            className="h-full rounded-full bg-gradient-to-r from-[#8B5CF6] to-[#22D3EE]"
                          />
                        </div>
                      </div>
                      <div className="grid grid-cols-2 gap-3 pt-1 text-xs">
                        <div className="p-3 rounded-md bg-[#101421] border border-slate-800/80">
                          <div className="text-[#94A3B8]">Owner Access</div>
                          <div className="font-mono text-[#22C55E] mt-1">guild.owner === true</div>
                        </div>
                        <div className="p-3 rounded-md bg-[#101421] border border-slate-800/80">
                          <div className="text-[#94A3B8]">Permission Model</div>
                          <div className="font-mono text-[#F8FAFC] mt-1">Least-Privilege (No Admin)</div>
                        </div>
                      </div>
                    </div>
                  </motion.div>
                )}

                {tab === "overwrites" && (
                  <motion.div
                    key="overwrites"
                    initial={{ opacity: 0, y: 4 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0, y: -4 }}
                    transition={{ duration: 0.16 }}
                    className="space-y-4"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <p className="text-sm text-[#94A3B8]">
                        Toggle lockdown to see how SQLite overwrite snapshots protect read-only channels.
                      </p>
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => setLockdownPreview(true)}
                          className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-medium border transition ${
                            lockdownPreview
                              ? "bg-[#EF4444]/15 border-[#EF4444]/60 text-[#F8FAFC]"
                              : "bg-[#101421] border-slate-800 text-[#94A3B8] hover:text-[#F8FAFC]"
                          }`}
                        >
                          <Lock className="w-3.5 h-3.5" /> /security lockdown
                        </button>
                        <button
                          type="button"
                          onClick={() => setLockdownPreview(false)}
                          className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-medium border transition ${
                            !lockdownPreview
                              ? "bg-[#22C55E]/15 border-[#22C55E]/50 text-[#F8FAFC]"
                              : "bg-[#101421] border-slate-800 text-[#94A3B8] hover:text-[#F8FAFC]"
                          }`}
                        >
                          <Unlock className="w-3.5 h-3.5" /> /security unlockdown
                        </button>
                      </div>
                    </div>

                    <div className="rounded-lg border border-slate-800 overflow-hidden">
                      <table className="w-full text-left text-xs">
                        <thead className="bg-[#101421] text-[#94A3B8] font-mono border-b border-slate-800">
                          <tr>
                            <th className="px-4 py-2.5">Channel</th>
                            <th className="px-4 py-2.5">SQLite Snapshot (@everyone)</th>
                            <th className="px-4 py-2.5">Current State</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-800/80 bg-[#080A12]">
                          {CHANNELS.map((ch) => (
                            <tr key={ch.name}>
                              <td className="px-4 py-3 font-medium text-[#F8FAFC] flex items-center gap-1.5">
                                <Hash className="w-3.5 h-3.5 text-[#94A3B8]" /> {ch.name}
                              </td>
                              <td className="px-4 py-3 font-mono text-[#94A3B8]">
                                send_messages: {ch.prior}
                              </td>
                              <td className="px-4 py-3 font-mono">
                                {lockdownPreview ? (
                                  ch.readonly ? (
                                    <span className="text-[#22D3EE]">Preserved (Read-Only)</span>
                                  ) : (
                                    <span className="text-[#EF4444]">Locked (15m auto-unlock)</span>
                                  )
                                ) : ch.readonly ? (
                                  <span className="text-[#22D3EE]">Restored (Read-Only)</span>
                                ) : (
                                  <span className="text-[#22C55E]">Restored (Open)</span>
                                )}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </motion.div>
                )}

                {tab === "commands" && (
                  <motion.div
                    key="commands"
                    initial={{ opacity: 0, y: 4 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0, y: -4 }}
                    transition={{ duration: 0.16 }}
                    className="divide-y divide-slate-800/80 border border-slate-800 rounded-lg bg-[#080A12]"
                  >
                    {COMMANDS.map((item) => (
                      <div
                        key={item.cmd}
                        className="px-4 py-3 flex flex-wrap items-center justify-between gap-3"
                      >
                        <div className="flex items-center gap-3 min-w-0">
                          <Terminal className="w-4 h-4 text-[#8B5CF6] shrink-0" />
                          <code className="text-xs font-mono text-[#F8FAFC]">{item.cmd}</code>
                          <span className="text-xs text-[#94A3B8] hidden sm:inline">— {item.note}</span>
                        </div>
                        <button
                          type="button"
                          onClick={() => copyCommand(item.cmd)}
                          className="inline-flex items-center gap-1 text-xs text-[#94A3B8] hover:text-[#F8FAFC] px-2.5 py-1 rounded border border-slate-800 hover:border-slate-700 transition"
                        >
                          {copiedCmd === item.cmd ? (
                            <>
                              <Check className="w-3.5 h-3.5 text-[#22C55E]" /> Copied
                            </>
                          ) : (
                            <>
                              <Copy className="w-3.5 h-3.5" /> Copy
                            </>
                          )}
                        </button>
                      </div>
                    ))}
                  </motion.div>
                )}
              </AnimatePresence>
            </div>
          </motion.div>
          </div>
        </section>

        {/* Interactive Function, Permission & Command Builder */}
        <section className="max-w-7xl mx-auto px-6 pb-14">
          <InviteCommandBuilder />
        </section>

        {/* Asymmetric 2-Column Architecture + Sticky FAQ Split */}
        <section className="max-w-7xl mx-auto px-6 py-14 border-t border-slate-800/70">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-10 items-start">
            {/* Left 7 cols: Verified Security Architecture */}
            <div className="lg:col-span-7">
              <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3 mb-6">
                <div>
                  <h2 className="text-2xl font-semibold tracking-tight text-[#F8FAFC]">
                    Verified Security Architecture
                  </h2>
                  <p className="text-xs text-[#94A3B8] mt-1">
                    Backed by implemented bot modules and repeatable test suites.
                  </p>
                </div>
                <Link
                  href="/features"
                  className="text-xs text-[#22D3EE] hover:underline inline-flex items-center gap-1 shrink-0"
                >
                  Full specifications <ArrowRight className="w-3.5 h-3.5" />
                </Link>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 border-t border-l border-slate-800/80">
                {CAPABILITIES.map((cap, idx) => (
                  <motion.div
                    key={cap.title}
                    initial={{ opacity: 0, y: 10 }}
                    whileInView={{ opacity: 1, y: 0 }}
                    viewport={{ once: true, amount: 0.15 }}
                    transition={{ duration: 0.35, delay: idx * 0.04, ease: [0.16, 1, 0.3, 1] }}
                    className="border-r border-b border-slate-800/80"
                  >
                    <SpotlightCard className="p-5 h-full rounded-none border-0 bg-[#080A12] hover:bg-[#0D111C] transition-colors">
                      <div className="flex items-center justify-between gap-2 mb-3">
                        <cap.icon className="w-4 h-4 text-[#8B5CF6]" />
                        <span className="text-[11px] font-mono text-[#94A3B8]">{cap.meta}</span>
                      </div>
                      <h3 className="text-sm font-semibold text-[#F8FAFC] mb-1.5">{cap.title}</h3>
                      <p className="text-xs text-[#94A3B8] leading-relaxed">{cap.desc}</p>
                    </SpotlightCard>
                  </motion.div>
                ))}
              </div>
            </div>

            {/* Right 5 cols: Sticky FAQ */}
            <div className="lg:col-span-5 lg:sticky lg:top-20">
              <h2 className="text-2xl font-semibold text-[#F8FAFC] mb-6">Frequently Asked Questions</h2>
              <div className="divide-y divide-slate-800/80 border-y border-slate-800/80">
                {FAQS.map((item, idx) => {
                  const isOpen = openFaq === idx;
                  return (
                    <div key={item.q}>
                      <button
                        type="button"
                        onClick={() => setOpenFaq(isOpen ? null : idx)}
                        className="w-full py-3.5 flex items-center justify-between gap-4 text-left"
                      >
                        <span className="text-sm font-medium text-[#F8FAFC]">{item.q}</span>
                        <ChevronDown
                          className={`w-4 h-4 text-[#94A3B8] shrink-0 transition-transform duration-200 ${
                            isOpen ? "rotate-180 text-[#F8FAFC]" : ""
                          }`}
                        />
                      </button>
                      <AnimatePresence initial={false}>
                        {isOpen && (
                          <motion.div
                            initial={{ height: 0, opacity: 0 }}
                            animate={{ height: "auto", opacity: 1 }}
                            exit={{ height: 0, opacity: 0 }}
                            transition={{ duration: 0.18 }}
                            className="overflow-hidden"
                          >
                            <p className="pb-3.5 text-xs text-[#94A3B8] leading-relaxed">{item.a}</p>
                          </motion.div>
                        )}
                      </AnimatePresence>
                    </div>
                  );
                })}
              </div>
            </div>
          </div>
        </section>
      </main>

      <footer className="border-t border-slate-800/80 py-8 text-xs text-[#94A3B8]">
        <div className="max-w-6xl mx-auto px-6 flex flex-col sm:flex-row items-center justify-between gap-3">
          <span>KROVEX Security</span>
          <div className="flex items-center gap-6">
            <Link href="/features" className="hover:text-[#F8FAFC]">Architecture</Link>
            <Link href="/docs" className="hover:text-[#F8FAFC]">Documentation</Link>
            <Link href="/support" className="hover:text-[#F8FAFC]">Support</Link>
            <Link href="/dashboard" className="hover:text-[#F8FAFC]">Owner Dashboard</Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
