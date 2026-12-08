"use client";

import { useCallback, useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { Radar, Save } from "lucide-react";
import { AuthUser, SecurityDashboardData, apiFetch } from "@/lib/api";
import { DashboardShell } from "@/components/DashboardShell";

export default function AntiRaidPage() {
  const { guildId } = useParams<{ guildId: string }>();
  const [settings, setSettings] = useState<Record<string, any> | null>(null);
  const [csrfToken, setCsrfToken] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    const r = await apiFetch<SecurityDashboardData>(`/api/guilds/${guildId}/security`);
    if (r.ok && r.data) {
      setSettings(r.data.settings || {});
      setErr(null);
    } else {
      setErr(r.error || "Failed to load Anti-Raid settings.");
    }
  }, [guildId]);

  useEffect(() => {
    apiFetch<AuthUser>("/api/auth/me").then((r) => {
      if (r.ok && r.data?.csrf_token) setCsrfToken(r.data.csrf_token);
    });
    load();
  }, [load]);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    if (!settings) return;
    setSaving(true);
    setMsg(null);
    const res = await apiFetch(`/api/guilds/${guildId}/security/settings`, {
      method: "POST",
      headers: csrfToken ? { "X-CSRF-Token": csrfToken } : {},
      body: JSON.stringify({
        anti_raid: Boolean(settings.anti_raid),
        auto_lockdown_enabled: Boolean(settings.auto_lockdown_enabled),
        join_rate_max: Number(settings.join_rate_max ?? 5),
        join_rate_seconds: Number(settings.join_rate_seconds ?? 10),
        account_age_threshold_hours: Number(settings.account_age_threshold_hours ?? 24),
      }),
    });
    setSaving(false);
    if (res.ok) setMsg("Anti-Raid configuration saved.");
    else setErr(res.error || "Save failed.");
  }

  return (
    <DashboardShell guildId={guildId}>
      <div className="flex items-center gap-3 border-b border-slate-800 pb-5 mb-6">
        <Radar className="w-6 h-6 text-[#22D3EE]" />
        <h1 className="text-xl font-bold text-[#F8FAFC]">Anti-Raid &amp; Join Risk Signals</h1>
      </div>

      {err && <div className="mb-4 rounded-xl bg-[#EF4444]/10 border border-[#EF4444]/40 px-4 py-3 text-sm text-[#EF4444]">{err}</div>}
      {msg && <div className="mb-4 rounded-xl bg-[#22C55E]/10 border border-[#22C55E]/40 px-4 py-3 text-sm text-[#22C55E]">{msg}</div>}

      {settings && (
        <form onSubmit={save} className="rounded-xl bg-[#171D2E] border border-slate-800 p-6 space-y-6">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <label className="flex items-center justify-between p-3 rounded-lg bg-[#101421] border border-slate-800 cursor-pointer">
              <span className="text-sm text-[#F8FAFC]">Anti-Raid Detection</span>
              <input
                type="checkbox"
                checked={Boolean(settings.anti_raid)}
                onChange={(e) => setSettings({ ...settings, anti_raid: e.target.checked })}
                className="accent-[#8B5CF6] w-4 h-4"
              />
            </label>
            <label className="flex items-center justify-between p-3 rounded-lg bg-[#101421] border border-slate-800 cursor-pointer">
              <span className="text-sm text-[#F8FAFC]">Auto-Lockdown on Burst (15m auto-unlock)</span>
              <input
                type="checkbox"
                checked={Boolean(settings.auto_lockdown_enabled)}
                onChange={(e) => setSettings({ ...settings, auto_lockdown_enabled: e.target.checked })}
                className="accent-[#8B5CF6] w-4 h-4"
              />
            </label>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div>
              <label className="block text-xs text-[#94A3B8] mb-1.5">Max Joins in Burst (2–50)</label>
              <input
                type="number"
                min={2}
                max={50}
                value={Number(settings.join_rate_max ?? 5)}
                onChange={(e) => setSettings({ ...settings, join_rate_max: Number(e.target.value) })}
                className="w-full px-3 py-2 rounded-lg bg-[#101421] border border-slate-700 text-sm text-[#F8FAFC]"
              />
            </div>
            <div>
              <label className="block text-xs text-[#94A3B8] mb-1.5">Burst Window (5–60s)</label>
              <input
                type="number"
                min={5}
                max={60}
                value={Number(settings.join_rate_seconds ?? 10)}
                onChange={(e) => setSettings({ ...settings, join_rate_seconds: Number(e.target.value) })}
                className="w-full px-3 py-2 rounded-lg bg-[#101421] border border-slate-700 text-sm text-[#F8FAFC]"
              />
            </div>
            <div>
              <label className="block text-xs text-[#94A3B8] mb-1.5">Account-Age Signal (0–720h)</label>
              <input
                type="number"
                min={0}
                max={720}
                value={Number(settings.account_age_threshold_hours ?? 24)}
                onChange={(e) => setSettings({ ...settings, account_age_threshold_hours: Number(e.target.value) })}
                className="w-full px-3 py-2 rounded-lg bg-[#101421] border border-slate-700 text-sm text-[#F8FAFC]"
              />
            </div>
          </div>

          <button
            type="submit"
            disabled={saving}
            className="inline-flex items-center gap-2 px-5 py-2.5 rounded-lg bg-[#8B5CF6] hover:bg-[#7C3AED] text-sm font-semibold text-white cursor-pointer"
          >
            <Save className="w-4 h-4" /> Save Anti-Raid Policy
          </button>
        </form>
      )}
    </DashboardShell>
  );
}
