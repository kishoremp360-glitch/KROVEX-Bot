"use client";

import { useState, type FormEvent } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { Terminal, Play, Copy, Check, RotateCcw, Lock } from "lucide-react";

interface TermEntry {
  id: number;
  cmd: string;
  lines: { text: string; tone?: "muted" | "cyan" | "purple" | "green" | "amber" | "red" }[];
}

const PRESET_OUTPUTS: Record<string, TermEntry["lines"]> = {
  "/security status": [
    { text: "KROVEX Security V3 • Owner-Verified Session", tone: "cyan" },
    { text: "  anti_nuke:    ACTIVE  (response_level=3, 15s audit-log window)", tone: "green" },
    { text: "  anti_raid:    ACTIVE  (0-100 join risk score, 15m auto-unlock)", tone: "green" },
    { text: "  anti_phish:   ACTIVE  (homoglyph + punycode + edit-bypass scan)", tone: "green" },
    { text: "  quarantine:   ARMED   (anti-bypass role guard enabled)", tone: "purple" },
  ],
  "/security audit": [
    { text: "Checking least-privilege permission bitmask (1374690864374)...", tone: "muted" },
    { text: "  [OK] Administrator (8) = false (least-privilege compliant)", tone: "green" },
    { text: "  [OK] View Audit Log, Manage Roles, Manage Channels, Moderate Members", tone: "green" },
    { text: "  [OK] Bot role hierarchy positioned above moderator & member roles", tone: "cyan" },
  ],
  "!securitylevel 2": [
    { text: "Updated guild containment policy -> Level 2 (Safe Containment)", tone: "purple" },
    { text: "  Destructive ban/kick actions automatically downgraded to timeouts.", tone: "muted" },
  ],
  "!securitylevel 3": [
    { text: "Updated guild containment policy -> Level 3 (Enforced)", tone: "green" },
    { text: "  Executes configured quarantine/timeout/kick/ban after audit-log match.", tone: "muted" },
  ],
  "/security lockdown": [
    { text: "Snapshotting @everyone send_messages overwrites to SQLite...", tone: "amber" },
    { text: "  #rules          -> preserved (already Deny)", tone: "cyan" },
    { text: "  #announcements  -> preserved (already Deny)", tone: "cyan" },
    { text: "  #general        -> locked (15m auto-unlock scheduled)", tone: "red" },
    { text: "  #media          -> locked (15m auto-unlock scheduled)", tone: "red" },
  ],
  "/security unlockdown": [
    { text: "Restoring backed-up @everyone overwrites from SQLite...", tone: "cyan" },
    { text: "  #rules          -> Deny (unchanged)", tone: "cyan" },
    { text: "  #announcements  -> Deny (unchanged)", tone: "cyan" },
    { text: "  #general        -> Allow (restored)", tone: "green" },
    { text: "  #media          -> Allow (restored)", tone: "green" },
  ],
  "!vault snapshot": [
    { text: "Capturing guild structure snapshot (roles + channels)...", tone: "muted" },
    { text: "  SHA-256: 8f4c...e91a • Encrypted with Fernet AES-128-CBC + HMAC", tone: "green" },
    { text: "  Next automatic delta check scheduled in 6h.", tone: "cyan" },
  ],
  "!vault diff": [
    { text: "Comparing live guild structure against latest 6h snapshot...", tone: "muted" },
    { text: "  0 missing channels • 0 escalated roles • checksum verified", tone: "green" },
  ],
  help: [
    { text: "Available Discord & KROVEX commands:", tone: "cyan" },
    { text: "  /security status      /security audit       /security lockdown", tone: "muted" },
    { text: "  /security unlockdown  !securitylevel <0-4>  !vault snapshot", tone: "muted" },
    { text: "  !vault diff           clear", tone: "muted" },
  ],
};

const QUICK_CMDS = [
  "/security status",
  "/security audit",
  "!securitylevel 2",
  "/security lockdown",
  "/security unlockdown",
  "!vault snapshot",
];

function toneClass(tone?: TermEntry["lines"][number]["tone"]) {
  switch (tone) {
    case "cyan":
      return "text-[#22D3EE]";
    case "purple":
      return "text-[#C4B5FD]";
    case "green":
      return "text-[#22C55E]";
    case "amber":
      return "text-[#F59E0B]";
    case "red":
      return "text-[#EF4444]";
    default:
      return "text-[#94A3B8]";
  }
}

export function TerminalCommandCenter() {
  const [input, setInput] = useState("");
  const [copiedCmd, setCopiedCmd] = useState<string | null>(null);
  const [history, setHistory] = useState<TermEntry[]>([
    {
      id: 1,
      cmd: "/security status",
      lines: PRESET_OUTPUTS["/security status"],
    },
  ]);

  const runCommand = (raw: string) => {
    const clean = raw.trim();
    if (!clean) return;
    if (clean === "clear") {
      setHistory([]);
      setInput("");
      return;
    }
    const matched = PRESET_OUTPUTS[clean];
    const lines: TermEntry["lines"] = matched || [
      {
        text: `Command "${clean}" ready — copy and run inside Discord or type "help".`,
        tone: "amber",
      },
    ];
    setHistory((prev) => [...prev.slice(-4), { id: Date.now(), cmd: clean, lines }]);
    setInput("");
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    runCommand(input);
  };

  const copyLast = (cmd: string) => {
    navigator.clipboard?.writeText(cmd);
    setCopiedCmd(cmd);
    window.setTimeout(() => setCopiedCmd(null), 1400);
  };

  const lastCmd = history[history.length - 1]?.cmd || "/security status";

  return (
    <div className="rounded-xl border border-slate-800 bg-[#0B0E17] shadow-2xl overflow-hidden font-mono">
      {/* Terminal Window Chrome */}
      <div className="px-4 py-2.5 bg-[#101421] border-b border-slate-800/90 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2 text-xs text-[#94A3B8]">
          <span className="w-2.5 h-2.5 rounded-full bg-slate-700" />
          <span className="w-2.5 h-2.5 rounded-full bg-slate-700" />
          <span className="w-2.5 h-2.5 rounded-full bg-slate-700" />
          <Terminal className="w-3.5 h-3.5 text-[#22D3EE] ml-2" />
          <span className="text-[#F8FAFC]">krovex-cli</span>
          <span className="text-slate-600">•</span>
          <span className="inline-flex items-center gap-1 text-[11px] text-[#C4B5FD]">
            <Lock className="w-3 h-3" /> guild.owner === true
          </span>
        </div>

        <div className="flex items-center gap-2 text-[11px]">
          <button
            type="button"
            onClick={() => copyLast(lastCmd)}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-[#171D2E] border border-slate-700 text-[#F8FAFC] hover:border-[#22D3EE] transition"
          >
            {copiedCmd === lastCmd ? (
              <>
                <Check className="w-3 h-3 text-[#22C55E]" /> Copied
              </>
            ) : (
              <>
                <Copy className="w-3 h-3" /> Copy &quot;{lastCmd}&quot;
              </>
            )}
          </button>
          <button
            type="button"
            onClick={() =>
              setHistory([{ id: Date.now(), cmd: "/security status", lines: PRESET_OUTPUTS["/security status"] }])
            }
            title="Reset terminal"
            className="p-1.5 rounded bg-[#171D2E] border border-slate-800 text-[#94A3B8] hover:text-[#F8FAFC] transition"
          >
            <RotateCcw className="w-3 h-3" />
          </button>
        </div>
      </div>

      {/* Quick-Run Command Chips */}
      <div className="px-4 py-2.5 border-b border-slate-800/70 bg-[#0D111C] flex flex-wrap items-center gap-1.5 text-[11px]">
        <span className="text-slate-500 mr-1">Run:</span>
        {QUICK_CMDS.map((cmd) => (
          <button
            key={cmd}
            type="button"
            onClick={() => runCommand(cmd)}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-[#101421] border border-slate-800 text-[#94A3B8] hover:text-[#F8FAFC] hover:border-[#8B5CF6]/70 transition"
          >
            <Play className="w-2.5 h-2.5 text-[#8B5CF6]" />
            {cmd}
          </button>
        ))}
      </div>

      {/* Terminal Output Stream */}
      <div className="p-4 sm:p-5 min-h-[250px] max-h-[340px] overflow-y-auto space-y-4 text-xs leading-relaxed">
        <AnimatePresence initial={false}>
          {history.map((entry) => (
            <motion.div
              key={entry.id}
              initial={{ opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.18, ease: [0.16, 1, 0.3, 1] }}
              className="space-y-1"
            >
              <div className="flex items-center gap-2 text-[#F8FAFC]">
                <span className="text-[#8B5CF6]">krovex@owner:~$</span>
                <span>{entry.cmd}</span>
              </div>
              <div className="pl-3 border-l border-slate-800 space-y-0.5">
                {entry.lines.map((line, i) => (
                  <div key={i} className={`${toneClass(line.tone)} whitespace-pre-wrap`}>
                    {line.text}
                  </div>
                ))}
              </div>
            </motion.div>
          ))}
        </AnimatePresence>
      </div>

      {/* Interactive Prompt Input */}
      <form
        onSubmit={handleSubmit}
        className="px-4 py-3 border-t border-slate-800/80 bg-[#080A12] flex items-center gap-2 text-xs"
      >
        <span className="text-[#22D3EE] shrink-0">krovex@owner:~$</span>
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder='Type a command (e.g. "/security lockdown" or "help") and press Enter...'
          aria-label="Interactive KROVEX command prompt"
          className="flex-1 bg-transparent text-[#F8FAFC] placeholder:text-slate-600 focus:outline-none"
        />
        <button
          type="submit"
          className="px-3 py-1 rounded bg-[#171D2E] border border-slate-700 text-[#F8FAFC] hover:border-[#22D3EE] transition"
        >
          Run
        </button>
      </form>
    </div>
  );
}
