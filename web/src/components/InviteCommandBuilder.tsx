"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import { motion, AnimatePresence } from "framer-motion";
import {
  Check,
  Copy,
  ExternalLink,
  Shield,
  Terminal,
  Sliders,
  AlertTriangle,
  Lock,
} from "lucide-react";
import { DISCORD_CLIENT_ID } from "@/lib/api";

type FunctionId =
  | "antinuke"
  | "antiraid"
  | "automod"
  | "moderation"
  | "vault"
  | "logging"
  | "community"
  | "music";

interface BotFunction {
  id: FunctionId;
  name: string;
  summary: string;
  requiredPerms: string[];
}

interface DiscordPerm {
  key: string;
  label: string;
  bit: number;
  category: "Security & Mod" | "Messaging" | "Voice" | "Elevated";
  note: string;
}

interface CommandItem {
  fn: FunctionId;
  cmd: string;
  argsHint?: string;
  perm: string;
  desc: string;
}

const BOT_FUNCTIONS: BotFunction[] = [
  {
    id: "antinuke",
    name: "Anti-Nuke & Quarantine",
    summary: "Audit-log correlation, role stripping, and quarantine anti-bypass.",
    requiredPerms: ["view_audit_log", "manage_roles", "manage_channels", "manage_webhooks", "kick_members", "ban_members", "moderate_members"],
  },
  {
    id: "antiraid",
    name: "Anti-Raid & Safe Lockdown",
    summary: "0–100 join risk scoring and overwrite-preserving channel lock.",
    requiredPerms: ["manage_channels", "manage_roles", "moderate_members", "send_messages"],
  },
  {
    id: "automod",
    name: "Anti-Phishing & AutoMod",
    summary: "Homoglyph/punycode URL blocking, spam filters, and edit-bypass scan.",
    requiredPerms: ["manage_messages", "moderate_members", "read_message_history", "send_messages", "embed_links"],
  },
  {
    id: "moderation",
    name: "Moderation & Appeals",
    summary: "/ban, /tempban, /kick, /timeout, /warn, /case, and /appeal.",
    requiredPerms: ["kick_members", "ban_members", "moderate_members", "manage_messages", "send_messages", "embed_links"],
  },
  {
    id: "vault",
    name: "Vault & Structure Snapshots",
    summary: "Fernet-encrypted backups and 6h role/channel diff snapshots.",
    requiredPerms: ["view_audit_log", "manage_channels", "manage_roles", "send_messages", "attach_files"],
  },
  {
    id: "logging",
    name: "Logging Ecosystem",
    summary: "Track message edits/deletes, joins/leaves, and admin updates.",
    requiredPerms: ["view_audit_log", "send_messages", "embed_links", "read_message_history"],
  },
  {
    id: "community",
    name: "Tickets, Giveaways & Welcome",
    summary: "Support tickets, automated giveaways, reaction roles, and welcome.",
    requiredPerms: ["manage_channels", "manage_roles", "send_messages", "embed_links", "manage_messages"],
  },
  {
    id: "music",
    name: "Music V2 (Lavalink)",
    summary: "High-quality audio playback isolated from security modules.",
    requiredPerms: ["connect", "speak", "send_messages", "embed_links"],
  },
];

const DISCORD_PERMS: DiscordPerm[] = [
  { key: "kick_members", label: "Kick Members", bit: 1, category: "Security & Mod", note: "Anti-Nuke / Moderation kicks" },
  { key: "ban_members", label: "Ban Members", bit: 2, category: "Security & Mod", note: "Level 3–4 bans & /tempban" },
  { key: "manage_channels", label: "Manage Channels", bit: 4, category: "Security & Mod", note: "/security lockdown & channel restore" },
  { key: "view_audit_log", label: "View Audit Log", bit: 7, category: "Security & Mod", note: "Verify actor for Anti-Nuke" },
  { key: "send_messages", label: "Send Messages", bit: 11, category: "Messaging", note: "Command replies & alerts" },
  { key: "manage_messages", label: "Manage Messages", bit: 13, category: "Security & Mod", note: "Purge phishing & spam" },
  { key: "embed_links", label: "Embed Links", bit: 14, category: "Messaging", note: "Rich security & status embeds" },
  { key: "attach_files", label: "Attach Files", bit: 15, category: "Messaging", note: "Audit & snapshot exports" },
  { key: "read_message_history", label: "Read Message History", bit: 16, category: "Messaging", note: "AutoMod & context inspection" },
  { key: "connect", label: "Connect (Voice)", bit: 20, category: "Voice", note: "Join voice channels for Music V2" },
  { key: "speak", label: "Speak (Voice)", bit: 21, category: "Voice", note: "Audio playback in voice" },
  { key: "manage_roles", label: "Manage Roles", bit: 28, category: "Security & Mod", note: "Apply quarantine & strip rogue roles" },
  { key: "manage_webhooks", label: "Manage Webhooks", bit: 29, category: "Security & Mod", note: "Delete unauthorized webhooks" },
  { key: "moderate_members", label: "Timeout Members", bit: 40, category: "Security & Mod", note: "Level 2 non-destructive containment" },
  { key: "administrator", label: "Administrator", bit: 3, category: "Elevated", note: "Not required — off by default" },
];

const COMMANDS: CommandItem[] = [
  { fn: "antinuke", cmd: "/security status", perm: "View Audit Log", desc: "Show active protections & role hierarchy check" },
  { fn: "antinuke", cmd: "!securitylevel 3", argsHint: "0 | 1 | 2 | 3 | 4", perm: "Server Owner", desc: "Set Anti-Nuke response level (0=Monitor, 4=Lockdown)" },
  { fn: "antinuke", cmd: "/security audit", perm: "View Audit Log", desc: "Verify KROVEX permissions and role position" },
  { fn: "antinuke", cmd: "!securityincident view 1", perm: "Manage Roles", desc: "Inspect incident evidence & timeline" },
  { fn: "antiraid", cmd: "/security lockdown", perm: "Manage Channels", desc: "Snapshot @everyone overwrites and lock channels" },
  { fn: "antiraid", cmd: "/security unlockdown", perm: "Manage Channels", desc: "Restore prior overwrites (keeps #rules read-only)" },
  { fn: "automod", cmd: "!antiphishing enable", perm: "Manage Messages", desc: "Enable homoglyph, punycode & edit-bypass scanning" },
  { fn: "moderation", cmd: "/timeout @user 10m", argsHint: "@user duration [reason]", perm: "Timeout Members", desc: "Apply timed containment with case logging" },
  { fn: "moderation", cmd: "/ban @user reason", argsHint: "@user [reason]", perm: "Ban Members", desc: "Ban user and log case in SQLite" },
  { fn: "moderation", cmd: "/case 1", perm: "Moderate Members", desc: "View moderation case details" },
  { fn: "vault", cmd: "!vault snapshot", perm: "Manage Channels + Roles", desc: "Capture guild role & channel structure snapshot" },
  { fn: "vault", cmd: "!vault diff", perm: "View Audit Log", desc: "Preview structural changes since last snapshot" },
  { fn: "music", cmd: "/play", argsHint: "song or URL", perm: "Connect + Speak", desc: "Play audio via isolated Music V2 Lavalink node" },
];

export function InviteCommandBuilder() {
  const [selectedFns, setSelectedFns] = useState<FunctionId[]>([
    "antinuke",
    "antiraid",
    "automod",
    "vault",
  ]);
  const [customPerms, setCustomPerms] = useState<string[]>(() => {
    const initial = new Set<string>();
    ["antinuke", "antiraid", "automod", "vault"].forEach((id) => {
      const fn = BOT_FUNCTIONS.find((f) => f.id === id);
      fn?.requiredPerms.forEach((p) => initial.add(p));
    });
    return Array.from(initial);
  });
  const [activeCmdFilter, setActiveCmdFilter] = useState<FunctionId | "all">("all");
  const [copiedText, setCopiedText] = useState<string | null>(null);

  const syncPermsForFunctions = (nextFns: FunctionId[], keepAdmin: boolean) => {
    const needed = new Set<string>();
    nextFns.forEach((id) => {
      const fn = BOT_FUNCTIONS.find((f) => f.id === id);
      fn?.requiredPerms.forEach((p) => needed.add(p));
    });
    if (keepAdmin) needed.add("administrator");
    setCustomPerms(Array.from(needed));
  };

  const toggleFunction = (id: FunctionId) => {
    const exists = selectedFns.includes(id);
    const nextFns = exists ? selectedFns.filter((f) => f !== id) : [...selectedFns, id];
    setSelectedFns(nextFns);
    syncPermsForFunctions(nextFns, customPerms.includes("administrator"));
  };

  const applyPreset = (preset: "security" | "mod" | "all") => {
    const map: Record<"security" | "mod" | "all", FunctionId[]> = {
      security: ["antinuke", "antiraid", "automod", "vault"],
      mod: ["antinuke", "antiraid", "automod", "moderation", "vault", "logging"],
      all: ["antinuke", "antiraid", "automod", "moderation", "vault", "logging", "community", "music"],
    };
    const next = map[preset];
    setSelectedFns(next);
    syncPermsForFunctions(next, false);
  };

  const togglePerm = (key: string) => {
    setCustomPerms((prev) =>
      prev.includes(key) ? prev.filter((p) => p !== key) : [...prev, key]
    );
  };

  const permissionBitmask = useMemo(() => {
    return DISCORD_PERMS.reduce((sum, perm) => {
      if (!customPerms.includes(perm.key)) return sum;
      return sum + Math.pow(2, perm.bit);
    }, 0);
  }, [customPerms]);

  const generatedInviteUrl = `https://discord.com/oauth2/authorize?client_id=${DISCORD_CLIENT_ID}&permissions=${permissionBitmask}&scope=bot%20applications.commands`;

  const visibleCommands = useMemo(() => {
    return COMMANDS.filter((c) => {
      if (activeCmdFilter !== "all") return c.fn === activeCmdFilter;
      if (selectedFns.length === 0) return true;
      return selectedFns.includes(c.fn);
    });
  }, [activeCmdFilter, selectedFns]);

  const copyValue = (val: string) => {
    navigator.clipboard?.writeText(val);
    setCopiedText(val);
    window.setTimeout(() => setCopiedText(null), 1500);
  };

  const adminEnabled = customPerms.includes("administrator");

  return (
    <div className="rounded-xl border border-slate-200/90 bg-[#FFFFFF] overflow-hidden shadow-2xl">
      {/* Top Bar */}
      <div className="px-5 py-4 border-b border-slate-200/80 bg-[#FFFFFF] flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-base font-semibold text-[#172033]">
              Configure Bot Functions, Discord Permissions &amp; Commands
            </h2>
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-[#6D5CE7]/15 border border-[#6D5CE7]/40 text-[11px] font-mono text-[#5144B5]">
              <Lock className="w-3 h-3" /> SERVER OWNER ONLY
            </span>
          </div>
          <p className="text-xs text-[#5B6475] mt-1">
            Restricted to verified Discord Server Owners (<code className="text-[#4F46E5]">guild.owner === true</code>). Admins and moderators cannot use the web control plane.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-1.5 text-xs">
          <button
            type="button"
            onClick={() => applyPreset("security")}
            className="px-2.5 py-1.5 rounded-md bg-[#EEF1F7] border border-slate-300 text-[#172033] hover:border-[#4F46E5] transition"
          >
            Security Only
          </button>
          <button
            type="button"
            onClick={() => applyPreset("mod")}
            className="px-2.5 py-1.5 rounded-md bg-[#EEF1F7] border border-slate-300 text-[#172033] hover:border-[#4F46E5] transition"
          >
            Security + Mod
          </button>
          <button
            type="button"
            onClick={() => applyPreset("all")}
            className="px-2.5 py-1.5 rounded-md bg-[#EEF1F7] border border-slate-300 text-[#172033] hover:border-[#4F46E5] transition"
          >
            All-in-One
          </button>
        </div>
      </div>

      {/* 3-Step Workspace */}
      <div className="grid grid-cols-1 lg:grid-cols-12 divide-y lg:divide-y-0 lg:divide-x divide-slate-200/80">
        {/* Column 1: Choose Functions */}
        <div className="lg:col-span-4 p-5 space-y-3">
          <div className="flex items-center gap-2 text-xs font-mono text-[#4F46E5] uppercase">
            <Sliders className="w-3.5 h-3.5" /> 1. Choose Functions
          </div>
          <div className="space-y-2">
            {BOT_FUNCTIONS.map((fn) => {
              const active = selectedFns.includes(fn.id);
              return (
                <button
                  key={fn.id}
                  type="button"
                  onClick={() => toggleFunction(fn.id)}
                  className={`w-full text-left p-3 rounded-lg border transition ${
                    active
                      ? "bg-[#EEF1F7] border-[#6D5CE7]/70 text-[#172033]"
                      : "bg-[#F5F7FB] border-slate-200/80 text-[#5B6475] hover:border-slate-300"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-[#172033]">{fn.name}</span>
                    <span
                      className={`w-4 h-4 rounded flex items-center justify-center border text-[10px] ${
                        active
                          ? "bg-[#6D5CE7] border-[#6D5CE7] text-white"
                          : "border-slate-300 bg-transparent"
                      }`}
                    >
                      {active && <Check className="w-3 h-3" />}
                    </span>
                  </div>
                  <p className="text-[11px] text-[#5B6475] mt-1 leading-snug">{fn.summary}</p>
                </button>
              );
            })}
          </div>
        </div>

        {/* Column 2: Customize Discord Permissions */}
        <div className="lg:col-span-4 p-5 flex flex-col justify-between gap-4">
          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 text-xs font-mono text-[#6D5CE7] uppercase">
                <Shield className="w-3.5 h-3.5" /> 2. Discord Permissions
              </div>
              <span className="text-[11px] font-mono text-[#5B6475]">
                {customPerms.length} selected
              </span>
            </div>

            <div className="max-h-[300px] overflow-y-auto pr-1 space-y-1.5">
              {DISCORD_PERMS.map((perm) => {
                const checked = customPerms.includes(perm.key);
                const isAdmin = perm.key === "administrator";
                return (
                  <label
                    key={perm.key}
                    className={`flex items-start gap-2.5 p-2 rounded-lg border cursor-pointer transition ${
                      isAdmin && checked
                        ? "bg-[#EF4444]/10 border-[#EF4444]/50"
                        : checked
                          ? "bg-[#FFFFFF] border-slate-300/80"
                          : "bg-[#F5F7FB] border-slate-200/60 hover:border-slate-200"
                    }`}
                  >
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() => togglePerm(perm.key)}
                      className="mt-0.5 accent-[#6D5CE7] cursor-pointer"
                    />
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-medium text-[#172033]">{perm.label}</span>
                        <span className="text-[10px] font-mono text-slate-500">bit {perm.bit}</span>
                      </div>
                      <div className="text-[11px] text-[#5B6475] truncate">{perm.note}</div>
                    </div>
                  </label>
                );
              })}
            </div>
          </div>

          {/* Live OAuth2 Invite Output */}
          <div className="rounded-lg bg-[#F5F7FB] border border-slate-200 p-3.5 space-y-3">
            <div className="flex items-center justify-between text-xs">
              <span className="text-[#5B6475]">Computed Bitmask</span>
              <code className="font-mono text-[#4F46E5]">{permissionBitmask}</code>
            </div>
            {adminEnabled && (
              <div className="flex items-center gap-1.5 text-[11px] text-[#B45309]">
                <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
                Administrator enabled — KROVEX works without it.
              </div>
            )}
            <div className="flex flex-wrap gap-2">
              <a
                href={generatedInviteUrl}
                target="_blank"
                rel="noreferrer"
                className="flex-1 inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded-lg bg-[#6D5CE7] hover:bg-[#5B4BD8] text-white text-xs font-medium transition"
              >
                Invite to Discord <ExternalLink className="w-3.5 h-3.5" />
              </a>
              <button
                type="button"
                onClick={() => copyValue(generatedInviteUrl)}
                className="inline-flex items-center gap-1 px-3 py-2 rounded-lg bg-[#EEF1F7] border border-slate-300 text-xs text-[#172033] hover:border-slate-500 transition"
              >
                {copiedText === generatedInviteUrl ? (
                  <>
                    <Check className="w-3.5 h-3.5 text-[#15803D]" /> Copied
                  </>
                ) : (
                  <>
                    <Copy className="w-3.5 h-3.5" /> URL
                  </>
                )}
              </button>
            </div>
          </div>
        </div>

        {/* Column 3: Commands to Run in Discord */}
        <div className="lg:col-span-4 p-5 flex flex-col justify-between gap-4">
          <div className="space-y-3">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-xs font-mono text-[#15803D] uppercase">
                <Terminal className="w-3.5 h-3.5" /> 3. Commands for Discord
              </div>
              <select
                aria-label="Filter commands by function"
                value={activeCmdFilter}
                onChange={(e) => setActiveCmdFilter(e.target.value as FunctionId | "all")}
                className="bg-[#FFFFFF] border border-slate-200 rounded-md px-2 py-1 text-[11px] text-[#172033]"
              >
                <option value="all">Selected Functions</option>
                {BOT_FUNCTIONS.map((f) => (
                  <option key={f.id} value={f.id}>
                    {f.name}
                  </option>
                ))}
              </select>
            </div>

            <div className="max-h-[340px] overflow-y-auto pr-1 space-y-2">
              <AnimatePresence initial={false}>
                {visibleCommands.map((c) => (
                  <motion.div
                    key={c.cmd}
                    layout
                    initial={{ opacity: 0, y: 4 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0, y: -4 }}
                    transition={{ duration: 0.15 }}
                    className="rounded-lg bg-[#F5F7FB] border border-slate-200/90 p-3 space-y-1.5"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <code className="text-xs font-mono text-[#4F46E5] truncate">{c.cmd}</code>
                      <button
                        type="button"
                        onClick={() => copyValue(c.cmd)}
                        className="shrink-0 inline-flex items-center gap-1 text-[11px] text-[#5B6475] hover:text-[#172033] px-2 py-0.5 rounded border border-slate-200 hover:border-slate-300 transition"
                      >
                        {copiedText === c.cmd ? (
                          <Check className="w-3 h-3 text-[#15803D]" />
                        ) : (
                          <Copy className="w-3 h-3" />
                        )}
                        {copiedText === c.cmd ? "Copied" : "Copy"}
                      </button>
                    </div>
                    <p className="text-[11px] text-[#5B6475]">{c.desc}</p>
                    <div className="text-[10px] font-mono text-slate-500">
                      Requires: {c.perm}
                    </div>
                  </motion.div>
                ))}
              </AnimatePresence>
              {visibleCommands.length === 0 && (
                <div className="text-xs text-[#5B6475] p-4 rounded-lg border border-slate-200 bg-[#F5F7FB]">
                  Select at least one function on the left to view its Discord commands.
                </div>
              )}
            </div>
          </div>

          <Link
            href="/dashboard"
            className="inline-flex items-center justify-center gap-1.5 text-center text-xs font-medium px-3 py-2.5 rounded-lg bg-[#FFFFFF] border border-slate-200 hover:border-[#6D5CE7] text-[#172033] transition"
          >
            <Lock className="w-3.5 h-3.5 text-[#6D5CE7]" />
            Verify Server Ownership &amp; Open Dashboard →
          </Link>
        </div>
      </div>
    </div>
  );
}
