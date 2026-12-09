"use client";

import { useCallback, useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { motion, AnimatePresence } from "framer-motion";
import { Database, Camera, RotateCcw } from "lucide-react";
import { AuthUser, apiFetch } from "@/lib/api";
import { DashboardShell } from "@/components/DashboardShell";
import { ConfirmModal } from "@/components/ConfirmModal";
import { DashboardSkeleton } from "@/components/DashboardSkeleton";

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
  const [notice, setNotice] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [confirmOpen, setConfirmOpen] = useState(false);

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
    setNotice(null);
    const res = await apiFetch(`/api/guilds/${guildId}/security/snapshots`, {
      method: "POST",
      headers: csrfToken ? { "X-CSRF-Token": csrfToken } : {},
    });
    setSaving(false);
    if (res.ok) {
      setNotice("New SHA-256 guild structure snapshot saved.");
      await load();
    } else {
      setError(res.error || "Failed to capture snapshot.");
    }
  }

  async function restoreMissing() {
    setSaving(true);
    setNotice(null);
    const res = await apiFetch<{ restored_roles: number; restored_channels: number }>(
      `/api/guilds/${guildId}/security/snapshots/restore`,
      {
        method: "POST",
        headers: csrfToken ? { "X-CSRF-Token": csrfToken } : {},
      }
    );
    setSaving(false);
    if (res.ok) {
      setNotice(
        `Restored ${res.data?.restored_roles ?? 0} role(s) and ${res.data?.restored_channels ?? 0} text channel(s) safely (dangerous permissions stripped).`
      );
      await load();
    } else {
      setError(res.error || "Snapshot restore failed.");
    }
  }

  return (
    <DashboardShell guildId={guildId}>
      <ConfirmModal
        open={confirmOpen}
        title="Confirm Owner Structure Restore"
        description="KROVEX will recreate missing roles and text channels from your latest snapshot. Dangerous permissions (Administrator, Manage Guild, Manage Roles, Ban/Kick) are intentionally stripped for safety."
        confirmLabel="Restore Missing Structure"
        onCancel={() => setConfirmOpen(false)}
        onConfirm={() => {
          setConfirmOpen(false);
          restoreMissing();
        }}
      />

      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 pb-5 mb-6">
        <div className="flex items-center gap-3">
          <Database className="w-6 h-6 text-[#8B5CF6]" />
          <h1 className="text-xl font-bold text-[#F8FAFC]">Server Integrity &amp; Snapshots</h1>
        </div>
        <div className="flex gap-2">
          <button
            disabled={saving}
            onClick={captureSnapshot}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-[#8B5CF6] hover:bg-[#7C3AED] text-xs font-semibold text-white cursor-pointer"
          >
            <Camera className="w-4 h-4" /> Capture Snapshot
          </button>
          <button
            disabled={saving || !data?.snapshots?.length}
            onClick={() => setConfirmOpen(true)}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-[#171D2E] border border-[#22D3EE]/50 hover:border-[#22D3EE] text-xs font-semibold text-[#22D3EE] cursor-pointer disabled:opacity-40"
          >
            <RotateCcw className="w-4 h-4" /> Restore Missing
          </button>
        </div>
      </div>

      <AnimatePresence>
        {error && (
          <motion.div
            initial={{ opacity: 0, y: -6 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -6 }}
            transition={{ duration: 0.18 }}
            className="mb-4 rounded-xl bg-[#EF4444]/10 border border-[#EF4444]/40 px-4 py-3 text-sm text-[#EF4444]"
          >
            {error}
          </motion.div>
        )}
        {notice && (
          <motion.div
            initial={{ opacity: 0, y: -6 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -6 }}
            transition={{ duration: 0.18 }}
            className="mb-4 rounded-xl bg-[#22C55E]/10 border border-[#22C55E]/40 px-4 py-3 text-sm text-[#22C55E]"
          >
            {notice}
          </motion.div>
        )}
      </AnimatePresence>

      {!data && !error ? (
        <DashboardSkeleton rows={3} />
      ) : (
        <>
          {data?.latest_diff && (
            <motion.div
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.25 }}
              className="mb-6 rounded-xl bg-[#171D2E] border border-slate-800 p-5"
            >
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
            </motion.div>
          )}

          <div className="space-y-3">
            {(data?.snapshots || []).map((s, idx) => (
              <motion.div
                key={s.id}
                initial={{ opacity: 0, y: 6 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.18, delay: idx * 0.03 }}
                className="rounded-xl bg-[#171D2E] border border-slate-800 p-4 flex flex-wrap items-center justify-between gap-3 text-xs"
              >
                <div className="font-mono text-[#22D3EE]">SHA-256: {s.sha256.slice(0, 20)}...</div>
                <div className="text-[#94A3B8]">{s.created_at}</div>
              </motion.div>
            ))}
            {(!data?.snapshots || data.snapshots.length === 0) && (
              <div className="rounded-xl bg-[#171D2E] border border-slate-800 p-6 text-sm text-[#94A3B8]">
                No structure snapshots recorded yet. Click &quot;Capture Snapshot&quot; above.
              </div>
            )}
          </div>
        </>
      )}
    </DashboardShell>
  );
}
