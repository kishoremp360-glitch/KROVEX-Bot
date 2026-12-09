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
  ScrollText,
  Ticket,
  Trophy,
  Mic,
  ArrowRight,
  Check,
  Copy,
  ChevronDown,
  Sparkles,
} from "lucide-react";
import { API_BASE, INVITE_URL, apiFetch } from "@/lib/api";
import { PublicNavbar } from "@/components/PublicNavbar";
import { SpotlightCard } from "@/components/SpotlightCard";
import { InviteCommandBuilder } from "@/components/InviteCommandBuilder";

const FEATURE_CARDS = [
  {
    icon: Shield,
    title: "Unbypassable Anti-Nuke",
    badge: "Levels 0–4",
    desc: "Protects your server around the clock from mass bans, channel wipes, role escalations, and rogue webhooks with 15s audit-log correlation.",
  },
  {
    icon: Radar,
    title: "Composite Anti-Raid & Lockdown",
    badge: "0–100 Risk Score",
    desc: "Scores incoming join waves across account age, avatar, and burst velocity, locking channels safely while backing up @everyone overwrites.",
  },
  {
    icon: Lock,
    title: "Automod & Anti-Phishing",
    badge: "Zero-Day Guard",
    desc: "Comprehensive filters to block spam, Unicode homoglyphs, punycode scam links, executable payloads, and message-edit bypasses.",
  },
  {
    icon: Gavel,
    title: "Powerful Moderation",
    badge: "Case Management",
    desc: "Full moderation suite (/ban, /tempban, /kick, /timeout, /warn, /case, /appeal) with persistent auto-unban and SQLite evidence retention.",
  },
  {
    icon: ScrollText,
    title: "Detailed Logging Ecosystem",
    badge: "Audit Trail",
    desc: "Tracks server actions precisely—including message edits/deletions, member joins/leaves, role updates, and security containment alerts.",
  },
  {
    icon: Music,
    title: "High Quality Music",
    badge: "Lavalink V2",
    desc: "Stream lag-free audio playback with queues, playlists, and custom filters, running completely isolated from your security engine.",
  },
  {
    icon: Ticket,
    title: "Tickets, Giveaways & Welcome",
    badge: "Community Suite",
    desc: "Customizable ticket support panels, automated giveaways, reaction roles, starboard highlights, and member welcome onboarding.",
  },
  {
    icon: Trophy,
    title: "Economy, Leveling & Minigames",
    badge: "Engagement",
    desc: "Built-in XP leveling, server economy & shop, social profiles, and interactive minigames to keep your community active.",
  },
  {
    icon: Mic,
    title: "Voice, OwnerVC & Vault",
    badge: "Owner Only",
    desc: "Join-to-create/owner voice controls paired with Fernet AES-128-CBC Vault backups, 6h snapshots, and strict guild.owner === true web access.",
  },
];

const COMMAND_CATEGORIES = {
  Security: [
    { cmd: "/security status", desc: "View active protection modules and bot role hierarchy" },
    { cmd: "!securitylevel <0-4>", desc: "Set containment level (0=Monitor, 4=Emergency Lockdown)" },
    { cmd: "/security lockdown", desc: "Back up @everyone overwrites and lock text channels" },
    { cmd: "/security unlockdown", desc: "Restore prior overwrites without breaking #rules" },
    { cmd: "/security audit", desc: "Verify least-privilege permissions and role position" },
  ],
  Moderation: [
    { cmd: "/ban @user [reason]", desc: "Ban a member and record a moderation case" },
    { cmd: "/tempban @user 7d [reason]", desc: "Temporary ban with persistent automatic unban" },
    { cmd: "/timeout @user 10m [reason]", desc: "Timeout a member with case ID tracking" },
    { cmd: "/case <id>", desc: "Inspect moderation case evidence and moderator" },
    { cmd: "/appeal", desc: "Submit or review a moderation appeal" },
  ],
  "Vault & Logs": [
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
  "Community & Utility": [
    { cmd: "/ticket setup", desc: "Configure ticket support panels for your server" },
    { cmd: "/giveaway start", desc: "Launch an automated server giveaway" },
    { cmd: "/reactionrole", desc: "Set up self-assignable reaction roles" },
    { cmd: "/welcome", desc: "Customize member welcome messages & onboarding" },
  ],
  "Economy & Fun": [
    { cmd: "/balance", desc: "Check your server economy balance" },
    { cmd: "/shop", desc: "Browse and purchase server economy items" },
    { cmd: "/rank", desc: "View your XP level and server leaderboard rank" },
    { cmd: "/minigames", desc: "Play interactive Discord minigames" },
  ],
} as const;

type CmdCat = keyof typeof COMMAND_CATEGORIES;

const FAQS = [
  {
    q: "Who can use the KROVEX Web Dashboard & Owner Portal?",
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
  {
    q: "Do Music, Economy, and Tickets affect Anti-Nuke performance?",
    a: "No. KROVEX isolates Music V2 (Lavalink + FFmpeg), Economy, Tickets, and Giveaways from the Security & Vault engine so protection stays fast under heavy server load.",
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
        {/* Clean Centered Hero */}
        <section className="max-w-5xl mx-auto px-6 pt-16 pb-14 sm:pt-24 sm:pb-16 text-center">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-[#101421] border border-slate-800 text-xs text-[#94A3B8] mb-6">
            <Sparkles className="w-3.5 h-3.5 text-[#8B5CF6]" />
            <span>KROVEX Security V3 • Multipurpose &amp; Owner-Only</span>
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
                    ? "bg-[#22D3EE]"
                    : apiOnline
                      ? "bg-[#22C55E]"
                      : "bg-[#F59E0B]"
                }`}
              />
              {apiOnline === null ? "Checking API" : apiOnline ? "Online" : `Waking (${API_BASE})`}
            </span>
          </div>

          <h1 className="text-4xl sm:text-5xl lg:text-6xl font-bold tracking-tight text-[#F8FAFC] leading-[1.08]">
            The Fastest Anti-Nuke &amp;{" "}
            <span className="text-[#8B5CF6]">Multipurpose</span> Discord Bot
          </h1>

          <p className="mt-5 text-[#94A3B8] text-base sm:text-lg max-w-2xl mx-auto leading-relaxed">
            The ultimate all-in-one Discord bot engineered for modern servers—combining unbypassable Anti-Nuke,
            Automod, Moderation, Detailed Logging, High Quality Music, Tickets, Giveaways, and Economy with an
            Owner-Only Dashboard.
          </p>

          <div className="mt-8 flex flex-wrap items-center justify-center gap-3.5">
            <a
              href={INVITE_URL}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-2 px-6 py-3 rounded-xl bg-[#8B5CF6] hover:bg-[#7C3AED] text-white text-sm font-semibold transition"
            >
              Invite KROVEX <ArrowRight className="w-4 h-4" />
            </a>
            <Link
              href="/owner"
              className="inline-flex items-center gap-2 px-6 py-3 rounded-xl bg-[#101421] border border-slate-700 hover:border-[#22D3EE] text-[#F8FAFC] text-sm font-semibold transition"
            >
              <Lock className="w-4 h-4 text-[#22D3EE]" /> Owner Portal &amp; Dashboard
            </Link>
            <a
              href="#commands"
              className="inline-flex items-center px-4 py-3 text-sm font-medium text-[#94A3B8] hover:text-[#F8FAFC] transition"
            >
              Browse Commands
            </a>
          </div>
        </section>

        {/* Everything Your Server Needs (9 Feature Cards Grid) */}
        <section className="max-w-6xl mx-auto px-6 py-12">
          <div className="text-center mb-10">
            <h2 className="text-2xl sm:text-3xl font-bold text-[#F8FAFC]">
              Everything Your Server Needs
            </h2>
            <p className="text-sm text-[#94A3B8] mt-2">
              All core security, moderation, logging, music, and community utilities in one verified bot.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
            {FEATURE_CARDS.map((card) => (
              <SpotlightCard
                key={card.title}
                className="p-6 h-full rounded-xl border border-slate-800/90 bg-[#0D111C] hover:border-[#8B5CF6]/50 transition"
              >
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
              Select a category and click any command to copy and run it in Discord.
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
                  className={`px-4 py-2 rounded-lg text-xs font-semibold transition ${
                    active
                      ? "bg-[#8B5CF6] text-white"
                      : "text-[#94A3B8] hover:text-[#F8FAFC] bg-[#101421] border border-slate-800"
                  }`}
                >
                  {cat}
                </button>
              );
            })}
          </div>

          <div className="rounded-xl border border-slate-800 bg-[#0D111C] divide-y divide-slate-800/80 overflow-hidden">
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
          <span>KROVEX Security • Owner-Only Discord Protection &amp; Multipurpose Bot</span>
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
