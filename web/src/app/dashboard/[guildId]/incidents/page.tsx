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
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-200 pb-5 mb-6">
        <div className="flex items-center gap-3">
          <AlertOctagon className="w-6 h-6 text-[#B45309]" />
          <h1 className="text-xl font-bold text-[#172033]">Incident Center</h1>
        </div>
        <div className="flex gap-2">
          {["all", "critical", "high", "medium"].map((sev) => (
            <button
              key={sev}
              onClick={() => setSeverityFilter(sev)}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold capitalize border cursor-pointer ${
                severityFilter === sev
                  ? "bg-[#6D5CE7] border-[#6D5CE7] text-white"
                  : "bg-[#EEF1F7] border-slate-300 text-[#5B6475]"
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
                className="rounded-xl bg-[#EEF1F7] border border-slate-200 p-4 flex flex-wrap items-center justify-between gap-4 hover:border-slate-300 transition"
              >
            <div>
              <div className="flex items-center gap-2">
                <span className="font-mono text-xs text-[#4F46E5]">#{inc.id}</span>
                <span className="font-semibold text-sm text-[#172033]">{inc.action_type}</span>
                <span className="text-[11px] px-2 py-0.5 rounded bg-[#FFFFFF] text-[#5B6475]">
                  {inc.status || "open"}
                </span>
              </div>
              <p className="text-xs text-[#5B6475] mt-1">{inc.details}</p>
            </div>
            <div className="flex gap-2">
              <button
                onClick={() => setStatus(inc.id, "acknowledged")}
                className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-[#FFFFFF] border border-slate-300 text-xs text-[#4F46E5] hover:border-[#4F46E5] cursor-pointer"
              >
                <Check className="w-3.5 h-3.5" /> Ack
              </button>
              <button
                onClick={() => setStatus(inc.id, "closed")}
                className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-[#FFFFFF] border border-slate-300 text-xs text-[#15803D] hover:border-[#22C55E] cursor-pointer"
              >
                <XCircle className="w-3.5 h-3.5" /> Close
              </button>
            </div>
              </motion.div>
            ))}
          </AnimatePresence>
          {filtered.length === 0 && (
            <div className="rounded-xl bg-[#EEF1F7] border border-slate-200 p-6 text-sm text-[#5B6475]">
              No incidents match this filter.
            </div>
          )}
        </div>
      )}
    </DashboardShell>
  );
}
