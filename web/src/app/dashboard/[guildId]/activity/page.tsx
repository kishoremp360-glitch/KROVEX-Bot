"use client";

import { useCallback, useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { Activity } from "lucide-react";
import { SecurityDashboardData, apiFetch } from "@/lib/api";
import { DashboardShell } from "@/components/DashboardShell";
import { DashboardSkeleton } from "@/components/DashboardSkeleton";

export default function StaffActivityPage() {
  const { guildId } = useParams<{ guildId: string }>();
  const [cases, setCases] = useState<Array<Record<string, any>>>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [err, setErr] = useState<string | null>(null);

  const load = useCallback(async () => {
    const r = await apiFetch<SecurityDashboardData>(`/api/guilds/${guildId}/security`);
    setLoading(false);
    if (r.ok && r.data) {
      setCases(r.data.moderation_cases || []);
      setErr(null);
    } else {
      setErr(r.error || "Unable to load moderation activity.");
    }
  }, [guildId]);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <DashboardShell guildId={guildId}>
      <div className="flex items-center gap-3 border-b border-slate-200 pb-5 mb-6">
        <Activity className="w-6 h-6 text-[#6D5CE7]" />
        <h1 className="text-xl font-bold text-[#172033]">Staff Activity &amp; Moderation Cases</h1>
      </div>

      {err && <div className="mb-4 rounded-xl bg-[#EF4444]/10 border border-[#EF4444]/40 px-4 py-3 text-sm text-[#EF4444]">{err}</div>}

      {loading ? (
        <DashboardSkeleton rows={5} />
      ) : (
        <div className="rounded-xl bg-[#EEF1F7] border border-slate-200 overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-[#FFFFFF] text-[#4F46E5] uppercase">
            <tr>
              <th className="px-4 py-3">Case</th>
              <th className="px-4 py-3">Action</th>
              <th className="px-4 py-3">Target</th>
              <th className="px-4 py-3">Moderator</th>
              <th className="px-4 py-3">Reason</th>
              <th className="px-4 py-3">Timestamp</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200 text-[#172033]">
            {cases.map((c) => (
              <tr key={c.case_id} className="hover:bg-[#FFFFFF]/60">
                <td className="px-4 py-3 font-mono text-[#4F46E5]">#{c.case_id}</td>
                <td className="px-4 py-3 font-semibold">{c.action}</td>
                <td className="px-4 py-3 font-mono text-[#5B6475]">{c.user_id}</td>
                <td className="px-4 py-3 font-mono text-[#5B6475]">{c.moderator_id}</td>
                <td className="px-4 py-3 text-[#5B6475]">{c.reason}</td>
                <td className="px-4 py-3 font-mono text-[#5B6475]">{c.created_at}</td>
              </tr>
            ))}
            {cases.length === 0 && (
              <tr>
                <td colSpan={6} className="px-4 py-6 text-center text-[#5B6475]">
                  No moderation cases recorded.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      )}
    </DashboardShell>
  );
}
