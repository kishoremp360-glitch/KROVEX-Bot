"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useParams } from "next/navigation";
import { motion, AnimatePresence } from "framer-motion";
import { RefreshCw, ShieldAlert, ShieldCheck, Activity, Lock, Unlock } from "lucide-react";
import { AuthUser, SecurityDashboardData, apiFetch } from "@/lib/api";
import { DashboardShell } from "@/components/DashboardShell";
import { ConfirmModal } from "@/components/ConfirmModal";
import { DashboardSkeleton } from "@/components/DashboardSkeleton";
import { AnimatedNumber } from "@/components/AnimatedNumber";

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
  const [notice, setNotice] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [confirmState, setConfirmState] = useState<{
    open: boolean;
    title: string;
    description: string;
    onConfirm: () => void;
  }>({ open: false, title: "", description: "", onConfirm: () => {} });

  const loadData = useCallback(async () => {
    const res = await apiFetch<SecurityDashboardData>(`/api/guilds/${guildId}/security`);
    if (!res.ok || !res.data) {
      setError(res.error || "Owner-Only Access Required or unable to load guild telemetry.");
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
    setNotice(null);
    const res = await apiFetch(`/api/guilds/${guildId}/security/settings`, {
      method: "POST",
      headers: csrfToken ? { "X-CSRF-Token": csrfToken } : {},
      body: JSON.stringify(patch),
    });
    setSaving(false);
    if (res.ok) {
      setNotice("Security settings updated.");
      await loadData();
    } else {
      setError(res.error || "Failed to update setting.");
    }
  }

  async function executeLockdown(action: "lock" | "unlock") {
    setSaving(true);
    setNotice(null);
    const res = await apiFetch<{ channels_updated: number }>(`/api/guilds/${guildId}/security/lockdown`, {
      method: "POST",
      headers: csrfToken ? { "X-CSRF-Token": csrfToken } : {},
      body: JSON.stringify({ action }),
    });
    setSaving(false);
    if (res.ok) {
      setNotice(
        action === "lock"
          ? `Safe lockdown engaged (${res.data?.channels_updated ?? 0} channels).`
          : `Pre-lockdown overwrites restored (${res.data?.channels_updated ?? 0} channels).`
      );
      await loadData();
    } else {
      setError(res.error || "Lockdown action failed.");
    }
  }

  const healthScore = useMemo(() => {
    if (!data?.settings) return 0;
    const activeCount = TOGGLES.filter((t) => Boolean(data.settings[t.key])).length;
    const lvl = Number(data.settings.response_level ?? 3);
    return Math.min(100, Math.round((activeCount / TOGGLES.length) * 80 + (lvl >= 2 ? 20 : 10)));
  }, [data]);

  return (
    <DashboardShell guildId={guildId}>
      <ConfirmModal
        open={confirmState.open}
        title={confirmState.title}
        description={confirmState.description}
        onCancel={() => setConfirmState((s) => ({ ...s, open: false }))}
        onConfirm={() => {
          const fn = confirmState.onConfirm;
          setConfirmState((s) => ({ ...s, open: false }));
          fn();
        }}
      />

      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 pb-5 mb-6">
        <div className="flex items-center gap-3">
          <div className="relative flex items-center justify-center">
            <span className="absolute w-7 h-7 rounded-full bg-[#22C55E]/25 animate-pulse-ring" />
            <ShieldCheck className="w-6 h-6 text-[#22C55E] relative z-10" />
          </div>
          <div>
            <h1 className="text-xl font-bold text-[#F8FAFC]">Security Overview &amp; Policies</h1>
            <p className="text-xs text-[#94A3B8] inline-flex items-center gap-1.5">
              <Activity className="w-3 h-3 text-[#22D3EE] animate-pulse" />
              Guild {guildId} • Live Auto-Refresh (10s)
            </p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            onClick={() =>
              setConfirmState({
                open: true,
                title: "Confirm Safe Server Lockdown",
                description:
                  "KROVEX will back up existing @everyone channel overwrites before locking all text channels.",
                onConfirm: () => executeLockdown("lock"),
              })
            }
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-[#EF4444]/15 border border-[#EF4444]/40 text-xs font-semibold text-[#EF4444] hover:bg-[#EF4444]/25 cursor-pointer"
          >
            <Lock className="w-3.5 h-3.5" /> Lockdown
          </button>
          <button
            onClick={() =>
              setConfirmState({
                open: true,
                title: "Restore Pre-Lockdown Channels",
                description:
                  "KROVEX will restore the backed-up @everyone overwrites (pre-locked channels stay locked).",
                onConfirm: () => executeLockdown("unlock"),
              })
            }
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-[#22C55E]/15 border border-[#22C55E]/40 text-xs font-semibold text-[#22C55E] hover:bg-[#22C55E]/25 cursor-pointer"
          >
            <Unlock className="w-3.5 h-3.5" /> Unlockdown
          </button>
          <button
            onClick={loadData}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-[#171D2E] border border-slate-700 text-xs text-[#F8FAFC] hover:border-[#22D3EE] cursor-pointer"
          >
            <RefreshCw className="w-3.5 h-3.5" /> Refresh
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
            className="mb-6 rounded-xl bg-[#EF4444]/10 border border-[#EF4444]/40 px-4 py-3 text-sm text-[#EF4444] flex items-center gap-2"
          >
            <ShieldAlert className="w-4 h-4 shrink-0" /> {error}
          </motion.div>
        )}

        {notice && (
          <motion.div
            initial={{ opacity: 0, y: -6 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -6 }}
            transition={{ duration: 0.18 }}
            className="mb-6 rounded-xl bg-[#22C55E]/10 border border-[#22C55E]/40 px-4 py-3 text-sm text-[#22C55E]"
          >
            {notice}
          </motion.div>
        )}
      </AnimatePresence>

      {!data ? (
        <DashboardSkeleton rows={5} />
      ) : (
        <motion.div
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.3 }}
          className="space-y-6"
        >
          {/* Real-Time SOC Telemetry Summary Strip */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <div className="rounded-xl bg-[#101421] border border-slate-800 p-4 flex items-center justify-between gap-3">
              <div>
                <div className="text-[11px] font-mono uppercase text-[#94A3B8]">Active Modules</div>
                <div className="text-xl font-bold text-[#F8FAFC] mt-1">
                  {TOGGLES.filter((t) => Boolean(data.settings?.[t.key])).length} / {TOGGLES.length}
                </div>
              </div>
              <svg viewBox="0 0 44 44" className="w-10 h-10 shrink-0">
                <circle cx="22" cy="22" r="18" fill="none" stroke="rgba(148,163,184,0.16)" strokeWidth="1.5" />
                <circle cx="22" cy="22" r="9" fill="none" stroke="rgba(139,92,246,0.28)" strokeWidth="1" />
                {Boolean(data.settings?.anti_nuke || data.settings?.anti_raid) && (
                  <g className="animate-radar-spin" style={{ transformOrigin: "22px 22px" }}>
                    <line x1="22" y1="22" x2="22" y2="4" stroke="#22D3EE" strokeWidth="1.5" />
                  </g>
                )}
                <circle
                  cx="22"
                  cy="22"
                  r="2.5"
                  fill={Boolean(data.settings?.anti_nuke || data.settings?.anti_raid) ? "#22C55E" : "#94A3B8"}
                />
              </svg>
            </div>

            <div className="rounded-xl bg-[#101421] border border-slate-800 p-4">
              <div className="text-[11px] font-mono uppercase text-[#94A3B8]">Open Incidents</div>
              <div className="text-xl font-bold text-[#F8FAFC] mt-1">
                {(data.incidents || []).filter((i) => i.status !== "closed").length}
              </div>
              <div className="text-[11px] text-[#22D3EE] mt-0.5">
                {(data.incidents || []).length} total recorded
              </div>
            </div>

            <div className="rounded-xl bg-[#101421] border border-slate-800 p-4">
              <div className="text-[11px] font-mono uppercase text-[#94A3B8]">Response Policy</div>
              <div className="text-xl font-bold text-[#8B5CF6] mt-1">
                Level {Number(data.settings?.response_level ?? 3)}
              </div>
              <div className="text-[11px] text-[#94A3B8] mt-0.5">
                {Boolean(data.settings?.auto_lockdown_enabled) ? "Auto-Lockdown Armed" : "Manual Lockdown"}
              </div>
            </div>

            <div className="rounded-xl bg-[#101421] border border-slate-800 p-4">
              <div className="text-[11px] font-mono uppercase text-[#94A3B8]">Staff Mod Cases</div>
              <div className="text-xl font-bold text-[#F8FAFC] mt-1">
                {(data.moderation_cases || []).length}
              </div>
              <div className="text-[11px] text-[#94A3B8] mt-0.5">Synced from SQLite</div>
            </div>
          </div>

          <div className="rounded-xl bg-[#171D2E] border border-slate-800 p-5">
            <div className="flex items-center justify-between mb-2">
              <span className="text-xs font-semibold uppercase tracking-wider text-[#22D3EE]">
                Computed Protection Coverage
              </span>
              <span className="text-sm font-bold text-[#F8FAFC]">
                <AnimatedNumber value={healthScore} suffix="%" />
              </span>
            </div>
            <div className="w-full h-2.5 rounded-full bg-[#080A12] overflow-hidden border border-slate-800">
              <motion.div
                initial={{ width: 0 }}
                animate={{ width: `${healthScore}%` }}
                transition={{ duration: 0.5 }}
                className="h-full rounded-full bg-gradient-to-r from-[#8B5CF6] to-[#22C55E]"
              />
            </div>
            {data.diagnostics && (
              <div className="mt-4 pt-3 border-t border-slate-800 flex flex-wrap items-center justify-between gap-2 text-xs">
                <span className="text-[#94A3B8]">
                  Bot Role Position: <strong className="text-[#F8FAFC] font-mono">{data.diagnostics.bot_top_role_pos}</strong>
                </span>
                {data.diagnostics.missing_perms.length === 0 ? (
                  <span className="text-[#22C55E] font-medium">All recommended security permissions granted</span>
                ) : (
                  <span className="text-[#F59E0B]">
                    Missing: {data.diagnostics.missing_perms.join(", ")}
                  </span>
                )}
              </div>
            )}
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
            <div className="lg:col-span-2 rounded-xl bg-[#171D2E] border border-slate-800 p-6">
              <h2 className="text-xs font-semibold text-[#22D3EE] uppercase tracking-wider mb-4">
                Protection Modules
              </h2>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {TOGGLES.map((t) => {
                  const enabled = Boolean(data.settings?.[t.key]);
                  return (
                    <button
                      key={t.key}
                      role="switch"
                      aria-checked={enabled}
                      disabled={saving}
                      onClick={() => updateSetting({ [t.key]: !enabled })}
                      className="flex items-center justify-between px-4 py-3 rounded-lg bg-[#101421] border border-slate-800 hover:border-[#8B5CF6] transition text-left cursor-pointer"
                    >
                      <span className="text-sm text-[#F8FAFC]">{t.label}</span>
                      <span
                        className={`text-xs font-semibold px-2.5 py-0.5 rounded-full ${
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

            <div className="rounded-xl bg-[#171D2E] border border-slate-800 p-6">
              <h2 className="text-xs font-semibold text-[#22D3EE] uppercase tracking-wider mb-4">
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
                      onClick={() => {
                        if (opt.lvl === 4) {
                          setConfirmState({
                            open: true,
                            title: "Enable Level 4 Emergency Lockdown?",
                            description:
                              "Level 4 automatically locks text channels and DMs the server owner whenever anti-nuke or raid thresholds trigger.",
                            onConfirm: () => updateSetting({ response_level: 4 }),
                          });
                        } else {
                          updateSetting({ response_level: opt.lvl });
                        }
                      }}
                      className={`w-full text-left px-3 py-2 rounded-lg text-xs font-medium border transition cursor-pointer ${
                        active
                          ? "bg-[#8B5CF6]/20 border-[#8B5CF6] text-[#F8FAFC]"
                          : "bg-[#101421] border-slate-800 text-[#94A3B8] hover:text-[#F8FAFC]"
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
            <div className="rounded-xl bg-[#171D2E] border border-slate-800 p-5">
              <h3 className="text-sm font-semibold text-[#22D3EE] mb-3">
                Security Incidents ({data.incidents?.length || 0})
              </h3>
              <div className="space-y-2 max-h-64 overflow-auto text-xs">
                {(data.incidents || []).slice(0, 8).map((inc, idx) => (
                  <div key={idx} className="p-2.5 rounded-lg bg-[#101421] border border-slate-800">
                    <div className="font-semibold text-[#F8FAFC]">{inc.action_type}</div>
                    <div className="text-[#94A3B8] mt-0.5">{inc.details}</div>
                  </div>
                ))}
                {(!data.incidents || data.incidents.length === 0) && (
                  <p className="text-[#94A3B8]">No recent incidents.</p>
                )}
              </div>
            </div>

            <div className="rounded-xl bg-[#171D2E] border border-slate-800 p-5">
              <h3 className="text-sm font-semibold text-[#22D3EE] mb-3">
                AutoMod Violations ({data.automod_violations?.length || 0})
              </h3>
              <div className="space-y-2 max-h-64 overflow-auto text-xs">
                {(data.automod_violations || []).slice(0, 8).map((v, idx) => (
                  <div key={idx} className="p-2.5 rounded-lg bg-[#101421] border border-slate-800">
                    <div className="font-semibold text-[#F8FAFC]">{v.rule_type}</div>
                    <div className="text-[#94A3B8] mt-0.5">{v.action_taken}</div>
                  </div>
                ))}
                {(!data.automod_violations || data.automod_violations.length === 0) && (
                  <p className="text-[#94A3B8]">No AutoMod violations.</p>
                )}
              </div>
            </div>

            <div className="rounded-xl bg-[#171D2E] border border-slate-800 p-5">
              <h3 className="text-sm font-semibold text-[#22D3EE] mb-3">
                Moderation Cases ({data.moderation_cases?.length || 0})
              </h3>
              <div className="space-y-2 max-h-64 overflow-auto text-xs">
                {(data.moderation_cases || []).slice(0, 8).map((c, idx) => (
                  <div key={idx} className="p-2.5 rounded-lg bg-[#101421] border border-slate-800">
                    <div className="font-semibold text-[#F8FAFC]">
                      #{c.case_id} • {c.action}
                    </div>
                    <div className="text-[#94A3B8] mt-0.5">{c.reason}</div>
                  </div>
                ))}
                {(!data.moderation_cases || data.moderation_cases.length === 0) && (
                  <p className="text-[#94A3B8]">No moderation cases.</p>
                )}
              </div>
            </div>
          </div>
        </motion.div>
      )}
    </DashboardShell>
  );
}
