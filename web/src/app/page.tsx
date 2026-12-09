"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { motion, AnimatePresence } from "framer-motion";
import {
  Shield,
  Radar,
  Lock,
  Database,
  Music,
  Gavel,
  ArrowRight,
  Check,
  Copy,
  ChevronDown,
  Sparkles,
} from "lucide-react";
import { API_BASE, INVITE_URL, apiFetch } from "@/lib/api";
import { PublicNavbar } from "@/components/PublicNavbar";
import { MagneticButton } from "@/components/MagneticButton";
import { SpotlightCard } from "@/components/SpotlightCard";
import { InviteCommandBuilder } from "@/components/InviteCommandBuilder";

const FEATURE_CARDS = [
  {
    icon: Shield,
    title: "Unbypassable Anti-Nuke",
    badge: "Levels 0–4",
    desc: "Stops mass channel/role deletions, permission escalations, and rogue webhooks with 15s audit-log correlation.",
  },
  {
    icon: Radar,
    title: "Composite Anti-Raid",
    badge: "0–100 Risk Score",
    desc: "Detects coordinated join waves and locks channels safely while backing up @everyone overwrites in SQLite.",
  },
  {
    icon: Lock,
    title: "Automod & Anti-Phishing",
    badge: "Zero-Day Guard",
    desc: "Blocks Unicode homoglyphs, punycode scam links, dangerous executables, and message-edit bypasses.",
  },
  {
    icon: Gavel,
    title: "Powerful Moderation",
    badge: "Case Logging",
    desc: "Full moderation suite (/ban, /tempban, /kick, /timeout, /warn, /case, /appeal) with evidence retention.",
  },
  {
    icon: Music,
    title: "High Quality Music",
    badge: "Lavalink V2",
    desc: "Lag-free audio playback with playlists and filters, completely isolated from your security modules.",
  },
  {
    icon: Database,
    title: "Vault & Owner Console",
    badge: "Owner Only",
    desc: "Fernet AES-128-CBC encrypted backups, 6h snapshots, and strict guild.owner === true dashboard access.",
  },
];

const COMMAND_CATEGORIES = {
  Security: [
    { cmd: "/security status", desc: "View active protection modules and role hierarchy" },
    { cmd: "!securitylevel <0-4>", desc: "Set containment level (0=Monitor, 4=Emergency Lockdown)" },
    { cmd: "/security lockdown", desc: "Back up @everyone overwrites and lock text channels" },
    { cmd: "/security unlockdown", desc: "Restore prior overwrites without breaking #rules" },
    { cmd: "/security audit", desc: "Check least-privilege permissions and role placement" },
  ],
  Moderation: [
    { cmd: "/ban @user [reason]", desc: "Ban a member and record a moderation case" },
    { cmd: "/tempban @user 7d [reason]", desc: "Temporary ban with persistent automatic unban" },
    { cmd: "/timeout @user 10m [reason]", desc: "Timeout a member with case ID tracking" },
    { cmd: "/case <id>", desc: "Inspect moderation case evidence and moderator" },
    { cmd: "/appeal", desc: "Submit or review a moderation appeal" },
  ],
  Vault: [
    { cmd: "!vault snapshot", desc: "Capture guild roles & channels structure snapshot" },
    { cmd: "!vault diff", desc: "Preview live differences against the latest 6h snapshot" },
    { cmd: "!securityincident view <id>", desc: "Inspect incident evidence and timeline" },
    { cmd: "!securityincident ack <id>", desc: "Acknowledge an active security incident" },
  ],
  Music: [
    { cmd: "/play <query|url>", desc: "Play tracks or playlists via Lavalink V2" },
    { cmd: "/queue", desc: "View upcoming tracks in the server queue" },
    { cmd: "/skip", desc: "Skip the currently playing track" },
    { cmd: "/stop", desc: "Stop playback and clear the queue" },
  ],
} as const;

type CmdCat = keyof typeof COMMAND_CATEGORIES;

const FAQS = [
  {
    q: "Who can use the KROVEX Web Dashboard?",
    a: "Only the verified Discord Server Owner (guild.owner === true). Administrators and moderators are strictly blocked from accessing or modifying security policies on the web.",
  },
  {
    q: "Does KROVEX require Discord Administrator permission?",
    a: "No. KROVEX invites with least-privilege permissions (bitmask 1374690864374, Administrator = false). Just place KROVEX's role above member and moderator roles.",
  },
  {
    q: "Will /security unlockdown break my #rules or #announcements channels?",
    a: "No. KROVEX snapshots each channel's existing @everyone send_messages overwrite in SQLite before locking and restores the exact prior state on unlockdown.",
  },
  {
    q: "Can I choose which permissions and functions KROVEX uses?",
    a: "Yes. Use the Function & Permission Builder on this page or on /owner to select your modules, customize Discord permissions, and generate your exact OAuth2 invite link.",
  },
];

export default function HomePage() {
  const [apiOnline, setApiOnline] = useState<boolean | null>(null);
  const [cmdCat, setCmdCat] = useState<CmdCat>("Security");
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
    window.setTimeout(() => setCopiedCmd(null), 1400);
  };

  return (
    <div className="min-h-screen flex flex-col bg-[#080A12] text-[#F8FAFC] cyber-grid">
      <PublicNavbar />

      <main className="flex-1">
        {/* Zynrax-Style Clean Centered Hero */}
        <section className="max-w-5xl mx-auto px-6 pt-16 pb-14 sm:pt-24 sm:pb-16 text-center">
          <motion.div
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.35, ease: [0.16, 1, 0.3, 1] }}
            className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-[#101421] border border-slate-800 text-xs text-[#94A3B8] mb-6"
          >
            <Sparkles className="w-3.5 h-3.5 text-[#8B5CF6]" />
            <span>KROVEX Security V3 • Owner-Only Control Plane</span>
            <span className="text-slate-700">|</span>
            <span
              className={`inline-flex items-center gap-1.5 ${
                apiOnline === null
                  ? "text-[#22D3EE]"
                  : apiOnline
                    ? "text-[#22C55E]"
                    : "text-[#F59E0B]"
              }`}
            >
              <span
                className={`w-1.5 h-1.5 rounded-full ${
                  apiOnline === null
                    ? "bg-[#22D3EE] animate-pulse"
                    : apiOnline
                      ? "bg-[#22C55E]"
                      : "bg-[#F59E0B]"
                }`}
              />
              {apiOnline === null ? "Checking API" : apiOnline ? "Online" : `Waking (${API_BASE})`}
            </span>
          </motion.div>

          <motion.h1
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.42, delay: 0.05, ease: [0.16, 1, 0.3, 1] }}
            className="text-4xl sm:text-5xl lg:text-6xl font-bold tracking-tight text-[#F8FAFC] leading-[1.08]"
          >
            The Fastest Anti-Nuke &amp;{" "}
            <span className="text-[#8B5CF6]">Multipurpose</span> Discord Bot
          </motion.h1>

          <motion.p
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.42, delay: 0.1, ease: [0.16, 1, 0.3, 1] }}
            className="mt-5 text-[#94A3B8] text-base sm:text-lg max-w-2xl mx-auto leading-relaxed"
          >
            Protect your community with unbypassable Anti-Nuke, composite Anti-Raid lockdown, encrypted Vault
            recovery, Moderation, and High Quality Music—managed strictly by the Discord Server Owner.
          </motion.p>

          <motion.div
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.42, delay: 0.16, ease: [0.16, 1, 0.3, 1] }}
            className="mt-8 flex flex-wrap items-center justify-center gap-3.5"
          >
            <MagneticButton>
              <a
                href={INVITE_URL}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-2 px-6 py-3 rounded-xl bg-[#8B5CF6] hover:bg-[#7C3AED] hover:-translate-y-0.5 text-white text-sm font-semibold transition"
              >
                Invite KROVEX <ArrowRight className="w-4 h-4" />
              </a>
            </MagneticButton>
            <MagneticButton>
              <Link
                href="/owner"
                className="inline-flex items-center gap-2 px-6 py-3 rounded-xl bg-[#101421] border border-slate-700 hover:border-[#22D3EE] hover:-translate-y-0.5 text-[#F8FAFC] text-sm font-semibold transition"
              >
                <Lock className="w-4 h-4 text-[#22D3EE]" /> Owner Portal &amp; Dashboard
              </Link>
            </MagneticButton>
            <a
              href="#commands"
              className="inline-flex items-center px-4 py-3 text-sm font-medium text-[#94A3B8] hover:text-[#F8FAFC] transition"
            >
              Browse Commands
            </a>
          </motion.div>
        </section>

        {/* Everything Your Server Needs (6 Feature Cards Grid) */}
        <section className="max-w-6xl mx-auto px-6 py-12">
          <div className="text-center mb-10">
            <h2 className="text-2xl sm:text-3xl font-bold text-[#F8FAFC]">
              Everything Your Server Needs
            </h2>
            <p className="text-sm text-[#94A3B8] mt-2">
              Engineered for speed, least-privilege permissions, and zero false-positive damage.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
            {FEATURE_CARDS.map((card, idx) => (
              <motion.div
                key={card.title}
                initial={{ opacity: 0, y: 12 }}
                whileInView={{ opacity: 1, y: 0 }}
                viewport={{ once: true, amount: 0.15 }}
                transition={{ duration: 0.38, delay: idx * 0.04, ease: [0.16, 1, 0.3, 1] }}
              >
                <SpotlightCard className="p-6 h-full rounded-xl border border-slate-800/90 bg-[#0D111C] hover:border-[#8B5CF6]/50 transition">
                  <div className="flex items-center justify-between gap-2 mb-4">
                    <div className="w-10 h-10 rounded-lg bg-[#171D2E] border border-slate-800 flex items-center justify-center text-[#8B5CF6]">
                      <card.icon className="w-5 h-5" />
                    </div>
                    <span className="text-[11px] font-mono px-2.5 py-0.5 rounded-full bg-[#101421] border border-slate-800 text-[#22D3EE]">
                      {card.badge}
                    </span>
                  </div>
                  <h3 className="text-base font-semibold text-[#F8FAFC] mb-2">{card.title}</h3>
                  <p className="text-sm text-[#94A3B8] leading-relaxed">{card.desc}</p>
                </SpotlightCard>
              </motion.div>
            ))}
          </div>
        </section>

        {/* Server Owner Function, Permission & Command Builder */}
        <section className="max-w-6xl mx-auto px-6 py-10">
          <InviteCommandBuilder />
        </section>

        {/* Interactive Commands Directory */}
        <section id="commands" className="max-w-5xl mx-auto px-6 py-12">
          <div className="text-center mb-7">
            <h2 className="text-2xl sm:text-3xl font-bold text-[#F8FAFC]">Commands Directory</h2>
            <p className="text-sm text-[#94A3B8] mt-1.5">
              Click any command to copy and run it in Discord.
            </p>
          </div>

          <div className="flex flex-wrap justify-center gap-2 mb-6">
            {(Object.keys(COMMAND_CATEGORIES) as CmdCat[]).map((cat) => {
              const active = cmdCat === cat;
              return (
                <button
                  key={cat}
                  type="button"
                  onClick={() => setCmdCat(cat)}
                  className={`relative px-4 py-2 rounded-lg text-xs font-semibold transition z-10 ${
                    active ? "text-[#F8FAFC]" : "text-[#94A3B8] hover:text-[#F8FAFC] bg-[#101421]"
                  }`}
                >
                  {active && (
                    <motion.span
                      layoutId="cmd-cat-pill"
                      transition={{ type: "spring", stiffness: 380, damping: 30 }}
                      className="absolute inset-0 rounded-lg bg-[#8B5CF6] -z-10"
                    />
                  )}
                  {cat}
                </button>
              );
            })}
          </div>

          <div className="rounded-xl border border-slate-800 bg-[#0D111C] divide-y divide-slate-800/80 overflow-hidden">
            <AnimatePresence mode="wait">
              <motion.div
                key={cmdCat}
                initial={{ opacity: 0, y: 4 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -4 }}
                transition={{ duration: 0.16 }}
                className="divide-y divide-slate-800/80"
              >
                {COMMAND_CATEGORIES[cmdCat].map((item) => (
                  <div
                    key={item.cmd}
                    className="px-5 py-3.5 flex flex-wrap items-center justify-between gap-3 hover:bg-[#101421]/60 transition-colors"
                  >
                    <div className="min-w-0">
                      <code className="text-xs sm:text-sm font-mono text-[#22D3EE]">{item.cmd}</code>
                      <p className="text-xs text-[#94A3B8] mt-0.5">{item.desc}</p>
                    </div>
                    <button
                      type="button"
                      onClick={() => copyCommand(item.cmd)}
                      className="shrink-0 inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#171D2E] border border-slate-700 text-xs text-[#F8FAFC] hover:border-[#22D3EE] transition"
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
            </AnimatePresence>
          </div>
        </section>

        {/* FAQ */}
        <section className="max-w-4xl mx-auto px-6 py-12">
          <h2 className="text-2xl font-bold text-[#F8FAFC] text-center mb-7">
            Frequently Asked Questions
          </h2>
          <div className="divide-y divide-slate-800/80 border-y border-slate-800/80">
            {FAQS.map((item, idx) => {
              const isOpen = openFaq === idx;
              return (
                <div key={item.q}>
                  <button
                    type="button"
                    onClick={() => setOpenFaq(isOpen ? null : idx)}
                    className="w-full py-4 flex items-center justify-between gap-4 text-left"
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
                        transition={{ duration: 0.16 }}
                        className="overflow-hidden"
                      >
                        <p className="pb-4 text-sm text-[#94A3B8] leading-relaxed">{item.a}</p>
                      </motion.div>
                    )}
                  </AnimatePresence>
                </div>
              );
            })}
          </div>
        </section>
      </main>

      <footer className="border-t border-slate-800/80 py-8 text-xs text-[#94A3B8]">
        <div className="max-w-6xl mx-auto px-6 flex flex-col sm:flex-row items-center justify-between gap-3">
          <span>KROVEX Security • Owner-Only Discord Protection</span>
          <div className="flex items-center gap-5">
            <Link href="/owner" className="hover:text-[#F8FAFC]">Owner Portal</Link>
            <Link href="/features" className="hover:text-[#F8FAFC]">Features</Link>
            <Link href="/docs" className="hover:text-[#F8FAFC]">Docs</Link>
            <Link href="/support" className="hover:text-[#F8FAFC]">Support</Link>
            <Link href="/dashboard" className="hover:text-[#22D3EE]">Dashboard</Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
