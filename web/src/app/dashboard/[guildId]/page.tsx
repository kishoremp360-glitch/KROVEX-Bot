"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { motion, AnimatePresence } from "framer-motion";
import { RefreshCw, ShieldAlert, ShieldCheck, Activity, Lock, Unlock, Radio, SlidersHorizontal } from "lucide-react";
import { AuthUser, SecurityDashboardData, apiFetch, captureSessionTokenFromUrl } from "@/lib/api";
import { DashboardShell } from "@/components/DashboardShell";
import { ConfirmModal } from "@/components/ConfirmModal";
import { DashboardSkeleton } from "@/components/DashboardSkeleton";
import { AnimatedNumber } from "@/components/AnimatedNumber";

const TOGGLES = [
  { key: "anti_nuke", label: "Anti-Nuke Engine", desc: "Detect destructive admin actions" },
  { key: "anti_raid", label: "Anti-Raid Protection", desc: "Score and contain join waves" },
  { key: "anti_spam", label: "Anti-Spam", desc: "Rate-limit repeated/flood messages" },
  { key: "anti_phishing", label: "Anti-Phishing", desc: "Block malicious links & scams" },
  { key: "anti_bot", label: "Anti-Bot", desc: "Challenge suspicious bot joins" },
  { key: "anti_webhook", label: "Anti-Webhook", desc: "Stop rogue webhook abuse" },
  { key: "auto_lockdown_enabled", label: "Auto-Lockdown", desc: "Auto-lock channels for 15 min on threat" },
] as const;

const LEVELS = [
  { lvl: 0, label: "Monitor only", desc: "Log and observe. No automatic containment.", tone: "slate" },
  { lvl: 1, label: "Alert moderators", desc: "Notify staff when threats are detected.", tone: "blue" },
  { lvl: 2, label: "Safe containment", desc: "Apply reversible, low-risk containment.", tone: "amber" },
  { lvl: 3, label: "Configured containment", desc: "Use your configured punishment actions.", tone: "violet" },
  { lvl: 4, label: "Emergency lockdown", desc: "Lock channels and DM the owner on trigger.", tone: "rose" },
] as const;

function toneClasses(active: boolean, tone: string) {
  if (!active) return "border-slate-200 bg-white text-[#5B6475] hover:border-slate-300 hover:text-[#172033]";
  switch (tone) {
    case "slate": return "border-slate-400 bg-slate-50 text-slate-900 ring-1 ring-slate-300";
    case "blue": return "border-sky-400 bg-sky-50 text-sky-900 ring-1 ring-sky-200";
    case "amber": return "border-amber-400 bg-amber-50 text-amber-900 ring-1 ring-amber-200";
    case "violet": return "border-violet-400 bg-violet-50 text-violet-900 ring-1 ring-violet-200";
    case "rose": return "border-rose-400 bg-rose-50 text-rose-900 ring-1 ring-rose-200";
    default: return "border-violet-400 bg-violet-50 text-violet-900";
  }
}

export default function GuildSecurityDashboardPage() {
  const params = useParams<{ guildId: string }>();
  const guildId = params.guildId;

  const [data, setData] = useState<SecurityDashboardData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [sysFilter, setSysFilter] = useState<"all" | "security" | "moderation" | "utilities">("all");
  const [confirmState, setConfirmState] = useState<{
    open: boolean;
    title: string;
    description: string;
    onConfirm: () => void;
  }>({ open: false, title: "", description: "", onConfirm: () => {} });

  const loadData = useCallback(async () => {
    const res = await apiFetch<SecurityDashboardData>(`/api/guilds/${guildId}/security`);
    if (!res.ok || !res.data) {
      if (res.status === 401) {
        setError("Session expired. Please sign in again.");
      } else {
        setError(res.error || "Owner-only access required, or unable to load guild telemetry.");
      }
      return;
    }
    setError(null);
    setData(res.data);
  }, [guildId]);

  useEffect(() => {
    captureSessionTokenFromUrl();
    // Prime CSRF token cache for state-changing actions (lockdown/toggles).
    void apiFetch<AuthUser>("/api/auth/me").then((r) => {
      if (!r.ok && r.status === 401) setError("Session expired. Please sign in again.");
    });
    void loadData();
    const onReady = () => { void loadData(); };
    window.addEventListener("krovex:session-ready", onReady);
    const timer = setInterval(() => { void loadData(); }, 10000);
    return () => { clearInterval(timer); window.removeEventListener("krovex:session-ready", onReady); };
  }, [loadData]);

  async function updateSetting(patch: Record<string, any>) {
    setSaving(true);
    setNotice(null);
    setError(null);
    const res = await apiFetch(`/api/guilds/${guildId}/security/settings`, {
      method: "POST",
      body: JSON.stringify(patch),
    });
    setSaving(false);
    if (res.ok) {
      setNotice("Setting saved.");
      await loadData();
    } else {
      if (res.status === 401) setError("Session expired. Please sign in again.");
      else setError(res.error || "Failed to update setting.");
    }
  }

  async function executeLockdown(action: "lock" | "unlock") {
    setSaving(true);
    setNotice(null);
    setError(null);
    const res = await apiFetch<{ channels_updated: number }>(`/api/guilds/${guildId}/security/lockdown`, {
      method: "POST",
      body: JSON.stringify({ action }),
    });
    setSaving(false);
    if (res.ok) {
      setNotice(
        action === "lock"
          ? `Safe lockdown engaged (${res.data?.channels_updated ?? 0} channels updated).`
          : `Pre-lockdown overwrites restored (${res.data?.channels_updated ?? 0} channels updated).`
      );
      await loadData();
    } else {
      if (res.status === 401) setError("Session expired. Please sign in again.");
      else setError(res.error || "Lockdown action failed.");
    }
  }

  const healthScore = useMemo(() => {
    if (!data?.settings) return 0;
    const activeCount = TOGGLES.filter((t) => Boolean((data.settings as any)[t.key])).length;
    const lvl = Number(data.settings.response_level ?? 3);
    return Math.min(100, Math.round((activeCount / TOGGLES.length) * 80 + (lvl >= 2 ? 20 : 10)));
  }, [data]);

  const activeModules = useMemo(() => {
    if (!data?.settings) return 0;
    return TOGGLES.filter((t) => Boolean((data.settings as any)[t.key])).length;
  }, [data]);

  const currentLevel = Number(data?.settings?.response_level ?? 3);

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

      <div className="space-y-6">
        <div className="flex flex-wrap items-start justify-between gap-4 border-b border-slate-200 pb-5">
          <div className="flex items-center gap-3">
            <div className="relative flex h-11 w-11 items-center justify-center rounded-2xl bg-emerald-50 border border-emerald-200">
              <span className="absolute h-8 w-8 rounded-full bg-emerald-400/20 animate-pulse-ring" />
              <ShieldCheck className="relative z-10 h-5 w-5 text-emerald-700" />
            </div>
            <div>
              <p className="text-[10px] font-bold uppercase tracking-[0.16em] text-violet-700">Security overview</p>
              <h1 className="text-xl font-bold text-[#172033]">Protection &amp; response policy</h1>
              <p className="mt-0.5 inline-flex items-center gap-1.5 text-xs text-[#5B6475]">
                <Activity className="h-3 w-3 text-[#4F46E5]" />
                Guild {guildId} · live refresh every 10s {saving ? "· saving..." : ""}
              </p>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              onClick={() =>
                setConfirmState({
                  open: true,
                  title: "Confirm safe server lockdown",
                  description:
                    "KROVEX will back up existing @everyone channel overwrites before locking text channels. You can restore them with Unlockdown.",
                  onConfirm: () => executeLockdown("lock"),
                })
              }
              disabled={saving}
              className="inline-flex items-center gap-1.5 rounded-lg border border-rose-300 bg-rose-50 px-3 py-2 text-xs font-semibold text-rose-700 hover:bg-rose-100 disabled:opacity-60 cursor-pointer"
            >
              <Lock className="h-3.5 w-3.5" /> Lockdown
            </button>
            <button
              onClick={() =>
                setConfirmState({
                  open: true,
                  title: "Restore pre-lockdown channels",
                  description:
                    "KROVEX will restore the backed-up @everyone overwrites. Channels that were already locked before lockdown stay locked.",
                  onConfirm: () => executeLockdown("unlock"),
                })
              }
              disabled={saving}
              className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-300 bg-emerald-50 px-3 py-2 text-xs font-semibold text-emerald-700 hover:bg-emerald-100 disabled:opacity-60 cursor-pointer"
            >
              <Unlock className="h-3.5 w-3.5" /> Unlockdown
            </button>
            <button
              onClick={loadData}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-[#172033] hover:border-violet-300 cursor-pointer"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${saving ? "animate-spin" : ""}`} /> Refresh
            </button>
          </div>
        </div>

        {/* Arclo-style Category Filter Tabs & System Cards */}
        <div className="space-y-4">
          <div className="flex items-center gap-4 border-b border-slate-200 pb-2 text-xs font-semibold overflow-x-auto">
            {([
              { id: "all", label: "All systems", count: 8 },
              { id: "security", label: "Security", count: 4 },
              { id: "moderation", label: "Moderation", count: 2 },
              { id: "utilities", label: "Utilities", count: 2 },
            ] as const).map((t) => (
              <button
                key={t.id}
                onClick={() => setSysFilter(t.id)}
                className={`pb-2 -mb-2.5 border-b-2 transition-colors whitespace-nowrap ${
                  sysFilter === t.id
                    ? "border-[#22D3EE] text-[#F8FAFC]"
                    : "border-transparent text-[#94A3B8] hover:text-[#F8FAFC]"
                }`}
              >
                {t.label} <span className="ml-1 px-1.5 py-0.5 rounded bg-white/10 text-[10px]">{t.count}</span>
              </button>
            ))}
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            {[
              { href: `/dashboard/${guildId}/antinuke`, cat: "security", title: "Anti-Nuke", desc: "Detect & stop destructive admin actions." },
              { href: `/dashboard/${guildId}/antiraid`, cat: "security", title: "Anti-Raid", desc: "Score join waves and quarantine raiders." },
              { href: `/dashboard/${guildId}/antispam`, cat: "security", title: "Anti-Spam & Phishing", desc: "Filter floods, mentions, and scam links." },
              { href: `/dashboard/${guildId}/incidents`, cat: "security", title: "Incident Center", desc: "Inspect, acknowledge, and close alerts." },
              { href: `/dashboard/${guildId}/activity`, cat: "moderation", title: "Staff Activity", desc: "Audit moderator actions & case history." },
              { href: `/dashboard/${guildId}/integrity`, cat: "moderation", title: "Server Integrity", desc: "Snapshots, diffs, and structure restore." },
              { href: `/dashboard/${guildId}/modules`, cat: "utilities", title: "All-in-One Modules", desc: "Music, SOUL AI, Tickets, Leveling & more." },
              { href: `/dashboard/${guildId}/settings`, cat: "utilities", title: "Settings & Exemptions", desc: "Log channels, whitelists, and roles." },
            ]
              .filter((m) => sysFilter === "all" || m.cat === sysFilter)
              .map((m) => (
                <Link
                  key={m.href}
                  href={m.href}
                  className="rounded-xl border border-slate-200 bg-white p-4 hover:border-violet-400/60 transition-colors block"
                >
                  <p className="text-sm font-semibold text-[#172033]">{m.title}</p>
                  <p className="text-xs text-[#5B6475] mt-1">{m.desc}</p>
                </Link>
              ))}
          </div>
        </div>

        <AnimatePresence>
          {error && (
            <motion.div initial={{ opacity: 0, y: -6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -6 }} className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700 flex items-center gap-2">
              <ShieldAlert className="h-4 w-4 shrink-0" />
              <span className="flex-1">{error}</span>
              {error.toLowerCase().includes("session expired") && (
                <a href="/dashboard" className="shrink-0 rounded-lg bg-rose-100 px-3 py-1.5 text-xs font-semibold text-rose-800 hover:bg-rose-200">Sign in again</a>
              )}
            </motion.div>
          )}
          {notice && (
            <motion.div initial={{ opacity: 0, y: -6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -6 }} className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
              {notice}
            </motion.div>
          )}
        </AnimatePresence>

        {!data ? (
          <DashboardSkeleton rows={5} />
        ) : (
          <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} className="space-y-6">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
              <div className="rounded-2xl border border-slate-200 bg-white p-5">
                <p className="text-[11px] font-semibold uppercase tracking-wider text-[#64748B]">Active modules</p>
                <p className="mt-2 text-2xl font-bold text-[#172033]">{activeModules} <span className="text-base font-medium text-slate-400">/ {TOGGLES.length}</span></p>
                <p className="mt-1 text-xs text-[#64748B]">Protection features enabled</p>
              </div>
              <div className="rounded-2xl border border-slate-200 bg-white p-5">
                <p className="text-[11px] font-semibold uppercase tracking-wider text-[#64748B]">Open incidents</p>
                <p className="mt-2 text-2xl font-bold text-[#172033]">{(data.incidents || []).filter((i: any) => i.status !== "closed").length}</p>
                <p className="mt-1 text-xs text-[#64748B]">{(data.incidents || []).length} total recorded</p>
              </div>
              <div className="rounded-2xl border border-slate-200 bg-white p-5">
                <p className="text-[11px] font-semibold uppercase tracking-wider text-[#64748B]">Response level</p>
                <p className="mt-2 text-2xl font-bold text-violet-700">Level {currentLevel}</p>
                <p className="mt-1 text-xs text-[#64748B]">{LEVELS.find(l => l.lvl === currentLevel)?.label || "Configured"}</p>
              </div>
              <div className="rounded-2xl border border-slate-200 bg-white p-5">
                <p className="text-[11px] font-semibold uppercase tracking-wider text-[#64748B]">Protection score</p>
                <p className="mt-2 text-2xl font-bold text-[#172033]"><AnimatedNumber value={healthScore} suffix="%" /></p>
                <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
                  <motion.div initial={{ width: 0 }} animate={{ width: `${healthScore}%` }} className="h-full rounded-full bg-linear-to-r from-violet-500 to-emerald-500" />
                </div>
              </div>
            </div>

            <div className="grid grid-cols-1 gap-6 xl:grid-cols-5">
              <section className="xl:col-span-3 rounded-2xl border border-slate-200 bg-white p-6">
                <div className="flex items-center gap-2 mb-1">
                  <SlidersHorizontal className="h-4 w-4 text-violet-700" />
                  <h2 className="text-sm font-bold text-[#172033]">Protection modules</h2>
                </div>
                <p className="text-xs text-[#64748B] mb-5">Turn individual security systems on or off for this server.</p>
                <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                  {TOGGLES.map((t) => {
                    const enabled = Boolean((data.settings as any)?.[t.key]);
                    return (
                      <button key={t.key} role="switch" aria-checked={enabled} disabled={saving} onClick={() => updateSetting({ [t.key]: !enabled })} className={`flex items-start justify-between gap-4 rounded-xl border px-4 py-3.5 text-left transition cursor-pointer disabled:opacity-60 ${enabled ? "border-emerald-200 bg-emerald-50/50" : "border-slate-200 bg-[#FAFBFD] hover:border-slate-300"}`}>
                        <div className="min-w-0">
                          <div className="text-sm font-semibold text-[#172033]">{t.label}</div>
                          <div className="mt-0.5 text-[11px] leading-4 text-[#64748B]">{t.desc}</div>
                        </div>
                        <span className={`mt-0.5 inline-flex shrink-0 items-center rounded-full px-2.5 py-1 text-[10px] font-bold tracking-wide ${enabled ? "bg-emerald-100 text-emerald-700" : "bg-slate-100 text-slate-500"}`}>{enabled ? "ON" : "OFF"}</span>
                      </button>
                    );
                  })}
                </div>
              </section>

              <section className="xl:col-span-2 rounded-2xl border border-slate-200 bg-white p-6">
                <div className="flex items-center gap-2 mb-1">
                  <Radio className="h-4 w-4 text-violet-700" />
                  <h2 className="text-sm font-bold text-[#172033]">Response level</h2>
                </div>
                <p className="text-xs text-[#64748B] mb-5">Choose how aggressively KROVEX reacts when a threat is detected.</p>
                <div className="space-y-2.5">
                  {LEVELS.map((opt) => {
                    const active = currentLevel === opt.lvl;
                    return (
                      <button key={opt.lvl} disabled={saving} onClick={() => {
                        if (opt.lvl === currentLevel) return;
                        if (opt.lvl === 4) {
                          setConfirmState({ open: true, title: "Enable Level 4 (Emergency Lockdown)?", description: "Level 4 can automatically lock text channels and DM the server owner when anti-nuke or raid thresholds trigger. Use this only when you want the strongest automatic response.", onConfirm: () => updateSetting({ response_level: 4 }) });
                        } else {
                          updateSetting({ response_level: opt.lvl });
                        }
                      }} className={`w-full rounded-xl border px-4 py-3 text-left transition cursor-pointer disabled:opacity-60 ${toneClasses(active, opt.tone)}`}>
                        <div className="flex items-center justify-between gap-3">
                          <span className="text-sm font-semibold">Level {opt.lvl} — {opt.label}</span>
                          {active && <span className="text-[10px] font-bold uppercase tracking-wider">Selected</span>}
                        </div>
                        <p className={`mt-1 text-[11px] leading-4 ${active ? "opacity-80" : "text-[#64748B]"}`}>{opt.desc}</p>
                      </button>
                    );
                  })}
                </div>
              </section>
            </div>

            {data.diagnostics && (
              <div className="rounded-2xl border border-slate-200 bg-white px-5 py-4 flex flex-wrap items-center justify-between gap-3 text-xs">
                <span className="text-[#64748B]">Bot role position: <strong className="font-mono text-[#172033]">{data.diagnostics.bot_top_role_pos}</strong></span>
                {data.diagnostics.missing_perms.length === 0 ? <span className="font-medium text-emerald-700">All recommended security permissions granted</span> : <span className="text-amber-700">Missing permissions: {data.diagnostics.missing_perms.join(", ")}</span>}
              </div>
            )}

            <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
              <div className="rounded-2xl border border-slate-200 bg-white p-5">
                <div className="flex items-center justify-between mb-3">
                  <h3 className="text-sm font-semibold text-[#172033]">Security incidents</h3>
                  <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-semibold text-slate-600">{(data.incidents || []).length}</span>
                </div>
                <div className="space-y-2 max-h-72 overflow-auto pr-1 text-xs">
                  {(data.incidents || []).slice(0, 8).map((inc: any, idx: number) => (
                    <div key={idx} className="rounded-xl border border-slate-200 bg-[#FAFBFD] p-3"><div className="font-semibold text-[#172033]">{inc.action_type || "Incident"}</div><div className="mt-0.5 text-[#64748B] wrap-break-word">{inc.details || "No details"}</div></div>
                  ))}
                  {(!data.incidents || data.incidents.length === 0) && <p className="text-[#64748B] py-4 text-center">No recent incidents.</p>}
                </div>
              </div>
              <div className="rounded-2xl border border-slate-200 bg-white p-5">
                <div className="flex items-center justify-between mb-3">
                  <h3 className="text-sm font-semibold text-[#172033]">AutoMod violations</h3>
                  <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-semibold text-slate-600">{(data.automod_violations || []).length}</span>
                </div>
                <div className="space-y-2 max-h-72 overflow-auto pr-1 text-xs">
                  {(data.automod_violations || []).slice(0, 8).map((v: any, idx: number) => (
                    <div key={idx} className="rounded-xl border border-slate-200 bg-[#FAFBFD] p-3"><div className="font-semibold text-[#172033]">{v.rule_type || "Violation"}</div><div className="mt-0.5 text-[#64748B] wrap-break-word">{v.action_taken || "No action recorded"}</div></div>
                  ))}
                  {(!data.automod_violations || data.automod_violations.length === 0) && <p className="text-[#64748B] py-4 text-center">No AutoMod violations.</p>}
                </div>
              </div>
              <div className="rounded-2xl border border-slate-200 bg-white p-5">
                <div className="flex items-center justify-between mb-3">
                  <h3 className="text-sm font-semibold text-[#172033]">Moderation cases</h3>
                  <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-semibold text-slate-600">{(data.moderation_cases || []).length}</span>
                </div>
                <div className="space-y-2 max-h-72 overflow-auto pr-1 text-xs">
                  {(data.moderation_cases || []).slice(0, 8).map((c: any, idx: number) => (
                    <div key={idx} className="rounded-xl border border-slate-200 bg-[#FAFBFD] p-3"><div className="font-semibold text-[#172033]">#{c.case_id} - {c.action}</div><div className="mt-0.5 text-[#64748B] wrap-break-word">{c.reason || "No reason"}</div></div>
                  ))}
                  {(!data.moderation_cases || data.moderation_cases.length === 0) && <p className="text-[#64748B] py-4 text-center">No moderation cases.</p>}
                </div>
              </div>
            </div>
          </motion.div>
        )}
      </div>
    </DashboardShell>
  );
}
