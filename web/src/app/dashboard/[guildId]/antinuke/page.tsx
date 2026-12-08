"use client";

import { useCallback, useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { ShieldAlert, Save } from "lucide-react";
import { AuthUser, SecurityDashboardData, apiFetch } from "@/lib/api";
import { DashboardShell } from "@/components/DashboardShell";

export default function AntiNukePage() {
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
      setErr(r.error || "Failed to load Anti-Nuke settings.");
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
        anti_nuke: Boolean(settings.anti_nuke),
        anti_bot: Boolean(settings.anti_bot),
        anti_webhook: Boolean(settings.anti_webhook),
        mass_ban_threshold: Number(settings.mass_ban_threshold ?? 3),
        mass_kick_threshold: Number(settings.mass_kick_threshold ?? 3),
        channel_del_threshold: Number(settings.channel_del_threshold ?? 3),
        role_del_threshold: Number(settings.role_del_threshold ?? 3),
        time_window_seconds: Number(settings.time_window_seconds ?? 15),
      }),
    });
    setSaving(false);
    if (res.ok) setMsg("Anti-Nuke thresholds saved.");
    else setErr(res.error || "Save failed.");
  }

  return (
    <DashboardShell guildId={guildId}>
      <div className="flex items-center gap-3 border-b border-slate-800 pb-5 mb-6">
        <ShieldAlert className="w-6 h-6 text-[#8B5CF6]" />
        <h1 className="text-xl font-bold text-[#F8FAFC]">Anti-Nuke Thresholds &amp; Modules</h1>
      </div>

      {err && <div className="mb-4 rounded-xl bg-[#EF4444]/10 border border-[#EF4444]/40 px-4 py-3 text-sm text-[#EF4444]">{err}</div>}
      {msg && <div className="mb-4 rounded-xl bg-[#22C55E]/10 border border-[#22C55E]/40 px-4 py-3 text-sm text-[#22C55E]">{msg}</div>}

      {settings && (
        <form onSubmit={save} className="rounded-xl bg-[#171D2E] border border-slate-800 p-6 space-y-6">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            {[
              { key: "anti_nuke", label: "Anti-Nuke Shield" },
              { key: "anti_bot", label: "Unauthorized Bot Guard" },
              { key: "anti_webhook", label: "Webhook Guard" },
            ].map((t) => (
              <label key={t.key} className="flex items-center justify-between p-3 rounded-lg bg-[#101421] border border-slate-800 cursor-pointer">
                <span className="text-sm text-[#F8FAFC]">{t.label}</span>
                <input
                  type="checkbox"
                  checked={Boolean(settings[t.key])}
                  onChange={(e) => setSettings({ ...settings, [t.key]: e.target.checked })}
                  className="accent-[#8B5CF6] w-4 h-4"
                />
              </label>
            ))}
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {[
              { key: "mass_ban_threshold", label: "Mass Ban Threshold (1–20)", min: 1, max: 20 },
              { key: "mass_kick_threshold", label: "Mass Kick Threshold (1–20)", min: 1, max: 20 },
              { key: "channel_del_threshold", label: "Channel Delete Threshold (1–20)", min: 1, max: 20 },
              { key: "role_del_threshold", label: "Role Delete Threshold (1–20)", min: 1, max: 20 },
              { key: "time_window_seconds", label: "Detection Window (5–120s)", min: 5, max: 120 },
            ].map((f) => (
              <div key={f.key}>
                <label className="block text-xs text-[#94A3B8] mb-1.5">{f.label}</label>
                <input
                  type="number"
                  min={f.min}
                  max={f.max}
                  value={Number(settings[f.key] ?? f.min)}
                  onChange={(e) => setSettings({ ...settings, [f.key]: Number(e.target.value) })}
                  className="w-full px-3 py-2 rounded-lg bg-[#101421] border border-slate-700 text-sm text-[#F8FAFC]"
                />
              </div>
            ))}
          </div>

          <button
            type="submit"
            disabled={saving}
            className="inline-flex items-center gap-2 px-5 py-2.5 rounded-lg bg-[#8B5CF6] hover:bg-[#7C3AED] text-sm font-semibold text-white cursor-pointer"
          >
            <Save className="w-4 h-4" /> Save Anti-Nuke Policy
          </button>
        </form>
      )}
    </DashboardShell>
  );
}
