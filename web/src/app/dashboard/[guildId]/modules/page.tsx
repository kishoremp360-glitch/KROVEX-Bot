"use client";

import { useCallback, useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { Layers, Ticket, TrendingUp, Coins, ShoppingBag, Gamepad2 } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { DashboardShell } from "@/components/DashboardShell";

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
    { key: "tickets", label: "Tickets", icon: Ticket },
    { key: "leveling", label: "Leveling", icon: TrendingUp },
    { key: "economy", label: "Economy", icon: Coins },
    { key: "shop", label: "Shop", icon: ShoppingBag },
    { key: "minigames", label: "Minigames", icon: Gamepad2 },
  ];

  return (
    <DashboardShell guildId={guildId}>
      <div className="flex items-center gap-3 border-b border-slate-800 pb-5 mb-6">
        <Layers className="w-6 h-6 text-[#22D3EE]" />
        <h1 className="text-xl font-bold text-[#F8FAFC]">All-in-One Server Modules</h1>
      </div>

      {err && <div className="mb-4 rounded-xl bg-[#EF4444]/10 border border-[#EF4444]/40 px-4 py-3 text-sm text-[#EF4444]">{err}</div>}

      {!data ? (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          {[1, 2, 3, 4].map((n) => (
            <div key={n} className="h-40 rounded-xl bg-[#171D2E] border border-slate-800 animate-pulse" />
          ))}
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          {cards.map((c) => (
            <div key={c.key} className="rounded-xl bg-[#171D2E] border border-slate-800 p-5">
              <div className="flex items-center gap-2.5 mb-3">
                <c.icon className="w-5 h-5 text-[#8B5CF6]" />
                <h2 className="text-base font-bold text-[#F8FAFC]">{c.label}</h2>
              </div>
              <pre className="text-xs text-[#94A3B8] bg-[#101421] border border-slate-800 rounded-lg p-3 max-h-56 overflow-auto">
                {JSON.stringify(data[c.key] || {}, null, 2)}
              </pre>
            </div>
          ))}
        </div>
      )}
    </DashboardShell>
  );
}
