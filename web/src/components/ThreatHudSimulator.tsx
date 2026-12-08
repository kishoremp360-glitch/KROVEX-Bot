"use client";

import { useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { ShieldCheck, AlertTriangle, Radar, Terminal, Lock, RotateCcw } from "lucide-react";

type ScenarioKey = "patrol" | "antinuke" | "antiraid" | "phishing" | "escalation";

interface Scenario {
  key: ScenarioKey;
  label: string;
  tag: string;
  accent: string;
  riskScore: number;
  responseLevel: string;
  verdict: string;
  blipCoords: { x: number; y: number }[];
  trace: string[];
}

const SCENARIOS: Record<ScenarioKey, Scenario> = {
  patrol: {
    key: "patrol",
    label: "Nominal Patrol",
    tag: "IDLE",
    accent: "#22C55E",
    riskScore: 4,
    responseLevel: "Level 3 • Active Shield",
    verdict: "Perimeter Nominal — SQLite Overwrites Synced",
    blipCoords: [{ x: 118, y: 74 }],
    trace: [
      "[00:00.01] guild.lock.acquire(per_guild_async=true)",
      "[00:00.03] vault.integrity: SHA-256 checksum verified",
      "[00:00.05] snapshot.delta: 6h guild structure in sync",
      "[00:00.08] status: awaiting audit-log or gateway events",
    ],
  },
  antinuke: {
    key: "antinuke",
    label: "Mass Channel Delete",
    tag: "ANTI-NUKE",
    accent: "#EF4444",
    riskScore: 96,
    responseLevel: "Level 4 • Containment",
    verdict: "Actor Quarantined • Channel Overwrites Preserved",
    blipCoords: [
      { x: 66, y: 62 },
      { x: 142, y: 118 },
      { x: 92, y: 138 },
    ],
    trace: [
      "[00:00.04] audit_log.match(target=channel_delete, window=10s)",
      "[00:00.09] threshold.breach: 3 deletions in 4.2s (actor=rogue_mod)",
      "[00:00.14] containment: stripped dangerous roles + applied Quarantine",
      "[00:00.21] owner.dm_alert: dispatched incident #INC-409 to guild.owner",
    ],
  },
  antiraid: {
    key: "antiraid",
    label: "Bot Raid Wave",
    tag: "ANTI-RAID",
    accent: "#F59E0B",
    riskScore: 84,
    responseLevel: "Level 4 • Safe Lockdown",
    verdict: "Text Channels Locked • Prior Overwrites Backed Up",
    blipCoords: [
      { x: 136, y: 58 },
      { x: 148, y: 88 },
      { x: 122, y: 128 },
    ],
    trace: [
      "[00:00.02] joingate.score: 84/100 (new_accounts + default_avatar)",
      "[00:00.07] lockdown.backup: saved @everyone overwrites to SQLite",
      "[00:00.12] lockdown.engage: read-only #rules untouched, 15m auto-unlock",
      "[00:00.18] quarantine.guard: anti-bypass role monitor active",
    ],
  },
  phishing: {
    key: "phishing",
    label: "Zero-Day Phishing",
    tag: "AUTOMOD",
    accent: "#22D3EE",
    riskScore: 78,
    responseLevel: "Level 3 • Auto-Purge",
    verdict: "Homoglyph Punycode Neutralized Before Click",
    blipCoords: [{ x: 74, y: 112 }],
    trace: [
      "[00:00.01] normalize.homoglyph: 'dіscord-nitro[.]ru' -> punycode match",
      "[00:00.04] payload.scan: blocked deceptive URL + edit-bypass hook",
      "[00:00.06] message.delete: purged across channel + 10m timeout",
      "[00:00.10] incident.log: stored forensic evidence in SQLite",
    ],
  },
  escalation: {
    key: "escalation",
    label: "Perm Escalation",
    tag: "PRIVILEGE",
    accent: "#8B5CF6",
    riskScore: 91,
    responseLevel: "Level 3 • Role Revert",
    verdict: "Administrator Grant Reverted • Anti-Bypass Active",
    blipCoords: [
      { x: 102, y: 52 },
      { x: 64, y: 98 },
    ],
    trace: [
      "[00:00.03] role_update.inspect: +ADMINISTRATOR bit detected",
      "[00:00.08] actor.verify: not in owner_whitelist -> unauthorized",
      "[00:00.13] role.revert: restored pre-escalation permission bitmask",
      "[00:00.19] audit.record: staff activity event flagged for owner",
    ],
  },
};

export function ThreatHudSimulator() {
  const [activeKey, setActiveKey] = useState<ScenarioKey>("antinuke");
  const scenario = SCENARIOS[activeKey];

  return (
    <div className="relative rounded-2xl border border-slate-800/90 bg-[#0B0F1A]/90 backdrop-blur-xl p-5 shadow-[0_24px_64px_-20px_rgba(139,92,246,0.35)] overflow-hidden">
      {/* Subtle animated scan beam */}
      <div className="pointer-events-none absolute inset-x-0 top-0 h-16 bg-gradient-to-b from-[#22D3EE]/10 to-transparent animate-scan-beam" />

      {/* Top HUD Bar */}
      <div className="flex items-center justify-between gap-3 pb-4 border-b border-slate-800/80">
        <div className="flex items-center gap-2.5">
          <span
            className="w-2.5 h-2.5 rounded-full animate-pulse"
            style={{ backgroundColor: scenario.accent }}
          />
          <span className="text-xs font-mono tracking-wider uppercase text-[#F8FAFC]">
            KROVEX // THREAT SANDBOX
          </span>
        </div>
        <div className="flex items-center gap-2">
          <span
            className="text-[11px] font-mono px-2 py-0.5 rounded border"
            style={{
              color: scenario.accent,
              borderColor: `${scenario.accent}55`,
              backgroundColor: `${scenario.accent}14`,
            }}
          >
            {scenario.tag}
          </span>
          <button
            type="button"
            onClick={() => setActiveKey("patrol")}
            title="Reset to Nominal Patrol"
            className="p-1.5 rounded-lg border border-slate-800 text-[#94A3B8] hover:text-[#F8FAFC] hover:border-slate-700 transition"
          >
            <RotateCcw className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {/* Interactive Attack Selector Pills */}
      <div className="mt-4">
        <p className="text-[11px] font-mono uppercase tracking-wider text-[#94A3B8] mb-2">
          Click to simulate defense response:
        </p>
        <div className="flex flex-wrap gap-1.5">
          {(Object.keys(SCENARIOS) as ScenarioKey[])
            .filter((k) => k !== "patrol")
            .map((key) => {
              const item = SCENARIOS[key];
              const isSelected = activeKey === key;
              return (
                <button
                  key={key}
                  type="button"
                  onClick={() => setActiveKey(key)}
                  className={`px-2.5 py-1.5 rounded-lg text-xs font-medium border transition ${
                    isSelected
                      ? "bg-[#171D2E] text-[#F8FAFC] border-[#8B5CF6] shadow-[0_0_14px_rgba(139,92,246,0.28)]"
                      : "bg-[#101421]/70 text-[#94A3B8] border-slate-800 hover:border-slate-700 hover:text-[#F8FAFC]"
                  }`}
                >
                  {item.label}
                </button>
              );
            })}
        </div>
      </div>

      {/* Radar + Telemetry Split */}
      <div className="mt-5 grid grid-cols-1 sm:grid-cols-[190px_1fr] gap-4 items-center">
        {/* Animated SVG Radar */}
        <div className="relative mx-auto w-[184px] h-[184px] rounded-full border border-slate-800 bg-[#080A12] flex items-center justify-center overflow-hidden">
          <svg viewBox="0 0 200 200" className="w-full h-full">
            <circle cx="100" cy="100" r="85" fill="none" stroke="rgba(148,163,184,0.14)" strokeWidth="1" />
            <circle cx="100" cy="100" r="56" fill="none" stroke="rgba(148,163,184,0.12)" strokeWidth="1" />
            <circle cx="100" cy="100" r="28" fill="none" stroke="rgba(139,92,246,0.25)" strokeWidth="1" />
            <line x1="100" y1="8" x2="100" y2="192" stroke="rgba(148,163,184,0.1)" strokeWidth="1" />
            <line x1="8" y1="100" x2="192" y2="100" stroke="rgba(148,163,184,0.1)" strokeWidth="1" />

            {/* Rotating Sweep Cone */}
            <g className="origin-center animate-radar-spin" style={{ transformOrigin: "100px 100px" }}>
              <defs>
                <linearGradient id="sweepGrad" x1="0%" y1="0%" x2="100%" y2="0%">
                  <stop offset="0%" stopColor={scenario.accent} stopOpacity="0" />
                  <stop offset="100%" stopColor={scenario.accent} stopOpacity="0.32" />
                </linearGradient>
              </defs>
              <path d="M100,100 L100,15 A85,85 0 0,1 182,78 Z" fill="url(#sweepGrad)" />
              <line x1="100" y1="100" x2="182" y2="78" stroke={scenario.accent} strokeWidth="1.5" strokeOpacity="0.85" />
            </g>

            {/* Threat Blips */}
            {scenario.blipCoords.map((pt, idx) => (
              <g key={`${activeKey}-${idx}`}>
                <circle cx={pt.x} cy={pt.y} r="7" fill={scenario.accent} fillOpacity="0.22" />
                <circle cx={pt.x} cy={pt.y} r="3.2" fill={scenario.accent} />
              </g>
            ))}
          </svg>
          <div className="absolute inset-0 flex items-center justify-center pointer-events-none">
            <Radar className="w-5 h-5 text-[#22D3EE]/70" />
          </div>
        </div>

        {/* Live Telemetry Gauges */}
        <div className="space-y-3">
          <div className="rounded-xl bg-[#101421] border border-slate-800/90 p-3">
            <div className="flex items-center justify-between text-xs mb-1.5">
              <span className="text-[#94A3B8]">Composite Risk Score</span>
              <span className="font-mono font-bold" style={{ color: scenario.accent }}>
                {scenario.riskScore} / 100
              </span>
            </div>
            <div className="h-2 rounded-full bg-[#080A12] overflow-hidden border border-slate-800">
              <motion.div
                key={activeKey}
                initial={{ width: 0 }}
                animate={{ width: `${scenario.riskScore}%` }}
                transition={{ duration: 0.45, ease: "easeOut" }}
                className="h-full rounded-full"
                style={{ backgroundColor: scenario.accent }}
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-2.5 text-xs">
            <div className="rounded-xl bg-[#101421] border border-slate-800/90 p-2.5">
              <div className="text-[#94A3B8] text-[11px] flex items-center gap-1">
                <Lock className="w-3 h-3 text-[#8B5CF6]" /> Response
              </div>
              <div className="font-semibold text-[#F8FAFC] mt-0.5 truncate">{scenario.responseLevel}</div>
            </div>
            <div className="rounded-xl bg-[#101421] border border-slate-800/90 p-2.5">
              <div className="text-[#94A3B8] text-[11px] flex items-center gap-1">
                <ShieldCheck className="w-3 h-3 text-[#22C55E]" /> Access Policy
              </div>
              <div className="font-semibold text-[#F8FAFC] mt-0.5 truncate">Owner-Only OAuth2</div>
            </div>
          </div>

          <div className="rounded-xl bg-[#101421] border border-slate-800/90 px-3 py-2 flex items-center gap-2 text-xs">
            {activeKey === "patrol" ? (
              <ShieldCheck className="w-4 h-4 text-[#22C55E] shrink-0" />
            ) : (
              <AlertTriangle className="w-4 h-4 shrink-0" style={{ color: scenario.accent }} />
            )}
            <span className="text-[#F8FAFC] font-medium truncate">{scenario.verdict}</span>
          </div>
        </div>
      </div>

      {/* Live Pipeline Trace Terminal */}
      <div className="mt-4 rounded-xl bg-[#070910] border border-slate-800/90 p-3 font-mono text-[11px] leading-relaxed">
        <div className="flex items-center gap-1.5 text-[#94A3B8] mb-2 pb-1.5 border-b border-slate-800/70">
          <Terminal className="w-3.5 h-3.5 text-[#22D3EE]" />
          <span>pipeline.audit_trace</span>
        </div>
        <AnimatePresence mode="wait">
          <motion.div
            key={activeKey}
            initial={{ opacity: 0, y: 4 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -4 }}
            transition={{ duration: 0.2 }}
            className="space-y-1"
          >
            {scenario.trace.map((line, i) => (
              <div key={i} className="text-slate-300 truncate">
                <span className="text-[#8B5CF6] mr-1.5">$</span>
                {line}
              </div>
            ))}
          </motion.div>
        </AnimatePresence>
      </div>
    </div>
  );
}
