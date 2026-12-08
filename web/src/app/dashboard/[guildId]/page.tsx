"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { motion } from "framer-motion";
import { ArrowLeft, RefreshCw, ShieldAlert, ShieldCheck, Activity } from "lucide-react";
import { AuthUser, SecurityDashboardData, apiFetch } from "@/lib/api";

const TOGGLES = [
  { key: "anti_nuke", label: "Anti-Nuke Engine" },
  { key: "anti_raid", label: "Anti-Raid Protection" },
  { key: "anti_spam", label: "Anti-Spam" },
  { key: "anti_phishing", label: "Anti-Phishing" },
  { key: "anti_bot", label: "Anti-Bot" },
  { key: "anti_webhook", label: "Anti-Webhook" },
  { key: "auto_lockdown_enabled", label: "Auto-Lockdown (15m expiry)" },
];

export default function GuildSecurityDashboardPage() {
  const params = useParams<{ guildId: string }>();
  const guildId = params.guildId;

  const [data, setData] = useState<SecurityDashboardData | null>(null);
  const [csrfToken, setCsrfToken] = useState<string>("");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const loadData = useCallback(async () => {
    const res = await apiFetch<SecurityDashboardData>(`/api/guilds/${guildId}/security`);
    if (!res.ok || !res.data) {
      setError(res.error || "Access denied or unable to load guild security data.");
      return;
    }
    setError(null);
    setData(res.data);
  }, [guildId]);

  useEffect(() => {
    apiFetch<AuthUser>("/api/auth/me").then((r) => {
      if (r.ok && r.data?.csrf_token) setCsrfToken(r.data.csrf_token);
    });
    loadData();
    const timer = setInterval(loadData, 10000);
    return () => clearInterval(timer);
  }, [loadData]);

  async function updateSetting(patch: Record<string, any>) {
    setSaving(true);
    const res = await apiFetch(`/api/guilds/${guildId}/security/settings`, {
      method: "POST",
      headers: csrfToken ? { "X-CSRF-Token": csrfToken } : {},
      body: JSON.stringify(patch),
    });
    setSaving(false);
    if (res.ok) {
      await loadData();
    } else {
      setError(res.error || "Failed to update setting.");
    }
  }

  const healthScore = useMemo(() => {
    if (!data?.settings) return 0;
    const activeCount = TOGGLES.filter((t) => Boolean(data.settings[t.key])).length;
    const lvl = Number(data.settings.response_level ?? 3);
    return Math.min(100, Math.round((activeCount / TOGGLES.length) * 80 + (lvl >= 2 ? 20 : 10)));
  }, [data]);

  return (
    <div className="min-h-screen cyber-grid">
      <div className="max-w-6xl mx-auto px-6 py-8">
        <div className="flex flex-wrap items-center justify-between gap-4 border-b border-zinc-800 pb-5 mb-6">
          <div className="flex items-center gap-3">
            <Link href="/dashboard" className="text-zinc-400 hover:text-white transition">
              <ArrowLeft className="w-5 h-5" />
            </Link>
            <ShieldCheck className="w-6 h-6 text-[#22C55E]" />
            <div>
              <h1 className="text-xl font-bold text-white">Security Control Panel</h1>
              <p className="text-xs text-zinc-400 inline-flex items-center gap-1.5">
                <Activity className="w-3 h-3 text-[#22D3EE] animate-pulse" />
                Guild {guildId} • Live Auto-Refresh (10s)
              </p>
            </div>
          </div>
          <button
            onClick={loadData}
            className="inline-flex items-center gap-2 px-3.5 py-2 rounded-lg bg-zinc-900 border border-zinc-700 text-xs text-zinc-200 hover:border-[#22D3EE] transition cursor-pointer"
          >
            <RefreshCw className="w-3.5 h-3.5" /> Refresh Now
          </button>
        </div>

        {error && (
          <div className="mb-6 rounded-xl bg-[#EF4444]/10 border border-[#EF4444]/40 px-4 py-3 text-sm text-[#EF4444] flex items-center gap-2">
            <ShieldAlert className="w-4 h-4" /> {error}
          </div>
        )}

        {!data ? (
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
            {[1, 2, 3].map((n) => (
              <div key={n} className="h-56 rounded-2xl bg-[#18181B] border border-zinc-800 animate-pulse" />
            ))}
          </div>
        ) : (
          <motion.div
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.35 }}
            className="space-y-6"
          >
            {/* Security Health Score Bar */}
            <div className="rounded-2xl bg-[#18181B] border border-zinc-800 p-5">
              <div className="flex items-center justify-between mb-2">
                <span className="text-xs font-semibold uppercase tracking-wider text-[#22D3EE]">
                  Guild Security Health Score
                </span>
                <span className="text-sm font-bold text-white">{healthScore}%</span>
              </div>
              <div className="w-full h-2.5 rounded-full bg-[#09090B] overflow-hidden border border-zinc-800">
                <motion.div
                  initial={{ width: 0 }}
                  animate={{ width: `${healthScore}%` }}
                  transition={{ duration: 0.6 }}
                  className="h-full rounded-full bg-gradient-to-r from-[#8B5CF6] to-[#22C55E]"
                />
              </div>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
              <div className="lg:col-span-2 rounded-2xl bg-[#18181B] border border-zinc-800 p-6">
                <h2 className="text-sm font-semibold text-[#22D3EE] uppercase tracking-wider mb-4">
                  Protection Modules
                </h2>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  {TOGGLES.map((t) => {
                    const enabled = Boolean(data.settings?.[t.key]);
                    return (
                      <button
                        key={t.key}
                        disabled={saving}
                        onClick={() => updateSetting({ [t.key]: !enabled })}
                        className="flex items-center justify-between px-4 py-3 rounded-xl bg-[#09090B] border border-zinc-800 hover:border-[#8B5CF6] transition text-left cursor-pointer"
                      >
                        <span className="text-sm text-zinc-200">{t.label}</span>
                        <span
                          className={`text-xs font-semibold px-2.5 py-0.5 rounded-full transition ${
                            enabled
                              ? "bg-[#22C55E]/15 text-[#22C55E]"
                              : "bg-[#EF4444]/15 text-[#EF4444]"
                          }`}
                        >
                          {enabled ? "ON" : "OFF"}
                        </span>
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="rounded-2xl bg-[#18181B] border border-zinc-800 p-6">
                <h2 className="text-sm font-semibold text-[#22D3EE] uppercase tracking-wider mb-4">
                  Response Level (0–4)
                </h2>
                <div className="space-y-2">
                  {[
                    { lvl: 0, label: "Level 0 — Monitor Only" },
                    { lvl: 1, label: "Level 1 — Alert Moderators" },
                    { lvl: 2, label: "Level 2 — Safe Containment" },
                    { lvl: 3, label: "Level 3 — Configured Containment" },
                    { lvl: 4, label: "Level 4 — Emergency Lockdown" },
                  ].map((opt) => {
                    const active = Number(data.settings?.response_level ?? 3) === opt.lvl;
                    return (
                      <button
                        key={opt.lvl}
                        disabled={saving}
                        onClick={() => updateSetting({ response_level: opt.lvl })}
                        className={`w-full text-left px-3 py-2 rounded-lg text-xs font-medium border transition cursor-pointer ${
                          active
                            ? "bg-[#8B5CF6]/20 border-[#8B5CF6] text-white"
                            : "bg-[#09090B] border-zinc-800 text-zinc-400 hover:text-zinc-200"
                        }`}
                      >
                        {opt.label}
                      </button>
                    );
                  })}
                </div>
              </div>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
              <div className="rounded-2xl bg-[#18181B] border border-zinc-800 p-5">
                <h3 className="text-sm font-semibold text-[#22D3EE] mb-3">
                  Security Incidents ({data.incidents?.length || 0})
                </h3>
                <div className="space-y-2 max-h-72 overflow-auto text-xs">
                  {(data.incidents || []).slice(0, 10).map((inc, idx) => (
                    <div key={idx} className="p-2.5 rounded-lg bg-[#09090B] border border-zinc-800">
                      <div className="font-semibold text-white">{inc.action_type}</div>
                      <div className="text-zinc-400 mt-0.5">{inc.details}</div>
                    </div>
                  ))}
                  {(!data.incidents || data.incidents.length === 0) && (
                    <p className="text-zinc-500">No recent incidents.</p>
                  )}
                </div>
              </div>

              <div className="rounded-2xl bg-[#18181B] border border-zinc-800 p-5">
                <h3 className="text-sm font-semibold text-[#22D3EE] mb-3">
                  AutoMod Violations ({data.automod_violations?.length || 0})
                </h3>
                <div className="space-y-2 max-h-72 overflow-auto text-xs">
                  {(data.automod_violations || []).slice(0, 10).map((v, idx) => (
                    <div key={idx} className="p-2.5 rounded-lg bg-[#09090B] border border-zinc-800">
                      <div className="font-semibold text-white">{v.rule_type}</div>
                      <div className="text-zinc-400 mt-0.5">{v.action_taken}</div>
                    </div>
                  ))}
                  {(!data.automod_violations || data.automod_violations.length === 0) && (
                    <p className="text-zinc-500">No AutoMod violations.</p>
                  )}
                </div>
              </div>

              <div className="rounded-2xl bg-[#18181B] border border-zinc-800 p-5">
                <h3 className="text-sm font-semibold text-[#22D3EE] mb-3">
                  Moderation Cases ({data.moderation_cases?.length || 0})
                </h3>
                <div className="space-y-2 max-h-72 overflow-auto text-xs">
                  {(data.moderation_cases || []).slice(0, 10).map((c, idx) => (
                    <div key={idx} className="p-2.5 rounded-lg bg-[#09090B] border border-zinc-800">
                      <div className="font-semibold text-white">
                        #{c.case_id} • {c.action}
                      </div>
                      <div className="text-zinc-400 mt-0.5">{c.reason}</div>
                    </div>
                  ))}
                  {(!data.moderation_cases || data.moderation_cases.length === 0) && (
                    <p className="text-zinc-500">No moderation cases.</p>
                  )}
                </div>
              </div>
            </div>
          </motion.div>
        )}
      </div>
    </div>
  );
}
