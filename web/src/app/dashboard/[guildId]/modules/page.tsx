"use client";

import { useCallback, useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { motion } from "framer-motion";
import { Layers, Ticket, TrendingUp, Coins, ShoppingBag, Gamepad2, RefreshCw } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { DashboardShell } from "@/components/DashboardShell";
import { DashboardSkeleton } from "@/components/DashboardSkeleton";

export default function AllInOneModulesPage() {
  const { guildId } = useParams<{ guildId: string }>();
  const [data, setData] = useState<Record<string, any> | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const load = useCallback(async () => {
    const r = await apiFetch<Record<string, any>>(`/api/guilds/${guildId}/modules`);
    if (r.ok && r.data) {
      setData(r.data);
      setErr(null);
    } else {
      setErr(r.error || "Unable to load module summaries.");
    }
  }, [guildId]);

  useEffect(() => {
    load();
  }, [load]);

  const cards = [
    { key: "tickets", label: "Tickets", icon: Ticket, desc: "Support panel & open ticket telemetry" },
    { key: "leveling", label: "Leveling", icon: TrendingUp, desc: "Member XP & rank progression state" },
    { key: "economy", label: "Economy", icon: Coins, desc: "Server currency & ledger summary" },
    { key: "shop", label: "Shop", icon: ShoppingBag, desc: "Configured store items & prices" },
    { key: "minigames", label: "Minigames", icon: Gamepad2, desc: "Interactive minigame activity" },
  ];

  return (
    <DashboardShell guildId={guildId}>
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-200 pb-5 mb-6">
        <div className="flex items-center gap-3">
          <Layers className="w-6 h-6 text-[#4F46E5]" />
          <div>
            <h1 className="text-xl font-bold text-[#172033]">All-in-One Server Modules</h1>
            <p className="text-xs text-[#5B6475]">
              Isolated multipurpose subsystems running alongside KROVEX Security
            </p>
          </div>
        </div>
        <button
          onClick={load}
          className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-[#EEF1F7] border border-slate-300 text-xs text-[#172033] hover:border-[#4F46E5] cursor-pointer transition"
        >
          <RefreshCw className="w-3.5 h-3.5" /> Refresh
        </button>
      </div>

      {err && (
        <div className="mb-4 rounded-xl bg-[#EF4444]/10 border border-[#EF4444]/40 px-4 py-3 text-sm text-[#EF4444]">
          {err}
        </div>
      )}

      {!data ? (
        <DashboardSkeleton rows={4} />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          {cards.map((c, idx) => {
            const mod = data[c.key] || {};
            const entries = Object.entries(mod);
            return (
              <motion.div
                key={c.key}
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.22, delay: idx * 0.04 }}
                className="rounded-xl bg-[#EEF1F7] border border-slate-200 p-5 space-y-4"
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2.5">
                    <div className="w-9 h-9 rounded-lg bg-[#FFFFFF] border border-slate-200 flex items-center justify-center text-[#6D5CE7]">
                      <c.icon className="w-4 h-4" />
                    </div>
                    <div>
                      <h2 className="text-base font-bold text-[#172033]">{c.label}</h2>
                      <p className="text-[11px] text-[#5B6475]">{c.desc}</p>
                    </div>
                  </div>
                  <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-[#FFFFFF] text-[#4F46E5]">
                    {entries.length} fields
                  </span>
                </div>

                {entries.length === 0 ? (
                  <div className="rounded-lg bg-[#FFFFFF] border border-slate-200/80 p-3 text-xs text-[#5B6475]">
                    No module telemetry recorded for this server yet.
                  </div>
                ) : (
                  <div className="grid grid-cols-2 gap-2.5">
                    {entries.slice(0, 6).map(([k, v]) => (
                      <div
                        key={k}
                        className="rounded-lg bg-[#FFFFFF] border border-slate-200/80 px-3 py-2"
                      >
                        <div className="text-[10px] font-mono uppercase text-[#5B6475] truncate">
                          {k.replace(/_/g, " ")}
                        </div>
                        <div className="text-xs font-semibold text-[#172033] mt-0.5 truncate">
                          {typeof v === "object" ? JSON.stringify(v) : String(v)}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </motion.div>
            );
          })}
        </div>
      )}
    </DashboardShell>
  );
}
