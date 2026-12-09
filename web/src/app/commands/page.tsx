"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import { motion, AnimatePresence } from "framer-motion";
import { Check, Copy, Search, Terminal, ArrowRight, Lock } from "lucide-react";
import { PublicNavbar } from "@/components/PublicNavbar";

interface CommandDef {
  category: "Security" | "Moderation" | "Vault & Logs" | "Music" | "Community & Utility" | "Economy & Fun";
  cmd: string;
  perm: string;
  desc: string;
}

const ALL_COMMANDS: CommandDef[] = [
  { category: "Security", cmd: "/security status", perm: "View Audit Log", desc: "View active protection modules and bot role hierarchy" },
  { category: "Security", cmd: "!securitylevel <0-4>", perm: "Server Owner", desc: "Set containment level (0=Monitor, 4=Emergency Lockdown)" },
  { category: "Security", cmd: "/security lockdown", perm: "Manage Channels", desc: "Back up @everyone overwrites and lock text channels" },
  { category: "Security", cmd: "/security unlockdown", perm: "Manage Channels", desc: "Restore prior overwrites without breaking #rules" },
  { category: "Security", cmd: "/security audit", perm: "View Audit Log", desc: "Verify least-privilege permissions and role position" },
  { category: "Security", cmd: "!antiphishing enable", perm: "Manage Messages", desc: "Enable homoglyph, punycode, and edit-bypass scanning" },

  { category: "Moderation", cmd: "/ban @user [reason]", perm: "Ban Members", desc: "Ban a member and record a moderation case" },
  { category: "Moderation", cmd: "/tempban @user 7d [reason]", perm: "Ban Members", desc: "Temporary ban with persistent automatic unban" },
  { category: "Moderation", cmd: "/kick @user [reason]", perm: "Kick Members", desc: "Kick a member with SQLite case tracking" },
  { category: "Moderation", cmd: "/timeout @user 10m [reason]", perm: "Timeout Members", desc: "Timeout a member with case ID tracking" },
  { category: "Moderation", cmd: "/warn @user [reason]", perm: "Moderate Members", desc: "Issue a tracked moderation warning" },
  { category: "Moderation", cmd: "/case <id>", perm: "Moderate Members", desc: "Inspect moderation case evidence and moderator" },
  { category: "Moderation", cmd: "/appeal", perm: "Everyone", desc: "Submit or review a moderation appeal" },

  { category: "Vault & Logs", cmd: "!vault snapshot", perm: "Manage Channels + Roles", desc: "Capture guild roles & channels structure snapshot" },
  { category: "Vault & Logs", cmd: "!vault diff", perm: "View Audit Log", desc: "Preview live differences against the latest 6h snapshot" },
  { category: "Vault & Logs", cmd: "!securityincident view <id>", perm: "Manage Roles", desc: "Inspect incident evidence and timeline" },
  { category: "Vault & Logs", cmd: "!securityincident ack <id>", perm: "Manage Roles", desc: "Acknowledge an active security incident" },
  { category: "Vault & Logs", cmd: "/logs setup", perm: "Manage Channels", desc: "Configure logging channels for server events and audits" },

  { category: "Music", cmd: "/play <query|url>", perm: "Connect + Speak", desc: "Play tracks or playlists via Lavalink V2" },
  { category: "Music", cmd: "/queue", perm: "Send Messages", desc: "View upcoming tracks in the server queue" },
  { category: "Music", cmd: "/skip", perm: "Connect", desc: "Skip the currently playing track" },
  { category: "Music", cmd: "/stop", perm: "Connect", desc: "Stop playback and clear the queue" },

  { category: "Community & Utility", cmd: "/ticket setup", perm: "Manage Channels", desc: "Configure ticket support panels for your server" },
  { category: "Community & Utility", cmd: "/giveaway start", perm: "Manage Messages", desc: "Launch an automated server giveaway" },
  { category: "Community & Utility", cmd: "/reactionrole", perm: "Manage Roles", desc: "Set up self-assignable reaction roles" },
  { category: "Community & Utility", cmd: "/welcome", perm: "Manage Channels", desc: "Customize member welcome messages & onboarding" },
  { category: "Community & Utility", cmd: "/ownervc", perm: "Manage Channels", desc: "Configure temporary/custom voice channel controls" },

  { category: "Economy & Fun", cmd: "/balance", perm: "Everyone", desc: "Check your server economy balance" },
  { category: "Economy & Fun", cmd: "/shop", perm: "Everyone", desc: "Browse and purchase server economy items" },
  { category: "Economy & Fun", cmd: "/rank", perm: "Everyone", desc: "View your XP level and server leaderboard rank" },
  { category: "Economy & Fun", cmd: "/minigames", perm: "Everyone", desc: "Play interactive Discord minigames" },
];

const CATEGORIES = [
  "All",
  "Security",
  "Moderation",
  "Vault & Logs",
  "Music",
  "Community & Utility",
  "Economy & Fun",
] as const;

export default function CommandsPage() {
  const [selectedCat, setSelectedCat] = useState<(typeof CATEGORIES)[number]>("All");
  const [query, setQuery] = useState("");
  const [copiedCmd, setCopiedCmd] = useState<string | null>(null);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return ALL_COMMANDS.filter((item) => {
      if (selectedCat !== "All" && item.category !== selectedCat) return false;
      if (!q) return true;
      return (
        item.cmd.toLowerCase().includes(q) ||
        item.desc.toLowerCase().includes(q) ||
        item.category.toLowerCase().includes(q)
      );
    });
  }, [selectedCat, query]);

  const copyCommand = (cmd: string) => {
    navigator.clipboard?.writeText(cmd);
    setCopiedCmd(cmd);
    window.setTimeout(() => setCopiedCmd(null), 1400);
  };

  return (
    <div className="min-h-screen flex flex-col bg-[#080A12] text-[#F8FAFC] cyber-grid">
      <PublicNavbar />

      <main className="flex-1 max-w-6xl w-full mx-auto px-6 py-12 space-y-8">
        <div className="flex flex-col md:flex-row md:items-end justify-between gap-4 border-b border-slate-800/80 pb-6">
          <div>
            <div className="inline-flex items-center gap-1.5 text-xs font-mono text-[#22D3EE] uppercase mb-2">
              <Terminal className="w-3.5 h-3.5" /> Commands Directory
            </div>
            <h1 className="text-3xl sm:text-4xl font-bold text-[#F8FAFC]">
              All KROVEX Discord Commands
            </h1>
            <p className="text-sm text-[#94A3B8] mt-2">
              Search by command or category, then copy and run directly inside your Discord server.
            </p>
          </div>
          <Link
            href="/owner"
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-[#8B5CF6] hover:bg-[#7C3AED] text-white text-xs font-semibold transition shrink-0"
          >
            <Lock className="w-3.5 h-3.5" /> Configure Permissions in Owner Portal <ArrowRight className="w-3.5 h-3.5" />
          </Link>
        </div>

        {/* Search & Category Filters */}
        <div className="flex flex-col lg:flex-row gap-4 lg:items-center justify-between">
          <div className="flex flex-wrap gap-1.5">
            {CATEGORIES.map((cat) => {
              const active = selectedCat === cat;
              return (
                <button
                  key={cat}
                  type="button"
                  onClick={() => setSelectedCat(cat)}
                  className={`relative px-3 py-1.5 rounded-lg text-xs font-medium transition z-10 ${
                    active
                      ? "text-white"
                      : "bg-[#101421] border border-slate-800 text-[#94A3B8] hover:text-[#F8FAFC]"
                  }`}
                >
                  {active && (
                    <motion.span
                      layoutId="commands-cat-pill"
                      transition={{ type: "spring", stiffness: 380, damping: 30 }}
                      className="absolute inset-0 rounded-lg bg-[#8B5CF6] -z-10"
                    />
                  )}
                  {cat}
                </button>
              );
            })}
          </div>

          <div className="relative w-full lg:w-72">
            <Search className="w-4 h-4 text-[#94A3B8] absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search commands..."
              className="w-full pl-9 pr-3 py-2 rounded-lg bg-[#101421] border border-slate-800 text-xs text-[#F8FAFC] placeholder:text-slate-500 focus:outline-none focus:border-[#22D3EE]"
            />
          </div>
        </div>

        {/* Commands List */}
        <div className="rounded-xl border border-slate-800 bg-[#0D111C] divide-y divide-slate-800/80 overflow-hidden">
          <AnimatePresence initial={false}>
            {filtered.map((item) => (
              <motion.div
                key={item.cmd}
                layout
                initial={{ opacity: 0, y: 4 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -4 }}
                transition={{ duration: 0.16 }}
                className="px-5 py-3.5 flex flex-wrap items-center justify-between gap-3 hover:bg-[#101421]/60 transition-colors"
              >
              <div className="min-w-0 space-y-0.5">
                <div className="flex flex-wrap items-center gap-2">
                  <code className="text-xs sm:text-sm font-mono text-[#22D3EE]">{item.cmd}</code>
                  <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-[#171D2E] text-[#94A3B8]">
                    {item.category}
                  </span>
                </div>
                <p className="text-xs text-[#94A3B8]">{item.desc}</p>
                <div className="text-[11px] font-mono text-slate-500">Requires: {item.perm}</div>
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
            </motion.div>
            ))}
          </AnimatePresence>
          {filtered.length === 0 && (
            <div className="p-8 text-center text-sm text-[#94A3B8]">
              No commands match &quot;{query}&quot;.
            </div>
          )}
        </div>
      </main>
    </div>
  );
}
