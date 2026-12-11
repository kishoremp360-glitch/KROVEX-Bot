"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { motion } from "framer-motion";
import { Activity, ArrowRight, Bot, CheckCircle2, Clock3, Lock, LogIn, RefreshCw, Save, Server, ShieldAlert } from "lucide-react";
import { API_BASE, AuthUser, BOT_OWNER_ID, DISCORD_CLIENT_ID, apiFetch } from "@/lib/api";
import { PublicNavbar } from "@/components/PublicNavbar";
import { ScrollReveal } from "@/components/ScrollReveal";
import { LiquidButton } from "@/components/LiquidButton";

type OwnerStatus = {
  bot: { id: string | null; username: string | null; avatar: string | null; ready: boolean; latency_ms: number; guild_count: number; uptime_seconds: number };
  presence: { status: string; activity: { type: string | null; name: string | null; state: string | null; url: string | null } | null };
};

function fmtUptime(sec: number) {
  const d = Math.floor(sec / 86400); const h = Math.floor((sec % 86400) / 3600); const m = Math.floor((sec % 3600) / 60);
  if (d > 0) return `${d}d ${h}h ${m}m`;
  if (h > 0) return `${h}h ${m}m`;
  return `${m}m`;
}

export default function OwnerPage() {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [loading, setLoading] = useState(true);
  const [status, setStatus] = useState<OwnerStatus | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [presence, setPresence] = useState({ status: "online", activity_type: "playing", activity_name: "", url: "" });

  useEffect(() => {
    let mounted = true;
    (async () => {
      try {
        const me = await apiFetch<{ user: AuthUser }>("/api/auth/me");
        if (mounted) {
          setUser(me.ok && me.data?.user ? me.data.user : null);
          setLoading(false);
        }
      } catch {
        if (mounted) {
          setUser(null);
          setLoading(false);
        }
      }
    })();
    return () => { mounted = false; };
  }, []);

  const ownerIds = BOT_OWNER_ID.split(",").map((s) => s.trim()).filter(Boolean);
  const userIdStr = String(user?.id || "").trim();
  const isBotOwner = Boolean(user) && (ownerIds.length === 0 || ownerIds.includes(userIdStr));

  const loadStatus = useCallback(async () => {
    setError(null);
    const r = await apiFetch<OwnerStatus>("/api/owner/status");
    if (!r.ok || !r.data) { setError(r.error || "Could not load bot status."); return; }
    setStatus(r.data);
    setPresence((p) => ({
      ...p,
      status: r.data!.presence?.status || p.status,
      activity_type: r.data!.presence?.activity?.type || p.activity_type,
      activity_name: r.data!.presence?.activity?.name || "",
      url: r.data!.presence?.activity?.url || "",
    }));
  }, []);

  useEffect(() => { if (isBotOwner) void loadStatus(); }, [isBotOwner, loadStatus]);

  async function savePresence() {
    setSaving(true); setNotice(null); setError(null);
    const r = await apiFetch("/api/owner/presence", { method: "POST", body: JSON.stringify(presence) });
    setSaving(false);
    if (!r.ok) { setError(r.error || "Failed to update presence."); return; }
    setNotice("Bot presence updated.");
    await loadStatus();
  }

  return (
    <div className="min-h-screen flex flex-col bg-[#F5F7FB] text-[#172033] cyber-grid">
      <PublicNavbar />
      <main className="flex-1 max-w-6xl w-full mx-auto px-6 py-12 space-y-8">
        <motion.section initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.4 }} className="rounded-2xl border border-slate-200/90 bg-white p-6 sm:p-8 flex flex-col lg:flex-row lg:items-center justify-between gap-6">
          <div className="space-y-2 max-w-2xl">
            <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-[#6D5CE7]/15 border border-[#6D5CE7]/40 text-xs font-bold text-[#5144B5]"><Lock className="w-3.5 h-3.5" /> BOT OWNER PORTAL</div>
            <h1 className="text-3xl font-semibold tracking-tight text-[#172033]">Bot Owner Control</h1>
            <p className="text-sm text-[#5B6475] leading-relaxed">This page is for the configured bot owner (<span className="font-mono text-[#4F46E5]">{BOT_OWNER_ID || "BOT_OWNER_ID env"}</span>). It shows live bot status and lets you control presence.</p>
          </div>
          <div className="shrink-0">
            {loading ? <div className="px-4 py-2.5 rounded-lg bg-white border border-slate-200 text-sm text-[#5B6475]">Checking session...</div>
            : !user ? <LiquidButton href={`${API_BASE}/login?redirect=${encodeURIComponent("/owner")}`}><LogIn className="w-4 h-4" /> Sign in as Bot Owner</LiquidButton>
            : isBotOwner ? <div className="rounded-xl bg-white border border-[#22C55E]/40 p-4 space-y-1.5 min-w-[240px]"><div className="flex items-center justify-between gap-2 text-xs"><span className="text-[#5B6475]">Operator</span><span className="inline-flex items-center gap-1 text-[#15803D] font-medium"><CheckCircle2 className="w-3.5 h-3.5" /> Authenticated</span></div><div className="text-sm font-semibold text-[#172033]">{user.username}</div><div className="text-[11px] font-mono text-[#5B6475]">ID: {user.id}</div></div>
            : <div className="rounded-xl bg-[#EF4444]/10 border border-[#EF4444]/40 p-4 text-sm text-[#B91C1C] flex items-center gap-2"><ShieldAlert className="w-4 h-4" /> Not authorized (bot owner only). <details className="mt-2 text-xs text-[#7F1D1D]"><summary>Debug</summary><pre>{JSON.stringify({ yourUserId: user?.id, ownerIds, match: ownerIds.includes(String(user?.id).trim()) }, null, 2)}</pre></details></div>}
          </div>
        </motion.section>

        {error && <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">{error}</div>}
        {notice && <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">{notice}</div>}

        {isBotOwner && (
          <>
            <ScrollReveal>
              <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
                <div className="rounded-2xl border border-slate-200 bg-white p-5"><p className="text-[11px] font-semibold uppercase tracking-wider text-[#64748B]">Bot</p><p className="mt-2 text-lg font-bold flex items-center gap-2"><Bot className="w-4 h-4 text-violet-600" />{status?.bot.username || "—"}</p><p className="text-xs text-[#64748B] mt-1">{status?.bot.ready ? "Online / Ready" : "Status unknown"}</p></div>
                <div className="rounded-2xl border border-slate-200 bg-white p-5"><p className="text-[11px] font-semibold uppercase tracking-wider text-[#64748B]">Servers</p><p className="mt-2 text-2xl font-bold">{status?.bot.guild_count ?? "—"}</p><p className="text-xs text-[#64748B] mt-1">Guilds connected</p></div>
                <div className="rounded-2xl border border-slate-200 bg-white p-5"><p className="text-[11px] font-semibold uppercase tracking-wider text-[#64748B]">Latency</p><p className="mt-2 text-2xl font-bold">{status ? `${status.bot.latency_ms}ms` : "—"}</p><p className="text-xs text-[#64748B] mt-1">Gateway latency</p></div>
                <div className="rounded-2xl border border-slate-200 bg-white p-5"><p className="text-[11px] font-semibold uppercase tracking-wider text-[#64748B]">Uptime</p><p className="mt-2 text-2xl font-bold">{status ? fmtUptime(status.bot.uptime_seconds) : "—"}</p><p className="text-xs text-[#64748B] mt-1 inline-flex items-center gap-1"><Clock3 className="w-3 h-3" /> Since start</p></div>
              </div>
            </ScrollReveal>

            <ScrollReveal>
              <div className="rounded-2xl border border-slate-200 bg-white p-6 space-y-4">
                <div className="flex items-center justify-between gap-3 flex-wrap">
                  <div><h2 className="text-lg font-semibold">Bot Presence Control</h2><p className="text-sm text-[#5B6475]">Update the bot&apos;s Discord status and activity (bot owner only).</p></div>
                  <button onClick={loadStatus} className="inline-flex items-center gap-2 px-3 py-2 rounded-lg border border-slate-200 bg-white text-sm font-medium hover:border-violet-300"><RefreshCw className="w-4 h-4" /> Refresh</button>
                </div>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  <label className="text-sm"><span className="block text-[#5B6475] mb-1 font-medium">Status</span>
                    <select value={presence.status} onChange={(e) => setPresence({ ...presence, status: e.target.value })} className="w-full rounded-xl border border-slate-200 bg-[#F8FAFC] px-3 py-2.5 text-sm">
                      <option value="online">Online</option><option value="idle">Idle</option><option value="dnd">Do Not Disturb</option><option value="invisible">Invisible</option>
                    </select>
                  </label>
                  <label className="text-sm"><span className="block text-[#5B6475] mb-1 font-medium">Activity type</span>
                    <select value={presence.activity_type} onChange={(e) => setPresence({ ...presence, activity_type: e.target.value })} className="w-full rounded-xl border border-slate-200 bg-[#F8FAFC] px-3 py-2.5 text-sm">
                      <option value="playing">Playing</option><option value="listening">Listening</option><option value="watching">Watching</option><option value="competing">Competing</option><option value="streaming">Streaming</option>
                    </select>
                  </label>
                  <label className="text-sm md:col-span-2"><span className="block text-[#5B6475] mb-1 font-medium">Activity text</span>
                    <input value={presence.activity_name} onChange={(e) => setPresence({ ...presence, activity_name: e.target.value })} maxLength={128} placeholder="e.g. Protecting servers" className="w-full rounded-xl border border-slate-200 bg-[#F8FAFC] px-3 py-2.5 text-sm" />
                  </label>
                  {presence.activity_type === "streaming" && (
                    <label className="text-sm md:col-span-2"><span className="block text-[#5B6475] mb-1 font-medium">Stream URL</span>
                      <input value={presence.url} onChange={(e) => setPresence({ ...presence, url: e.target.value })} placeholder="https://twitch.tv/..." className="w-full rounded-xl border border-slate-200 bg-[#F8FAFC] px-3 py-2.5 text-sm" />
                    </label>
                  )}
                </div>
                <div className="flex items-center gap-3">
                  <button onClick={savePresence} disabled={saving} className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-[#6D5CE7] hover:bg-[#5B4BD8] text-white text-sm font-semibold disabled:opacity-60"><Save className="w-4 h-4" /> {saving ? "Saving..." : "Save presence"}</button>
                  <span className="text-xs text-[#64748B]">Uses secure CSRF-protected API.</span>
                </div>
              </div>
            </ScrollReveal>

            <ScrollReveal>
              <div className="rounded-2xl border border-slate-200 bg-white p-6 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                <div>
                  <h2 className="text-base font-semibold">Server Owner Dashboard</h2>
                  <p className="text-sm text-[#5B6475] mt-1">Manage server security settings for servers you own (or bot-owner access where configured).</p>
                </div>
                <LiquidButton href="/dashboard" variant="secondary" size="sm">Open Dashboard <ArrowRight className="w-3 h-3" /></LiquidButton>
              </div>
            </ScrollReveal>
          </>
        )}

        <div className="text-xs text-[#5B6475] p-4 text-center">
          Signed in as bot owner? Go to <Link href="/dashboard" className="text-[#4F46E5] hover:underline">Server Dashboard</Link>. Need setup help? <Link href="/support" className="text-[#4F46E5] hover:underline">Support</Link>.
        </div>
      </main>
    </div>
  );
}
