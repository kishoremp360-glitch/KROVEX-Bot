"use client";

import { useState } from "react";
import { motion } from "framer-motion";
import { Hash, Lock, Unlock, ShieldCheck, RotateCcw } from "lucide-react";

interface ChannelRow {
  name: string;
  baseState: "open" | "readonly";
  snapshotLabel: string;
}

const CHANNELS: ChannelRow[] = [
  { name: "rules", baseState: "readonly", snapshotLabel: "Prior: @everyone = Deny" },
  { name: "announcements", baseState: "readonly", snapshotLabel: "Prior: @everyone = Deny" },
  { name: "general", baseState: "open", snapshotLabel: "Prior: @everyone = Allow" },
  { name: "media", baseState: "open", snapshotLabel: "Prior: @everyone = Allow" },
];

export function LockdownVisualizer() {
  const [locked, setLocked] = useState(false);

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-center">
      <div className="lg:col-span-5 space-y-4">
        <div className="text-xs font-mono uppercase tracking-wider text-[#22D3EE]">
          ZERO-BREAKAGE RECOVERY
        </div>
        <h3 className="text-2xl sm:text-3xl font-bold text-[#F8FAFC] leading-tight">
          Lockdown Without Breaking Read-Only Channels
        </h3>
        <p className="text-sm text-[#94A3B8] leading-relaxed">
          KROVEX snapshots every channel&apos;s <code className="text-[#22D3EE]">@everyone</code> overwrite in SQLite
          before locking—so <code className="text-[#8B5CF6]">/security unlockdown</code> restores your exact server
          permissions.
        </p>

        <div className="flex flex-wrap gap-3 pt-1">
          <button
            type="button"
            onClick={() => setLocked(true)}
            className={`inline-flex items-center gap-2 px-4 py-2.5 rounded-xl text-xs font-semibold border transition ${
              locked
                ? "bg-[#EF4444]/20 border-[#EF4444] text-[#F8FAFC] shadow-[0_0_20px_rgba(239,68,68,0.28)]"
                : "bg-[#171D2E] border-slate-700 text-[#F8FAFC] hover:border-[#EF4444]"
            }`}
          >
            <Lock className="w-3.5 h-3.5 text-[#EF4444]" /> Simulate Lockdown
          </button>
          <button
            type="button"
            onClick={() => setLocked(false)}
            className={`inline-flex items-center gap-2 px-4 py-2.5 rounded-xl text-xs font-semibold border transition ${
              !locked
                ? "bg-[#22C55E]/15 border-[#22C55E] text-[#F8FAFC]"
                : "bg-[#171D2E] border-slate-700 text-[#F8FAFC] hover:border-[#22C55E]"
            }`}
          >
            <RotateCcw className="w-3.5 h-3.5 text-[#22C55E]" /> Run /security unlockdown
          </button>
        </div>
      </div>

      {/* Visual Discord Channel Tree */}
      <div className="lg:col-span-7">
        <div className="rounded-2xl bg-[#0B0F1A]/90 border border-slate-800/90 p-5 space-y-2.5">
          <div className="flex items-center justify-between text-[11px] font-mono text-[#94A3B8] pb-2 border-b border-slate-800/80">
            <span>GUILD CHANNELS // OVERWRITE STATE</span>
            <span className={locked ? "text-[#EF4444]" : "text-[#22C55E]"}>
              {locked ? "LOCKDOWN ENGAGED (15M AUTO-UNLOCK)" : "NORMAL OPERATION"}
            </span>
          </div>

          {CHANNELS.map((ch) => {
            const isCurrentlyLocked = locked || ch.baseState === "readonly";
            const statusText = locked
              ? ch.baseState === "readonly"
                ? "Snapshot Saved (Stays Read-Only)"
                : "Locked by KROVEX"
              : ch.baseState === "readonly"
                ? "Restored Read-Only"
                : "Restored Open";

            return (
              <motion.div
                key={ch.name}
                layout
                className="flex items-center justify-between gap-3 px-3.5 py-2.5 rounded-xl bg-[#101421]/85 border border-slate-800/80"
              >
                <div className="flex items-center gap-2.5 min-w-0">
                  <Hash className="w-4 h-4 text-[#94A3B8] shrink-0" />
                  <span className="text-sm font-medium text-[#F8FAFC]">{ch.name}</span>
                  <span className="hidden sm:inline text-[11px] font-mono text-slate-500 truncate">
                    {ch.snapshotLabel}
                  </span>
                </div>

                <div className="flex items-center gap-2 shrink-0">
                  <span
                    className={`text-[11px] font-mono px-2.5 py-0.5 rounded-full border inline-flex items-center gap-1 ${
                      locked && ch.baseState === "open"
                        ? "text-[#EF4444] border-[#EF4444]/40 bg-[#EF4444]/10"
                        : ch.baseState === "readonly"
                          ? "text-[#22D3EE] border-[#22D3EE]/35 bg-[#22D3EE]/10"
                          : "text-[#22C55E] border-[#22C55E]/35 bg-[#22C55E]/10"
                    }`}
                  >
                    {isCurrentlyLocked ? (
                      ch.baseState === "readonly" && !locked ? (
                        <ShieldCheck className="w-3 h-3" />
                      ) : (
                        <Lock className="w-3 h-3" />
                      )
                    ) : (
                      <Unlock className="w-3 h-3" />
                    )}
                    {statusText}
                  </span>
                </div>
              </motion.div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
