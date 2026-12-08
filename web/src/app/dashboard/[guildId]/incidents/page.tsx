"use client";

import { useCallback, useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { motion, AnimatePresence } from "framer-motion";
import { AlertOctagon, Check, XCircle } from "lucide-react";
import { AuthUser, SecurityDashboardData, apiFetch } from "@/lib/api";
import { DashboardShell } from "@/components/DashboardShell";
import { DashboardSkeleton } from "@/components/DashboardSkeleton";

export default function IncidentCenterPage() {
  const params = useParams<{ guildId: string }>();
  const guildId = params.guildId;
  const [incidents, setIncidents] = useState<Array<Record<string, any>>>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [severityFilter, setSeverityFilter] = useState<string>("all");
  const [csrfToken, setCsrfToken] = useState<string>("");
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    const res = await apiFetch<SecurityDashboardData>(`/api/guilds/${guildId}/security`);
    setLoading(false);
    if (!res.ok || !res.data) {
      setError(res.error || "Unable to load incidents.");
      return;
    }
    setError(null);
    setIncidents(res.data.incidents || []);
  }, [guildId]);

  useEffect(() => {
    apiFetch<AuthUser>("/api/auth/me").then((r) => {
      if (r.ok && r.data?.csrf_token) setCsrfToken(r.data.csrf_token);
    });
    load();
  }, [load]);

  async function setStatus(incId: number, status: "acknowledged" | "closed") {
    const res = await apiFetch(`/api/guilds/${guildId}/security/incidents/${incId}/status`, {
      method: "POST",
      headers: csrfToken ? { "X-CSRF-Token": csrfToken } : {},
      body: JSON.stringify({ status }),
    });
    if (res.ok) await load();
    else setError(res.error || "Failed to update incident.");
  }

  const filtered = incidents.filter(
    (i) => severityFilter === "all" || String(i.severity || "medium").toLowerCase() === severityFilter
  );

  return (
    <DashboardShell guildId={guildId}>
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 pb-5 mb-6">
        <div className="flex items-center gap-3">
          <AlertOctagon className="w-6 h-6 text-[#F59E0B]" />
          <h1 className="text-xl font-bold text-[#F8FAFC]">Incident Center</h1>
        </div>
        <div className="flex gap-2">
          {["all", "critical", "high", "medium"].map((sev) => (
            <button
              key={sev}
              onClick={() => setSeverityFilter(sev)}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold capitalize border cursor-pointer ${
                severityFilter === sev
                  ? "bg-[#8B5CF6] border-[#8B5CF6] text-white"
                  : "bg-[#171D2E] border-slate-700 text-[#94A3B8]"
              }`}
            >
              {sev}
            </button>
          ))}
        </div>
      </div>

      {error && (
        <div className="mb-4 rounded-xl bg-[#EF4444]/10 border border-[#EF4444]/40 px-4 py-3 text-sm text-[#EF4444]">
          {error}
        </div>
      )}

      {loading ? (
        <DashboardSkeleton rows={4} />
      ) : (
        <div className="space-y-3">
          <AnimatePresence>
            {filtered.map((inc) => (
              <motion.div
                key={inc.id}
                layout
                initial={{ opacity: 0, y: 6 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -6 }}
                transition={{ duration: 0.18 }}
                className="rounded-xl bg-[#171D2E] border border-slate-800 p-4 flex flex-wrap items-center justify-between gap-4 hover:border-slate-700 transition"
              >
            <div>
              <div className="flex items-center gap-2">
                <span className="font-mono text-xs text-[#22D3EE]">#{inc.id}</span>
                <span className="font-semibold text-sm text-[#F8FAFC]">{inc.action_type}</span>
                <span className="text-[11px] px-2 py-0.5 rounded bg-[#101421] text-[#94A3B8]">
                  {inc.status || "open"}
                </span>
              </div>
              <p className="text-xs text-[#94A3B8] mt-1">{inc.details}</p>
            </div>
            <div className="flex gap-2">
              <button
                onClick={() => setStatus(inc.id, "acknowledged")}
                className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-[#101421] border border-slate-700 text-xs text-[#22D3EE] hover:border-[#22D3EE] cursor-pointer"
              >
                <Check className="w-3.5 h-3.5" /> Ack
              </button>
              <button
                onClick={() => setStatus(inc.id, "closed")}
                className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-[#101421] border border-slate-700 text-xs text-[#22C55E] hover:border-[#22C55E] cursor-pointer"
              >
                <XCircle className="w-3.5 h-3.5" /> Close
              </button>
            </div>
              </motion.div>
            ))}
          </AnimatePresence>
          {filtered.length === 0 && (
            <div className="rounded-xl bg-[#171D2E] border border-slate-800 p-6 text-sm text-[#94A3B8]">
              No incidents match this filter.
            </div>
          )}
        </div>
      )}
    </DashboardShell>
  );
}
