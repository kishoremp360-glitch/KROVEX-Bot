"use client";

import { useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { Radio, Shield, Lock, Database, KeyRound } from "lucide-react";

type NodeId = "gateway" | "core" | "quarantine" | "vault" | "owner";

interface TopologyNode {
  id: NodeId;
  title: string;
  subtitle: string;
  color: string;
  detail: string;
}

const NODES: Record<NodeId, TopologyNode> = {
  gateway: {
    id: "gateway",
    title: "Discord Gateway",
    subtitle: "Audit Logs • Joins • Messages",
    color: "#22D3EE",
    detail: "Streams member joins, channel/role mutations, and message payloads into KROVEX with zero polling delay.",
  },
  core: {
    id: "core",
    title: "KROVEX Defense Core",
    subtitle: "Per-Guild Lock • Levels 0–4",
    color: "#8B5CF6",
    detail: "Correlates audit-log actor + target within recency windows, computes 0–100 raid risk, and triggers deterministic containment.",
  },
  quarantine: {
    id: "quarantine",
    title: "Quarantine Guard",
    subtitle: "Anti-Bypass • Role Strip",
    color: "#F59E0B",
    detail: "Strips dangerous permissions and auto-reapplies quarantine if a compromised staff account tries to remove it.",
  },
  vault: {
    id: "vault",
    title: "Vault Recovery",
    subtitle: "AES-128-CBC • SHA-256",
    color: "#22C55E",
    detail: "Maintains Fernet-encrypted database backups and 6-hour guild structure snapshots with fail-closed startup verification.",
  },
  owner: {
    id: "owner",
    title: "Owner Control Plane",
    subtitle: "guild.owner === true",
    color: "#22D3EE",
    detail: "Strictly blocks administrators and moderators from web dashboard access—only the verified Discord Server Owner can configure policies.",
  },
};

export function SecurityTopology() {
  const [selected, setSelected] = useState<NodeId>("core");
  const active = NODES[selected];

  return (
    <div className="relative py-4">
      <div className="relative w-full overflow-x-auto pb-2">
        <div className="min-w-[680px] relative h-[270px] mx-auto max-w-4xl">
          {/* Animated SVG Bezier Signal Paths */}
          <svg
            viewBox="0 0 800 260"
            className="absolute inset-0 w-full h-full pointer-events-none"
            preserveAspectRatio="none"
          >
            <defs>
              <linearGradient id="flowCyan" x1="0%" y1="0%" x2="100%" y2="0%">
                <stop offset="0%" stopColor="#22D3EE" stopOpacity="0.2" />
                <stop offset="50%" stopColor="#22D3EE" stopOpacity="0.85" />
                <stop offset="100%" stopColor="#8B5CF6" stopOpacity="0.4" />
              </linearGradient>
              <linearGradient id="flowPurple" x1="0%" y1="0%" x2="100%" y2="0%">
                <stop offset="0%" stopColor="#8B5CF6" stopOpacity="0.35" />
                <stop offset="100%" stopColor="#22C55E" stopOpacity="0.85" />
              </linearGradient>
            </defs>

            {/* Gateway -> Core */}
            <path
              id="path-gw-core"
              d="M 155 130 C 235 130, 265 130, 345 130"
              fill="none"
              stroke="url(#flowCyan)"
              strokeWidth="2"
              strokeDasharray="6 6"
            />
            <circle r="4" fill="#22D3EE">
              <animateMotion dur="2.1s" repeatCount="indefinite" path="M 155 130 C 235 130, 265 130, 345 130" />
            </circle>

            {/* Core -> Quarantine */}
            <path
              d="M 455 118 C 535 118, 555 48, 645 48"
              fill="none"
              stroke="rgba(245, 158, 11, 0.45)"
              strokeWidth="2"
              strokeDasharray="5 6"
            />
            <circle r="3.5" fill="#F59E0B">
              <animateMotion dur="2.5s" repeatCount="indefinite" path="M 455 118 C 535 118, 555 48, 645 48" />
            </circle>

            {/* Core -> Vault */}
            <path
              d="M 455 130 C 535 130, 565 130, 645 130"
              fill="none"
              stroke="url(#flowPurple)"
              strokeWidth="2"
              strokeDasharray="5 6"
            />
            <circle r="3.5" fill="#22C55E">
              <animateMotion dur="2.2s" repeatCount="indefinite" path="M 455 130 C 535 130, 565 130, 645 130" />
            </circle>

            {/* Core -> Owner */}
            <path
              d="M 455 142 C 535 142, 555 212, 645 212"
              fill="none"
              stroke="rgba(34, 211, 238, 0.45)"
              strokeWidth="2"
              strokeDasharray="5 6"
            />
            <circle r="3.5" fill="#22D3EE">
              <animateMotion dur="2.7s" repeatCount="indefinite" path="M 455 142 C 535 142, 555 212, 645 212" />
            </circle>
          </svg>

          {/* Left Node: Gateway */}
          <button
            type="button"
            onClick={() => setSelected("gateway")}
            className={`absolute left-2 top-1/2 -translate-y-1/2 w-[155px] text-left rounded-full px-4 py-3 border backdrop-blur-md transition ${
              selected === "gateway"
                ? "bg-[#171D2E] border-[#22D3EE] shadow-[0_0_24px_rgba(34,211,238,0.28)]"
                : "bg-[#101421]/80 border-slate-800 hover:border-slate-700"
            }`}
          >
            <div className="flex items-center gap-2">
              <Radio className="w-4 h-4 text-[#22D3EE] shrink-0" />
              <span className="text-xs font-semibold text-[#F8FAFC] truncate">Gateway</span>
            </div>
            <div className="text-[10px] text-[#94A3B8] mt-0.5 truncate">Events &amp; Audit Logs</div>
          </button>

          {/* Center Hub: KROVEX Core */}
          <button
            type="button"
            onClick={() => setSelected("core")}
            className={`absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 w-[148px] h-[148px] rounded-full border flex flex-col items-center justify-center text-center p-3 backdrop-blur-md transition ${
              selected === "core"
                ? "bg-[#171D2E] border-[#8B5CF6] shadow-[0_0_40px_rgba(139,92,246,0.38)]"
                : "bg-[#101421]/85 border-slate-700 hover:border-[#8B5CF6]/60"
            }`}
          >
            <Shield className="w-6 h-6 text-[#8B5CF6] mb-1.5" />
            <span className="text-xs font-bold tracking-wider text-[#F8FAFC]">KROVEX CORE</span>
            <span className="text-[10px] font-mono text-[#22D3EE] mt-0.5">Levels 0–4</span>
          </button>

          {/* Right Branch 1: Quarantine */}
          <button
            type="button"
            onClick={() => setSelected("quarantine")}
            className={`absolute right-2 top-[16px] w-[170px] text-left rounded-full px-4 py-2.5 border backdrop-blur-md transition ${
              selected === "quarantine"
                ? "bg-[#171D2E] border-[#F59E0B] shadow-[0_0_22px_rgba(245,158,11,0.28)]"
                : "bg-[#101421]/80 border-slate-800 hover:border-slate-700"
            }`}
          >
            <div className="flex items-center gap-2">
              <Lock className="w-3.5 h-3.5 text-[#F59E0B] shrink-0" />
              <span className="text-xs font-semibold text-[#F8FAFC] truncate">Quarantine Guard</span>
            </div>
          </button>

          {/* Right Branch 2: Vault */}
          <button
            type="button"
            onClick={() => setSelected("vault")}
            className={`absolute right-2 top-1/2 -translate-y-1/2 w-[170px] text-left rounded-full px-4 py-2.5 border backdrop-blur-md transition ${
              selected === "vault"
                ? "bg-[#171D2E] border-[#22C55E] shadow-[0_0_22px_rgba(34,197,94,0.28)]"
                : "bg-[#101421]/80 border-slate-800 hover:border-slate-700"
            }`}
          >
            <div className="flex items-center gap-2">
              <Database className="w-3.5 h-3.5 text-[#22C55E] shrink-0" />
              <span className="text-xs font-semibold text-[#F8FAFC] truncate">Vault AES-128</span>
            </div>
          </button>

          {/* Right Branch 3: Owner Control */}
          <button
            type="button"
            onClick={() => setSelected("owner")}
            className={`absolute right-2 bottom-[16px] w-[170px] text-left rounded-full px-4 py-2.5 border backdrop-blur-md transition ${
              selected === "owner"
                ? "bg-[#171D2E] border-[#22D3EE] shadow-[0_0_22px_rgba(34,211,238,0.28)]"
                : "bg-[#101421]/80 border-slate-800 hover:border-slate-700"
            }`}
          >
            <div className="flex items-center gap-2">
              <KeyRound className="w-3.5 h-3.5 text-[#22D3EE] shrink-0" />
              <span className="text-xs font-semibold text-[#F8FAFC] truncate">Owner OAuth2</span>
            </div>
          </button>
        </div>
      </div>

      {/* Minimal Floating Caption Below Diagram */}
      <AnimatePresence mode="wait">
        <motion.div
          key={active.id}
          initial={{ opacity: 0, y: 6 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: -6 }}
          transition={{ duration: 0.2 }}
          className="mt-4 text-center max-w-2xl mx-auto"
        >
          <span className="text-xs font-mono uppercase tracking-wider" style={{ color: active.color }}>
            {active.title} — {active.subtitle}
          </span>
          <p className="text-sm text-[#94A3B8] mt-1">{active.detail}</p>
        </motion.div>
      </AnimatePresence>
    </div>
  );
}
