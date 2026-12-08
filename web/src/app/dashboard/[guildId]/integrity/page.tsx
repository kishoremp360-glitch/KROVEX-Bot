"use client";

import { useCallback, useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { Database, Camera } from "lucide-react";
import { AuthUser, apiFetch } from "@/lib/api";
import { DashboardShell } from "@/components/DashboardShell";

interface SnapshotResponse {
  snapshots: Array<{ id: number; created_by: number; sha256: string; created_at: string }>;
  latest_diff: {
    missing_roles: string[];
    missing_channels: string[];
    modified_roles: string[];
  } | null;
}

export default function ServerIntegrityPage() {
  const params = useParams<{ guildId: string }>();
  const guildId = params.guildId;
  const [data, setData] = useState<SnapshotResponse | null>(null);
  const [csrfToken, setCsrfToken] = useState<string>("");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    const res = await apiFetch<SnapshotResponse>(`/api/guilds/${guildId}/security/snapshots`);
    if (!res.ok || !res.data) {
      setError(res.error || "Unable to load structure snapshots.");
      return;
    }
    setError(null);
    setData(res.data);
  }, [guildId]);

  useEffect(() => {
    apiFetch<AuthUser>("/api/auth/me").then((r) => {
      if (r.ok && r.data?.csrf_token) setCsrfToken(r.data.csrf_token);
    });
    load();
  }, [load]);

  async function captureSnapshot() {
    setSaving(true);
    const res = await apiFetch(`/api/guilds/${guildId}/security/snapshots`, {
      method: "POST",
      headers: csrfToken ? { "X-CSRF-Token": csrfToken } : {},
    });
    setSaving(false);
    if (res.ok) await load();
    else setError(res.error || "Failed to capture snapshot.");
  }

  return (
    <DashboardShell guildId={guildId}>
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 pb-5 mb-6">
        <div className="flex items-center gap-3">
          <Database className="w-6 h-6 text-[#8B5CF6]" />
          <h1 className="text-xl font-bold text-[#F8FAFC]">Server Integrity &amp; Snapshots</h1>
        </div>
        <button
          disabled={saving}
          onClick={captureSnapshot}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-[#8B5CF6] hover:bg-[#7C3AED] text-xs font-semibold text-white cursor-pointer"
        >
          <Camera className="w-4 h-4" /> Capture Snapshot
        </button>
      </div>

      {error && (
        <div className="mb-4 rounded-xl bg-[#EF4444]/10 border border-[#EF4444]/40 px-4 py-3 text-sm text-[#EF4444]">
          {error}
        </div>
      )}

      {data?.latest_diff && (
        <div className="mb-6 rounded-xl bg-[#171D2E] border border-slate-800 p-5">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-[#22D3EE] mb-3">
            Live Diff vs. Latest Snapshot
          </h2>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 text-xs">
            <div className="p-3 rounded-lg bg-[#101421] border border-slate-800">
              <div className="text-[#94A3B8]">Missing Roles</div>
              <div className="text-base font-bold text-[#F8FAFC] mt-1">
                {data.latest_diff.missing_roles.length}
              </div>
            </div>
            <div className="p-3 rounded-lg bg-[#101421] border border-slate-800">
              <div className="text-[#94A3B8]">Missing Channels</div>
              <div className="text-base font-bold text-[#F8FAFC] mt-1">
                {data.latest_diff.missing_channels.length}
              </div>
            </div>
            <div className="p-3 rounded-lg bg-[#101421] border border-slate-800">
              <div className="text-[#94A3B8]">Modified Role Perms</div>
              <div className="text-base font-bold text-[#F8FAFC] mt-1">
                {data.latest_diff.modified_roles.length}
              </div>
            </div>
          </div>
        </div>
      )}

      <div className="space-y-3">
        {(data?.snapshots || []).map((s) => (
          <div
            key={s.id}
            className="rounded-xl bg-[#171D2E] border border-slate-800 p-4 flex flex-wrap items-center justify-between gap-3 text-xs"
          >
            <div className="font-mono text-[#22D3EE]">SHA-256: {s.sha256.slice(0, 20)}...</div>
            <div className="text-[#94A3B8]">{s.created_at}</div>
          </div>
        ))}
        {(!data?.snapshots || data.snapshots.length === 0) && (
          <div className="rounded-xl bg-[#171D2E] border border-slate-800 p-6 text-sm text-[#94A3B8]">
            No structure snapshots recorded yet. Click &quot;Capture Snapshot&quot; above.
          </div>
        )}
      </div>
    </DashboardShell>
  );
}
