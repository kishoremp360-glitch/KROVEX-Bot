"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { motion } from "framer-motion";
import { Activity, ArrowRight, Bot, CheckCircle2, Clock3, Lock, LogIn, RefreshCw, Save, Server, ShieldAlert, TrendingUp, Database, Shield, Terminal, Users, Cpu, MemoryStick, HardDrive, Wrench, Bell, BarChart3, Settings, List, AlertTriangle, Zap, GitBranch, Eye, ExternalLink } from "lucide-react";
import { API_BASE, AuthUser, BOT_OWNER_ID, DISCORD_CLIENT_ID, apiFetch } from "@/lib/api";
import { PublicNavbar } from "@/components/PublicNavbar";
import { ScrollReveal } from "@/components/ScrollReveal";
import { LiquidButton } from "@/components/LiquidButton";

type OwnerStatus = {
  bot: { id: string | null; username: string | null; avatar: string | null; ready: boolean; latency_ms: number; guild_count: number; uptime_seconds: number; commands_today?: number; errors_today?: number; shards?: number };
  presence: {
    status: string;
    platform?: string;
    sync_status?: "synchronized" | "pending" | "failed";
    last_synced_at?: string | null;
    last_error?: string | null;
    gateway_connected?: boolean;
    desired?: { status: string; activity_type: string; activity_name: string; url?: string | null; platform?: string } | null;
    rotator?: { enabled: boolean; interval_seconds: number; entries: Array<{ status: string; activity_type: string; activity_name: string; url?: string | null }> };
    activity: { type: string | null; name: string | null; state: string | null; url: string | null } | null;
  };
};

type GuildInfo = {
  id: string;
  name: string;
  icon?: string | null;
  member_count: number;
  owner_id: string;
  bot_joined_at?: string;
  features: string[];
  security_level?: number;
  bot_present: boolean;
};

type SystemHealth = {
  cpu_usage: number;
  memory_usage: number;
  disk_usage: number;
  event_loop_lag: number;
  db_size_mb: number;
  wal_size_mb: number;
  backup_status: { last_backup: string | null; backup_count: number; healthy: boolean };
  rate_limits: { active: number; blocked_today: number };
  errors_last_hour: number;
};

type AuditLogEntry = {
  id: number;
  actor_discord_id: string;
  action: string;
  target_type: string | null;
  target_id: string | null;
  outcome: string;
  metadata_json: string;
  created_at: string;
};

type CommandStats = {
  command: string;
  count: number;
  errors: number;
  avg_latency_ms: number;
};

function fmtUptime(sec: number) {
  const d = Math.floor(sec / 86400); const h = Math.floor((sec % 86400) / 3600); const m = Math.floor((sec % 3600) / 60);
  if (d > 0) return `${d}d ${h}h ${m}m`;
  if (h > 0) return `${h}h ${m}m`;
  return `${m}m`;
}

function fmtNumber(n: number) {
  if (n >= 1000000) return (n / 1000000).toFixed(1) + "M";
  if (n >= 1000) return (n / 1000).toFixed(1) + "K";
  return n.toString();
}

function fmtBytes(bytes: number) {
  const units = ["B", "KB", "MB", "GB"];
  let i = 0;
  while (bytes >= 1024 && i < units.length - 1) { bytes /= 1024; i++; }
  return bytes.toFixed(1) + " " + units[i];
}

function fmtDate(iso: string) {
  return new Date(iso).toLocaleString(undefined, { dateStyle: "short", timeStyle: "short" });
}

const TABS = [
  { id: "overview", label: "Overview", icon: Activity },
  { id: "guilds", label: "Guilds", icon: Server },
  { id: "presence", label: "Presence", icon: Activity },
  { id: "runtime", label: "Runtime", icon: Terminal },
  { id: "staff", label: "Staff & Team", icon: Users },
  { id: "console", label: "Console", icon: Terminal },
  { id: "emergency", label: "Emergency & Vault", icon: ShieldAlert },
  { id: "repo_intel", label: "Repo Intel", icon: Cpu },
  { id: "analytics", label: "Analytics", icon: BarChart3 },
  { id: "health", label: "System Health", icon: Activity },
  { id: "audit", label: "Audit Log", icon: List },
  { id: "config", label: "Configuration", icon: Settings },
] as const;

export default function OwnerPage() {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [loading, setLoading] = useState(true);
  const [activeTab, setActiveTab] = useState<typeof TABS[number]["id"]>("overview");
  const [status, setStatus] = useState<OwnerStatus | null>(null);
  const [guilds, setGuilds] = useState<GuildInfo[]>([]);
  const [health, setHealth] = useState<SystemHealth | null>(null);
  const [staffData, setStaffData] = useState<{
    roles: Array<{ name: string; rank: number; immutable: boolean }>;
    members: Array<{ discord_id: string; role_name: string; status: string; added_by: string; created_at: string }>;
    invitations: Array<{ id: string; discord_id: string; role_name: string; status: string; expires_at: string }>;
    activity_logs: Array<{ id: number; actor_id: string; action: string; target: string; details: string; created_at: string }>;
  } | null>(null);
  const [inviteForm, setInviteForm] = useState({ discord_id: "", role_name: "Support Staff" });
  const [consoleCmd, setConsoleCmd] = useState("");
  const [consoleHistory, setConsoleHistory] = useState<Array<{ command: string; output: string; timestamp: string; ok: boolean }>>([]);
  const [backupsList, setBackupsList] = useState<Array<{ name: string; size_bytes: number; created_at: string }>>([]);
  const [lockdownActive, setLockdownActive] = useState(false);
  const [repoScan, setRepoScan] = useState<{
    scanned_at: string;
    files_scanned: number;
    inventory: { total_discovered: number; prefix: number; slash: number; hybrid: number; groups: number; loaded_cogs: number; registered_commands: number };
    health: { duplicates: string[]; missing_descriptions: string[]; unregistered_in_runtime: string[] };
    recommendations: Array<{ name: string; priority: string; category: string; prefix_syntax: string; slash_syntax: string; purpose: string; permissions: string; complexity: string; reason: string; prompt: string; decision: string }>;
  } | null>(null);
  const [soulStatus, setSoulStatus] = useState<{ enabled: boolean; model: string } | null>(null);
  const [musicStatus, setMusicStatus] = useState<{ active_players: number } | null>(null);
  const [runtime, setRuntime] = useState<{
    gateway_connected: boolean;
    latency_ms: number;
    uptime_seconds: number;
    cpu_usage: number;
    memory_mb: number;
    cog_count: number;
    active_task_count: number;
    maintenance_mode: boolean;
    restart_in_progress: boolean;
    last_gateway_sync: string | null;
    recent_logs: Array<{ level?: string; message?: string; time?: string }>;
    recent_errors: Array<{ level?: string; message?: string; time?: string }>;
  } | null>(null);
  const [auditLogs, setAuditLogs] = useState<AuditLogEntry[]>([]);
  const [commandStats, setCommandStats] = useState<CommandStats[]>([]);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [guildsLoading, setGuildsLoading] = useState(false);
  const [healthLoading, setHealthLoading] = useState(false);
  const [auditLoading, setAuditLoading] = useState(false);
  const [presence, setPresence] = useState({ status: "online", activity_type: "playing", activity_name: "", url: "", platform: "desktop" });
  const [rotator, setRotator] = useState<{ enabled: boolean; interval_seconds: number; entries: Array<{ status: string; activity_type: string; activity_name: string; url?: string }> }>({
    enabled: false,
    interval_seconds: 30,
    entries: [{ status: "online", activity_type: "watching", activity_name: "KROVEX Security" }],
  });
  const [auditFilters, setAuditFilters] = useState({ limit: 50, actor: "", action: "" });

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

  useEffect(() => {
    if (!isBotOwner) return;
    apiFetch<NonNullable<typeof runtime>>("/api/owner/runtime").then((r) => { if (r.ok && r.data) setRuntime(r.data); });
    apiFetch<NonNullable<typeof staffData>>("/api/owner/staff/overview").then((r) => { if (r.ok && r.data) setStaffData(r.data); });
    apiFetch<{ enabled: boolean; model: string }>("/api/owner/soul").then((r) => { if (r.ok && r.data) setSoulStatus(r.data); });
    apiFetch<{ active_players: number }>("/api/owner/music").then((r) => { if (r.ok && r.data) setMusicStatus(r.data); });
  }, [isBotOwner]);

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
      platform: r.data!.presence?.platform || p.platform,
    }));
    if (r.data!.presence?.rotator) {
      setRotator({
        enabled: Boolean(r.data!.presence.rotator.enabled),
        interval_seconds: r.data!.presence.rotator.interval_seconds || 30,
        entries: (r.data!.presence.rotator.entries || []).map((e) => ({
          status: e.status || "online",
          activity_type: e.activity_type || "playing",
          activity_name: e.activity_name || "",
          url: e.url || "",
        })),
      });
    }
  }, []);

  const loadGuilds = useCallback(async () => {
    setGuildsLoading(true);
    const r = await apiFetch<{ guilds: GuildInfo[] }>("/api/owner/guilds");
    if (!r.ok || !r.data) { setError(r.error || "Could not load guilds."); setGuildsLoading(false); return; }
    setGuilds(r.data.guilds);
    setGuildsLoading(false);
  }, []);

  const loadHealth = useCallback(async () => {
    setHealthLoading(true);
    const r = await apiFetch<SystemHealth>("/api/owner/health");
    if (!r.ok || !r.data) { setError(r.error || "Could not load health."); setHealthLoading(false); return; }
    setHealth(r.data);
    setHealthLoading(false);
  }, []);

  const loadAudit = useCallback(async () => {
    setAuditLoading(true);
    const params = new URLSearchParams();
    params.set("limit", auditFilters.limit.toString());
    if (auditFilters.actor) params.set("actor", auditFilters.actor);
    if (auditFilters.action) params.set("action", auditFilters.action);
    const r = await apiFetch<{ audit: AuditLogEntry[] }>(`/api/owner/audit?${params}`);
    if (!r.ok || !r.data) { setError(r.error || "Could not load audit logs."); setAuditLoading(false); return; }
    setAuditLogs(r.data.audit);
    setAuditLoading(false);
  }, [auditFilters]);

  const loadCommands = useCallback(async () => {
    const r = await apiFetch<{ commands: CommandStats[] }>("/api/owner/commands");
    if (r.ok && r.data) setCommandStats(r.data.commands);
  }, []);

  useEffect(() => {
    if (isBotOwner) {
      void loadStatus();
      void loadGuilds();
      void loadHealth();
      void loadAudit();
      void loadCommands();
    }
  }, [isBotOwner, loadStatus, loadGuilds, loadHealth, loadAudit, loadCommands]);

  async function savePresence() {
    setSaving(true); setNotice(null); setError(null);
    const r = await apiFetch("/api/owner/presence", { method: "POST", body: JSON.stringify(presence) });
    setSaving(false);
    if (!r.ok) { setError(r.error || "Failed to update presence."); return; }
    setNotice("Bot presence updated.");
    await loadStatus();
  }

  async function saveRotator() {
    setSaving(true); setNotice(null); setError(null);
    const r = await apiFetch("/api/owner/presence/rotator", { method: "POST", body: JSON.stringify(rotator) });
    setSaving(false);
    if (!r.ok) { setError(r.error || "Failed to update presence rotator."); return; }
    setNotice(rotator.enabled ? "Presence rotator enabled." : "Presence rotator saved (disabled).");
    await loadStatus();
  }

  async function leaveGuild(guildId: string) {
    if (!confirm(`Leave guild ${guildId}? This cannot be undone.`)) return;
    const r = await apiFetch(`/api/owner/guilds/${guildId}/leave`, { method: "POST" });
    if (!r.ok) { setError(r.error || "Failed to leave guild."); return; }
    setNotice("Left guild successfully.");
    await loadGuilds();
  }

  async function restartBot() {
    if (!confirm("Restart the bot? This will disconnect all voice connections and briefly interrupt service.")) return;
    const r = await apiFetch("/api/owner/restart", { method: "POST" });
    if (!r.ok) { setError(r.error || "Failed to restart bot."); return; }
    setNotice("Bot restart initiated.");
  }

  async function triggerBackup() {
    const r = await apiFetch("/api/owner/backup", { method: "POST" });
    if (!r.ok) { setError(r.error || "Failed to trigger backup."); return; }
    setNotice("Backup triggered successfully.");
    await loadHealth();
  }

  if (loading) {
    return (
      <div className="min-h-screen flex flex-col bg-[#F5F7FB] text-[#172033] cyber-grid">
        <PublicNavbar />
        <main className="flex-1 max-w-6xl w-full mx-auto px-6 py-12 space-y-8">
          <div className="flex items-center justify-center h-64">
            <div className="flex flex-col items-center gap-4">
              <div className="w-12 h-12 border-4 border-violet-500 border-t-transparent rounded-full animate-spin" />
              <p className="text-sm text-[#5B6475]">Loading Owner Portal...</p>
            </div>
          </div>
        </main>
      </div>
    );
  }

  return (
    <div className="min-h-screen flex flex-col bg-[#05070A] text-[#E0F7FF] cyber-grid">
      <PublicNavbar />
      <main className="flex-1 max-w-7xl w-full mx-auto px-6 py-8 space-y-6">
        {/* Header */}
        <motion.section initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.4 }} className="rounded-2xl border border-[#22FF22]/25 bg-[#0B1116] p-6 sm:p-8 flex flex-col lg:flex-row lg:items-center justify-between gap-6 shadow-[0_0_30px_rgba(34,255,34,0.06)]">
          <div className="space-y-2 max-w-2xl">
            <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-[#22FF22]/15 border border-[#22FF22]/40 text-xs font-bold text-[#22FF22]"><Lock className="w-3.5 h-3.5" /> BOT OWNER PORTAL</div>
            <h1 className="text-3xl font-semibold tracking-tight text-[#E0F7FF]">Bot Owner Command Center</h1>
            <p className="text-sm text-[#94A3B8] leading-relaxed">Centralized monitoring, management, and control for KROVEX.</p>
          </div>
          <div className="shrink-0 flex flex-wrap items-center gap-3">
            {loading ? <div className="px-4 py-2.5 rounded-lg bg-white border border-slate-200 text-sm text-[#5B6475]">Checking session...</div>
            : !user ? <LiquidButton href={`${API_BASE}/login?redirect=${encodeURIComponent("/owner")}`}><LogIn className="w-4 h-4" /> Sign in as Bot Owner</LiquidButton>
            : isBotOwner ? <div className="rounded-xl bg-white border border-[#22C55E]/40 p-4 space-y-1.5 min-w-[240px]"><div className="flex items-center justify-between gap-2 text-xs"><span className="text-[#5B6475]">Operator</span><span className="inline-flex items-center gap-1 text-[#15803D] font-medium"><CheckCircle2 className="w-3.5 h-3.5" /> Authenticated</span></div><div className="text-sm font-semibold text-[#172033]">{user.username}</div><div className="text-[11px] font-mono text-[#5B6475]">ID: {user.id}</div></div>
            : <div className="rounded-xl bg-[#EF4444]/10 border border-[#EF4444]/40 p-4 text-sm text-[#B91C1C] flex items-center gap-2"><ShieldAlert className="w-4 h-4" /> Not authorized (bot owner only). <details className="mt-2 text-xs text-[#7F1D1D]"><summary>Debug</summary><pre>{JSON.stringify({ yourUserId: user?.id, ownerIds, match: ownerIds.includes(String(user?.id).trim()) }, null, 2)}</pre></details></div>}
          </div>
        </motion.section>

        {error && <motion.div initial={{ opacity: 0, y: -10 }} animate={{ opacity: 1, y: 0 }} className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700 flex items-center gap-2"><AlertTriangle className="w-4 h-4 shrink-0" /> {error} <button onClick={() => setError(null)} className="ml-auto text-rose-500 hover:text-rose-700">✕</button></motion.div>}
        {notice && <motion.div initial={{ opacity: 0, y: -10 }} animate={{ opacity: 1, y: 0 }} className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800 flex items-center gap-2"><CheckCircle2 className="w-4 h-4 shrink-0" /> {notice} <button onClick={() => setNotice(null)} className="ml-auto text-emerald-500 hover:text-emerald-700">✕</button></motion.div>}

        {!isBotOwner ? null : (
          <>
            {/* Tab Navigation */}
            <motion.nav initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.3, delay: 0.1 }} className="rounded-2xl border border-[#22FF22]/25 bg-[#0B1116] overflow-hidden">
              <div className="flex overflow-x-auto pb-1" role="tablist">
                {TABS.map((tab) => (
                  <button
                    key={tab.id}
                    role="tab"
                    aria-selected={activeTab === tab.id}
                    onClick={() => setActiveTab(tab.id)}
                    className={`flex items-center gap-2 px-5 py-3 text-sm font-medium transition-colors whitespace-nowrap relative ${
                      activeTab === tab.id
                        ? "text-[#22FF22] bg-[#22FF22]/10 border-b-2 border-[#22FF22]"
                        : "text-[#94A3B8] hover:text-[#E0F7FF] hover:bg-white/5"
                    }`}
                  >
                    <tab.icon className="w-4 h-4" />
                    {tab.label}
                  </button>
                ))}
              </div>
              <div className="absolute bottom-0 left-0 right-0 h-1 bg-gradient-to-r from-transparent via-[#6D5CE7] to-transparent opacity-20" />
            </motion.nav>

            {/* Tab Panels */}
            <motion.div initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.3, delay: 0.2 }} className="mt-4">

              {/* OVERVIEW TAB */}
              {activeTab === "overview" && (
                <div className="space-y-6">
                  {/* Status Cards */}
                  <ScrollReveal>
                    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                      <StatCard icon={<Bot className="w-5 h-5 text-violet-600" />} label="Bot Status" value={status?.bot.ready ? "Online" : "Offline"} trend={status?.bot.ready ? "up" : "down"} trendLabel={status?.bot.ready ? "Ready" : "Not Ready"} />
                      <StatCard icon={<Server className="w-5 h-5 text-blue-600" />} label="Guilds" value={fmtNumber(status?.bot.guild_count ?? 0)} trend="up" trendLabel={`${status?.bot.guild_count ?? 0} servers`} />
                      <StatCard icon={<Zap className="w-5 h-5 text-yellow-600" />} label="Latency" value={`${status?.bot.latency_ms ?? 0}ms`} trend={status && status.bot.latency_ms < 100 ? "up" : "down"} trendLabel={status && status.bot.latency_ms < 100 ? "Healthy" : "High"} />
                      <StatCard icon={<Clock3 className="w-5 h-5 text-green-600" />} label="Uptime" value={status ? fmtUptime(status.bot.uptime_seconds) : "—"} trend="up" trendLabel="Since start" />
                    </div>
                  </ScrollReveal>

                  {/* Secondary Metrics */}
                  <ScrollReveal>
                    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                      <StatCard icon={<Terminal className="w-5 h-5 text-purple-600" />} label="Commands Today" value={fmtNumber(status?.bot.commands_today ?? 0)} trend="up" trendLabel={`${status?.bot.commands_today ?? 0} executed`} />
                      <StatCard icon={<AlertTriangle className="w-5 h-5 text-red-600" />} label="Errors Today" value={fmtNumber(status?.bot.errors_today ?? 0)} trend={status && (status.bot.errors_today ?? 0) === 0 ? "up" : "down"} trendLabel={status && (status.bot.errors_today ?? 0) === 0 ? "Clean" : "Has Errors"} />
                      <StatCard icon={<GitBranch className="w-5 h-5 text-orange-600" />} label="Shards" value={String(status?.bot.shards ?? 1)} trend="neutral" trendLabel={`${status?.bot.shards ?? 1} active`} />
                      <StatCard icon={<Users className="w-5 h-5 text-pink-600" />} label="Total Members" value={fmtNumber(guilds.reduce((sum, g) => sum + g.member_count, 0))} trend="up" trendLabel="Across all guilds" />
                    </div>
                  </ScrollReveal>

                  {/* System & Service Summary (12-point Overview) */}
                  <ScrollReveal>
                    <div className="rounded-2xl border border-slate-200 bg-white p-6 space-y-4">
                      <h2 className="text-lg font-semibold">Command Center Summary</h2>
                      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
                        <div className="p-3.5 rounded-xl border border-slate-200 bg-[#F8FAFC]">
                          <span className="text-[#5B6475]">Version &amp; Release</span>
                          <p className="font-semibold text-[#172033] mt-1">KROVEX v2.0 • Production</p>
                        </div>
                        <div className="p-3.5 rounded-xl border border-slate-200 bg-[#F8FAFC]">
                          <span className="text-[#5B6475]">Active Staff &amp; Pending Invites</span>
                          <p className="font-semibold text-[#172033] mt-1">
                            {(staffData?.members || []).filter((m) => m.status === "active").length} active • {(staffData?.invitations || []).filter((i) => i.status === "pending").length} pending
                          </p>
                        </div>
                        <div className="p-3.5 rounded-xl border border-slate-200 bg-[#F8FAFC]">
                          <span className="text-[#5B6475]">SOUL AI Health</span>
                          <p className={`font-semibold mt-1 ${soulStatus?.enabled ? "text-emerald-600" : "text-amber-600"}`}>
                            {soulStatus?.enabled ? `Online (${soulStatus.model})` : "Not Configured"}
                          </p>
                        </div>
                        <div className="p-3.5 rounded-xl border border-slate-200 bg-[#F8FAFC]">
                          <span className="text-[#5B6475]">Music Engine</span>
                          <p className="font-semibold text-[#172033] mt-1">{musicStatus?.active_players ?? 0} active player(s)</p>
                        </div>
                        <div className="p-3.5 rounded-xl border border-slate-200 bg-[#F8FAFC]">
                          <span className="text-[#5B6475]">Latest Backup</span>
                          <p className={`font-semibold mt-1 ${health?.backup_status?.healthy ? "text-emerald-600" : "text-amber-600"}`}>
                            {health?.backup_status?.last_backup ? fmtDate(health.backup_status.last_backup) : "No backup yet"}
                          </p>
                        </div>
                        <div className="p-3.5 rounded-xl border border-slate-200 bg-[#F8FAFC]">
                          <span className="text-[#5B6475]">API Providers</span>
                          <p className="font-semibold text-emerald-600 mt-1">Discord Gateway • SQLite • {soulStatus?.enabled ? "Groq AI" : "Groq Off"}</p>
                        </div>
                        <div className="p-3.5 rounded-xl border border-slate-200 bg-[#F8FAFC]">
                          <span className="text-[#5B6475]">Recent Admin Activity</span>
                          <p className="font-semibold text-[#172033] mt-1">{auditLogs.length} recent audit event(s)</p>
                        </div>
                        <div className="p-3.5 rounded-xl border border-slate-200 bg-[#F8FAFC]">
                          <span className="text-[#5B6475]">Owner Alerts</span>
                          <p className={`font-semibold mt-1 ${(runtime?.recent_errors?.length ?? 0) > 0 || !status?.bot.ready ? "text-rose-600" : "text-emerald-600"}`}>
                            {!status?.bot.ready ? "Gateway Offline" : (runtime?.recent_errors?.length ?? 0) > 0 ? `${runtime?.recent_errors?.length} recent error(s)` : "All systems nominal"}
                          </p>
                        </div>
                      </div>
                    </div>
                  </ScrollReveal>

                  {/* Quick Actions */}
                  <ScrollReveal>
                    <div className="rounded-2xl border border-slate-200 bg-white p-6">
                      <h2 className="text-lg font-semibold mb-4 flex items-center gap-2"><Zap className="w-5 h-5 text-violet-600" /> Quick Actions</h2>
                      <div className="flex flex-wrap gap-3">
                        <button onClick={loadStatus} className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl border border-slate-200 bg-white text-sm font-medium hover:border-violet-300 hover:bg-[#F8F9FC] transition-colors"><RefreshCw className="w-4 h-4" /> Refresh All</button>
                        <button onClick={loadGuilds} disabled={guildsLoading} className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl border border-slate-200 bg-white text-sm font-medium hover:border-violet-300 hover:bg-[#F8F9FC] transition-colors disabled:opacity-50"><Server className="w-4 h-4" /> Refresh Guilds</button>
                        <button onClick={loadHealth} disabled={healthLoading} className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl border border-slate-200 bg-white text-sm font-medium hover:border-violet-300 hover:bg-[#F8F9FC] transition-colors disabled:opacity-50"><Activity className="w-4 h-4" /> Refresh Health</button>
                        <button onClick={triggerBackup} className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl border border-slate-200 bg-white text-sm font-medium hover:border-violet-300 hover:bg-[#F8F9FC] transition-colors"><Database className="w-4 h-4" /> Trigger Backup</button>
                        <button onClick={restartBot} className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl border border-rose-200 bg-rose-50 text-sm font-medium hover:border-rose-300 hover:bg-rose-100 transition-colors text-rose-700"><RefreshCw className="w-4 h-4" /> Restart Bot</button>
                      </div>
                    </div>
                  </ScrollReveal>
                </div>
              )}

              {/* GUILDS TAB */}
              {activeTab === "guilds" && (
                <div className="space-y-6">
                  <ScrollReveal>
                    <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 mb-4">
                      <div>
                        <h2 className="text-xl font-semibold">Guild Management</h2>
                        <p className="text-sm text-[#5B6475] mt-1">View and manage all servers KROVEX is connected to.</p>
                      </div>
                      <button onClick={loadGuilds} disabled={guildsLoading} className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl border border-slate-200 bg-white text-sm font-medium hover:border-violet-300 hover:bg-[#F8F9FC] transition-colors disabled:opacity-50"><RefreshCw className="w-4 h-4" /> Refresh</button>
                    </div>
                  </ScrollReveal>

                  <ScrollReveal>
                    {guildsLoading ? (
                      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
                        {[1,2,3,4,5,6].map(i => <GuildCardSkeleton key={i} />)}
                      </div>
                    ) : guilds.length === 0 ? (
                      <div className="rounded-2xl border border-slate-200 bg-white p-12 text-center">
                        <Server className="w-12 h-12 mx-auto text-slate-300 mb-4" />
                        <h3 className="text-lg font-semibold text-[#172033]">No Guilds Found</h3>
                        <p className="text-sm text-[#5B6475] mt-2">KROVEX is not in any servers, or you don't have access.</p>
                      </div>
                    ) : (
                      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
                        {guilds.map((guild) => (
                          <GuildCard key={guild.id} guild={guild} onLeave={() => leaveGuild(guild.id)} />
                        ))}
                      </div>
                    )}
                  </ScrollReveal>
                </div>
              )}

              {/* PRESENCE TAB */}
              {activeTab === "presence" && (
                <div className="space-y-6">
                  <ScrollReveal>
                    <div className="rounded-2xl border border-slate-200 bg-white p-6 space-y-4">
                      <div className="flex items-center justify-between gap-3 flex-wrap">
                        <div><h2 className="text-lg font-semibold">Bot Presence Control</h2><p className="text-sm text-[#5B6475]">Update the bot's Discord status and activity (bot owner only).</p></div>
                        <button onClick={loadStatus} className="inline-flex items-center gap-2 px-3 py-2 rounded-lg border border-slate-200 bg-white text-sm font-medium hover:border-violet-300"><RefreshCw className="w-4 h-4" /> Refresh</button>
                      </div>
                      {/* Live Synchronization Status */}
                      <div className="rounded-xl border border-slate-200 bg-[#F8FAFC] p-4 grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
                        <div>
                          <span className="block text-[#5B6475] font-medium mb-1">Sync Status</span>
                          {status?.presence?.sync_status === "synchronized" && <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-emerald-50 text-emerald-700 font-semibold border border-emerald-200">Presence successfully synchronized</span>}
                          {status?.presence?.sync_status === "pending" && <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-amber-50 text-amber-700 font-semibold border border-amber-200">Gateway update pending</span>}
                          {status?.presence?.sync_status === "failed" && <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-rose-50 text-rose-700 font-semibold border border-rose-200">Synchronization failed</span>}
                          {!status?.presence?.sync_status && <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-slate-100 text-slate-700 font-semibold">Configuration saved</span>}
                        </div>
                        <div>
                          <span className="block text-[#5B6475] font-medium mb-1">Gateway &amp; Live Presence</span>
                          <p className="font-medium text-[#172033]">
                            {status?.presence?.gateway_connected ? "Connected" : "Disconnected"} • {status?.presence?.status || "unknown"}
                            {status?.presence?.activity?.name ? ` (${status.presence.activity.type}: ${status.presence.activity.name})` : ""}
                          </p>
                        </div>
                        <div>
                          <span className="block text-[#5B6475] font-medium mb-1">Last Synced</span>
                          <p className="font-medium text-[#172033]">{status?.presence?.last_synced_at ? new Date(status.presence.last_synced_at).toLocaleString() : "Not yet synced"}</p>
                          {status?.presence?.last_error && <p className="text-rose-600 mt-0.5">{status.presence.last_error}</p>}
                        </div>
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
                        <label className="text-sm"><span className="block text-[#5B6475] mb-1 font-medium">Platform / Device</span>
                          <select value={presence.platform} onChange={(e) => setPresence({ ...presence, platform: e.target.value })} className="w-full rounded-xl border border-slate-200 bg-[#F8FAFC] px-3 py-2.5 text-sm">
                            <option value="desktop">Desktop</option><option value="web">Web</option><option value="mobile">Mobile</option><option value="console">Console</option><option value="vr">VR</option>
                          </select>
                        </label>
                        <label className="text-sm"><span className="block text-[#5B6475] mb-1 font-medium">Activity text</span>
                          <input value={presence.activity_name} onChange={(e) => setPresence({ ...presence, activity_name: e.target.value })} maxLength={128} placeholder="e.g. Protecting servers" className="w-full rounded-xl border border-slate-200 bg-[#F8FAFC] px-3 py-2.5 text-sm" />
                        </label>
                        {presence.activity_type === "streaming" && (
                          <label className="text-sm md:col-span-2"><span className="block text-[#5B6475] mb-1 font-medium">Stream URL</span>
                            <input value={presence.url} onChange={(e) => setPresence({ ...presence, url: e.target.value })} placeholder="https://twitch.tv/..." className="w-full rounded-xl border border-slate-200 bg-[#F8FAFC] px-3 py-2.5 text-sm" />
                          </label>
                        )}
                      </div>
                      <div className="flex items-center gap-3 flex-wrap">
                        <button onClick={savePresence} disabled={saving} className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-[#6D5CE7] hover:bg-[#5B4BD8] text-white text-sm font-semibold disabled:opacity-60"><Save className="w-4 h-4" /> {saving ? "Saving..." : "Save presence"}</button>
                        <span className="text-xs text-[#64748B]">Uses secure CSRF-protected API. Platform icon updates on next Gateway reconnect.</span>
                      </div>
                    </div>
                  </ScrollReveal>

                  {/* Presence Rotator (Auto-Status) */}
                  <ScrollReveal>
                    <div className="rounded-2xl border border-slate-200 bg-white p-6 space-y-4">
                      <div className="flex items-center justify-between gap-3 flex-wrap">
                        <div>
                          <h3 className="text-lg font-semibold">Presence Rotator (Auto-Status)</h3>
                          <p className="text-sm text-[#5B6475]">Automatically cycle the bot&apos;s status and activity on a timer.</p>
                        </div>
                        <label className="inline-flex items-center gap-2 text-sm font-medium cursor-pointer">
                          <input type="checkbox" checked={rotator.enabled} onChange={(e) => setRotator({ ...rotator, enabled: e.target.checked })} className="rounded border-slate-300 text-[#6D5CE7] focus:ring-[#6D5CE7]" />
                          Enabled
                        </label>
                      </div>
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                        <label className="text-sm">
                          <span className="block text-[#5B6475] mb-1 font-medium">Interval (seconds, 10–3600)</span>
                          <input type="number" min={10} max={3600} value={rotator.interval_seconds} onChange={(e) => setRotator({ ...rotator, interval_seconds: Number(e.target.value) || 30 })} className="w-full rounded-xl border border-slate-200 bg-[#F8FAFC] px-3 py-2 text-sm" />
                        </label>
                      </div>
                      <div className="space-y-2">
                        {rotator.entries.map((entry, idx) => (
                          <div key={idx} className="grid grid-cols-1 md:grid-cols-12 gap-2 items-center p-3 rounded-xl border border-slate-200 bg-[#F8FAFC]">
                            <select value={entry.status} onChange={(e) => { const next = [...rotator.entries]; next[idx] = { ...entry, status: e.target.value }; setRotator({ ...rotator, entries: next }); }} className="md:col-span-2 rounded-lg border border-slate-200 bg-white px-2.5 py-2 text-sm">
                              <option value="online">Online</option><option value="idle">Idle</option><option value="dnd">DND</option><option value="invisible">Invisible</option>
                            </select>
                            <select value={entry.activity_type} onChange={(e) => { const next = [...rotator.entries]; next[idx] = { ...entry, activity_type: e.target.value }; setRotator({ ...rotator, entries: next }); }} className="md:col-span-3 rounded-lg border border-slate-200 bg-white px-2.5 py-2 text-sm">
                              <option value="playing">Playing</option><option value="listening">Listening</option><option value="watching">Watching</option><option value="competing">Competing</option><option value="streaming">Streaming</option>
                            </select>
                            <input value={entry.activity_name} onChange={(e) => { const next = [...rotator.entries]; next[idx] = { ...entry, activity_name: e.target.value }; setRotator({ ...rotator, entries: next }); }} placeholder="Activity text..." maxLength={128} className="md:col-span-6 rounded-lg border border-slate-200 bg-white px-2.5 py-2 text-sm" />
                            <button type="button" onClick={() => setRotator({ ...rotator, entries: rotator.entries.filter((_, i) => i !== idx) })} className="md:col-span-1 px-2.5 py-2 rounded-lg border border-rose-200 text-rose-600 hover:bg-rose-50 text-xs font-medium">Remove</button>
                          </div>
                        ))}
                      </div>
                      <div className="flex items-center gap-3 flex-wrap">
                        <button type="button" onClick={() => setRotator({ ...rotator, entries: [...rotator.entries, { status: "online", activity_type: "playing", activity_name: "" }] })} className="px-3.5 py-2 rounded-xl border border-slate-200 bg-white hover:border-violet-300 text-sm font-medium">+ Add entry</button>
                        <button type="button" onClick={saveRotator} disabled={saving} className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-[#6D5CE7] hover:bg-[#5B4BD8] text-white text-sm font-semibold disabled:opacity-60"><Save className="w-4 h-4" /> {saving ? "Saving..." : "Save rotator"}</button>
                      </div>
                    </div>
                  </ScrollReveal>

                  {/* Presence Presets */}
                  <ScrollReveal>
                    <div className="rounded-2xl border border-slate-200 bg-white p-6">
                      <h3 className="text-lg font-semibold mb-4">Presence Presets</h3>
                      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
                        {PRESETS.map(p => (
                          <button key={p.name} onClick={() => setPresence({ ...presence, status: p.status, activity_type: p.type, activity_name: p.name, url: p.url })} className="p-4 rounded-xl border border-slate-200 bg-white hover:border-violet-300 hover:bg-[#F8F9FC] transition-colors text-left">
                            <p className="font-semibold text-[#172033]">{p.name}</p>
                            <p className="text-xs text-[#5B6475] mt-1">{p.type} • {p.status}</p>
                          </button>
                        ))}
                      </div>
                    </div>
                  </ScrollReveal>
                </div>
              )}

              {/* RUNTIME CONTROL CENTER TAB */}
              {activeTab === "runtime" && (
                <div className="space-y-6">
                  <ScrollReveal>
                    <div className="rounded-2xl border border-slate-200 bg-white p-6 space-y-4">
                      <div className="flex items-center justify-between gap-3 flex-wrap">
                        <div>
                          <h2 className="text-lg font-semibold">Live Bot Runtime Control Center</h2>
                          <p className="text-sm text-[#5B6475]">Real-time Gateway, process, cog, and task telemetry (bot owner only).</p>
                        </div>
                        <button
                          onClick={async () => {
                            const r = await apiFetch<NonNullable<typeof runtime>>("/api/owner/runtime");
                            if (r.ok && r.data) setRuntime(r.data);
                            await loadHealth();
                          }}
                          className="inline-flex items-center gap-2 px-3 py-2 rounded-lg border border-slate-200 bg-white text-sm font-medium hover:border-violet-300"
                        >
                          <RefreshCw className="w-4 h-4" /> Refresh
                        </button>
                      </div>
                      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                        <div className="p-4 rounded-xl border border-slate-200 bg-[#F8FAFC]">
                          <p className="text-xs text-[#5B6475]">Gateway</p>
                          <p className={`text-base font-bold mt-1 ${runtime?.gateway_connected ? "text-emerald-600" : "text-rose-600"}`}>
                            {runtime?.gateway_connected ? "Connected" : "Disconnected"}
                          </p>
                          <p className="text-xs text-[#64748B] mt-0.5">{runtime?.latency_ms ?? 0} ms</p>
                        </div>
                        <div className="p-4 rounded-xl border border-slate-200 bg-[#F8FAFC]">
                          <p className="text-xs text-[#5B6475]">CPU &amp; Memory</p>
                          <p className="text-base font-bold mt-1 text-[#172033]">{runtime?.cpu_usage ?? 0}% • {runtime?.memory_mb ?? 0} MB</p>
                          <p className="text-xs text-[#64748B] mt-0.5">Uptime: {fmtUptime(runtime?.uptime_seconds ?? 0)}</p>
                        </div>
                        <div className="p-4 rounded-xl border border-slate-200 bg-[#F8FAFC]">
                          <p className="text-xs text-[#5B6475]">Cogs &amp; Tasks</p>
                          <p className="text-base font-bold mt-1 text-[#172033]">{runtime?.cog_count ?? 0} cogs</p>
                          <p className="text-xs text-[#64748B] mt-0.5">{runtime?.active_task_count ?? 0} active tasks</p>
                        </div>
                        <div className="p-4 rounded-xl border border-slate-200 bg-[#F8FAFC]">
                          <p className="text-xs text-[#5B6475]">Maintenance Mode</p>
                          <p className={`text-base font-bold mt-1 ${runtime?.maintenance_mode ? "text-amber-600" : "text-emerald-600"}`}>
                            {runtime?.maintenance_mode ? "Enabled" : "Disabled"}
                          </p>
                          <p className="text-xs text-[#64748B] mt-0.5">{runtime?.restart_in_progress ? "Restarting..." : "Nominal"}</p>
                        </div>
                      </div>
                      <div className="flex flex-wrap gap-3 pt-2">
                        <button
                          onClick={async () => {
                            if (!confirm("Reconnect Discord Gateway?")) return;
                            const r = await apiFetch("/api/owner/runtime/reconnect", { method: "POST" });
                            if (!r.ok) { setError(r.error || "Reconnect failed."); return; }
                            setNotice("Gateway reconnect initiated.");
                            const rt = await apiFetch<NonNullable<typeof runtime>>("/api/owner/runtime");
                            if (rt.ok && rt.data) setRuntime(rt.data);
                          }}
                          className="px-4 py-2 rounded-xl border border-slate-200 bg-white hover:border-violet-300 text-sm font-medium"
                        >
                          Safe Gateway Reconnect
                        </button>
                        <button
                          onClick={async () => {
                            const next = !runtime?.maintenance_mode;
                            const r = await apiFetch("/api/owner/runtime/maintenance", { method: "POST", body: JSON.stringify({ enabled: next }) });
                            if (!r.ok) { setError(r.error || "Failed to toggle maintenance mode."); return; }
                            setNotice(next ? "Maintenance mode enabled." : "Maintenance mode disabled.");
                            const rt = await apiFetch<NonNullable<typeof runtime>>("/api/owner/runtime");
                            if (rt.ok && rt.data) setRuntime(rt.data);
                          }}
                          className="px-4 py-2 rounded-xl border border-amber-200 bg-amber-50 text-amber-800 hover:bg-amber-100 text-sm font-medium"
                        >
                          {runtime?.maintenance_mode ? "Disable Maintenance Mode" : "Enable Maintenance Mode"}
                        </button>
                        <button
                          onClick={async () => {
                            if (!confirm("Restart the bot process? Render will automatically bring it back online.")) return;
                            const r = await apiFetch("/api/owner/restart", { method: "POST" });
                            if (!r.ok) { setError(r.error || "Restart request failed."); return; }
                            setNotice("Controlled restart initiated.");
                            const rt = await apiFetch<NonNullable<typeof runtime>>("/api/owner/runtime");
                            if (rt.ok && rt.data) setRuntime(rt.data);
                          }}
                          className="px-4 py-2 rounded-xl border border-rose-200 bg-rose-50 text-rose-700 hover:bg-rose-100 text-sm font-medium"
                        >
                          Controlled Restart
                        </button>
                      </div>
                    </div>
                  </ScrollReveal>
                </div>
              )}

              {/* STAFF & TEAM MANAGEMENT TAB */}
              {activeTab === "staff" && (
                <div className="space-y-6">
                  <ScrollReveal>
                    <div className="rounded-2xl border border-slate-200 bg-white p-6 space-y-4">
                      <div className="flex items-center justify-between gap-3 flex-wrap">
                        <div>
                          <h2 className="text-lg font-semibold">Staff &amp; Team Management</h2>
                          <p className="text-sm text-[#5B6475]">Invite staff by immutable Discord User ID, manage roles, and audit team activity.</p>
                        </div>
                        <button
                          onClick={async () => {
                            const r = await apiFetch<NonNullable<typeof staffData>>("/api/owner/staff/overview");
                            if (r.ok && r.data) setStaffData(r.data);
                          }}
                          className="inline-flex items-center gap-2 px-3 py-2 rounded-lg border border-slate-200 bg-white text-sm font-medium hover:border-violet-300"
                        >
                          <RefreshCw className="w-4 h-4" /> Refresh
                        </button>
                      </div>
                      <div className="grid grid-cols-1 md:grid-cols-3 gap-3 items-end p-4 rounded-xl border border-slate-200 bg-[#F8FAFC]">
                        <label className="text-sm">
                          <span className="block text-[#5B6475] mb-1 font-medium">Discord User ID</span>
                          <input value={inviteForm.discord_id} onChange={(e) => setInviteForm({ ...inviteForm, discord_id: e.target.value })} placeholder="e.g. 1457380609641938981" className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm" />
                        </label>
                        <label className="text-sm">
                          <span className="block text-[#5B6475] mb-1 font-medium">Role</span>
                          <select value={inviteForm.role_name} onChange={(e) => setInviteForm({ ...inviteForm, role_name: e.target.value })} className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm">
                            {(staffData?.roles || [{ name: "Co-Owner" }, { name: "Administrator" }, { name: "Head Developer" }, { name: "Developer" }, { name: "Head Moderator" }, { name: "Moderator" }, { name: "Support Manager" }, { name: "Support Staff" }, { name: "Analyst" }])
                              .filter((r) => r.name !== "Owner")
                              .map((r) => <option key={r.name} value={r.name}>{r.name}</option>)}
                          </select>
                        </label>
                        <button
                          onClick={async () => {
                            const r = await apiFetch("/api/owner/staff/invite", { method: "POST", body: JSON.stringify(inviteForm) });
                            if (!r.ok) { setError(r.error || "Failed to send invite."); return; }
                            setNotice(`Invited ${inviteForm.discord_id} as ${inviteForm.role_name}.`);
                            setInviteForm({ ...inviteForm, discord_id: "" });
                            const ov = await apiFetch<NonNullable<typeof staffData>>("/api/owner/staff/overview");
                            if (ov.ok && ov.data) setStaffData(ov.data);
                          }}
                          className="px-4 py-2 rounded-xl bg-[#6D5CE7] hover:bg-[#5B4BD8] text-white text-sm font-semibold"
                        >
                          Send Invitation
                        </button>
                      </div>
                      <div className="space-y-2">
                        <h3 className="text-sm font-semibold text-[#172033]">Staff Directory ({staffData?.members?.length ?? 0})</h3>
                        {(staffData?.members || []).map((m) => (
                          <div key={m.discord_id} className="flex items-center justify-between gap-3 flex-wrap p-3 rounded-xl border border-slate-200 bg-white text-sm">
                            <div>
                              <span className="font-semibold text-[#172033]">{m.discord_id}</span>
                              <span className="ml-2 px-2 py-0.5 rounded-full text-xs bg-violet-50 text-violet-700 font-medium">{m.role_name}</span>
                              <span className={`ml-2 px-2 py-0.5 rounded-full text-xs font-medium ${m.status === "active" ? "bg-emerald-50 text-emerald-700" : "bg-rose-50 text-rose-700"}`}>{m.status}</span>
                            </div>
                            {m.role_name !== "Owner" && (
                              <div className="flex items-center gap-2">
                                <button
                                  onClick={async () => {
                                    const next = m.status === "active" ? "suspended" : "active";
                                    const r = await apiFetch(`/api/owner/staff/members/${m.discord_id}/status`, { method: "POST", body: JSON.stringify({ status: next }) });
                                    if (!r.ok) { setError(r.error || "Failed to update status."); return; }
                                    const ov = await apiFetch<NonNullable<typeof staffData>>("/api/owner/staff/overview");
                                    if (ov.ok && ov.data) setStaffData(ov.data);
                                  }}
                                  className="px-2.5 py-1 rounded-lg border border-slate-200 text-xs font-medium hover:bg-slate-50"
                                >
                                  {m.status === "active" ? "Suspend" : "Reactivate"}
                                </button>
                                <button
                                  onClick={async () => {
                                    if (!confirm(`Remove staff member ${m.discord_id}?`)) return;
                                    const r = await apiFetch(`/api/owner/staff/members/${m.discord_id}`, { method: "DELETE" });
                                    if (!r.ok) { setError(r.error || "Failed to remove member."); return; }
                                    const ov = await apiFetch<NonNullable<typeof staffData>>("/api/owner/staff/overview");
                                    if (ov.ok && ov.data) setStaffData(ov.data);
                                  }}
                                  className="px-2.5 py-1 rounded-lg border border-rose-200 text-rose-600 text-xs font-medium hover:bg-rose-50"
                                >
                                  Remove
                                </button>
                              </div>
                            )}
                          </div>
                        ))}
                      </div>
                      <div className="space-y-2">
                        <h3 className="text-sm font-semibold text-[#172033]">Invitations ({staffData?.invitations?.length ?? 0})</h3>
                        {(staffData?.invitations || []).map((inv) => (
                          <div key={inv.id} className="flex items-center justify-between gap-3 flex-wrap p-3 rounded-xl border border-slate-200 bg-[#F8FAFC] text-xs">
                            <div>
                              <span className="font-semibold text-[#172033]">{inv.discord_id}</span> • {inv.role_name} • <span className="uppercase font-semibold">{inv.status}</span>
                            </div>
                            {inv.status === "pending" && (
                              <div className="flex items-center gap-2">
                                <button
                                  onClick={async () => {
                                    const r = await apiFetch(`/api/owner/staff/invitations/${inv.id}/accept`, { method: "POST" });
                                    if (!r.ok) { setError(r.error || "Failed."); return; }
                                    const ov = await apiFetch<NonNullable<typeof staffData>>("/api/owner/staff/overview");
                                    if (ov.ok && ov.data) setStaffData(ov.data);
                                  }}
                                  className="px-2.5 py-1 rounded-lg bg-emerald-600 text-white font-medium"
                                >
                                  Accept
                                </button>
                                <button
                                  onClick={async () => {
                                    const r = await apiFetch(`/api/owner/staff/invitations/${inv.id}/revoke`, { method: "POST" });
                                    if (!r.ok) { setError(r.error || "Failed."); return; }
                                    const ov = await apiFetch<NonNullable<typeof staffData>>("/api/owner/staff/overview");
                                    if (ov.ok && ov.data) setStaffData(ov.data);
                                  }}
                                  className="px-2.5 py-1 rounded-lg border border-rose-200 text-rose-600 font-medium"
                                >
                                  Revoke
                                </button>
                              </div>
                            )}
                          </div>
                        ))}
                      </div>
                    </div>
                  </ScrollReveal>
                </div>
              )}

              {/* OWNER POWER CONSOLE TAB */}
              {activeTab === "console" && (
                <div className="space-y-6">
                  <ScrollReveal>
                    <div className="rounded-2xl border border-[#22FF22]/25 bg-[#0B1116] p-6 space-y-4">
                      <div>
                        <h2 className="text-lg font-semibold">Owner Power Console</h2>
                        <p className="text-sm text-[#94A3B8]">Strict allowlisted administrative commands (audited, CSRF-protected, no shell/eval).</p>
                      </div>
                      <div className="flex flex-wrap gap-2">
                        {["bot status", "bot presence", "security status", "vault verify", "database health", "system diagnostics"].map((preset) => (
                          <button key={preset} onClick={() => setConsoleCmd(preset)} className="px-3 py-1.5 rounded-lg border border-[#22FF22]/30 bg-[#05070A] text-xs font-mono text-[#22FF22] hover:bg-[#22FF22]/10">
                            {preset}
                          </button>
                        ))}
                      </div>
                      <form
                        onSubmit={async (e) => {
                          e.preventDefault();
                          if (!consoleCmd.trim()) return;
                          const r = await apiFetch<{ command: string; output: string; timestamp: string }>("/api/owner/console", {
                            method: "POST",
                            body: JSON.stringify({ command: consoleCmd.trim() }),
                          });
                          setConsoleHistory((prev) => [
                            {
                              command: consoleCmd.trim(),
                              output: r.ok && r.data ? r.data.output : (r.error || "Execution failed"),
                              timestamp: r.data?.timestamp || new Date().toISOString(),
                              ok: r.ok,
                            },
                            ...prev.slice(0, 19),
                          ]);
                          setConsoleCmd("");
                        }}
                        className="flex gap-2"
                      >
                        <input
                          value={consoleCmd}
                          onChange={(e) => setConsoleCmd(e.target.value)}
                          placeholder="Enter allowlisted command (e.g. bot status)..."
                          className="flex-1 rounded-xl border border-[#22FF22]/30 bg-[#05070A] px-3 py-2.5 text-sm font-mono"
                        />
                        <button type="submit" className="px-4 py-2.5 rounded-xl bg-[#22FF22] text-[#05070A] font-semibold text-sm">Run</button>
                      </form>
                      <div className="space-y-2 max-h-80 overflow-y-auto">
                        {consoleHistory.map((item, idx) => (
                          <div key={idx} className="p-3 rounded-xl border border-[#22FF22]/20 bg-[#05070A] font-mono text-xs">
                            <div className="flex justify-between text-[#94A3B8]">
                              <span className="text-[#22FF22]">&gt; {item.command}</span>
                              <span>{new Date(item.timestamp).toLocaleTimeString()}</span>
                            </div>
                            <p className={`mt-1 ${item.ok ? "text-[#E0F7FF]" : "text-rose-400"}`}>{item.output}</p>
                          </div>
                        ))}
                      </div>
                    </div>
                  </ScrollReveal>
                </div>
              )}

              {/* EMERGENCY, VAULT & AI/MUSIC TAB */}
              {activeTab === "emergency" && (
                <div className="space-y-6">
                  <ScrollReveal>
                    <div className="rounded-2xl border border-rose-500/40 bg-[#0B1116] p-6 space-y-4">
                      <div className="flex items-center justify-between gap-3 flex-wrap">
                        <div>
                          <h2 className="text-lg font-semibold text-rose-400">Emergency Response Center</h2>
                          <p className="text-sm text-[#94A3B8]">Global emergency lockdown &amp; maintenance protection.</p>
                        </div>
                        <button
                          onClick={async () => {
                            const next = !lockdownActive;
                            if (!confirm(next ? "ACTIVATE global Emergency Lockdown?" : "Deactivate Emergency Lockdown?")) return;
                            const r = await apiFetch<{ emergency_lockdown: boolean }>("/api/owner/emergency/lockdown", {
                              method: "POST",
                              body: JSON.stringify({ enabled: next }),
                            });
                            if (!r.ok) { setError(r.error || "Lockdown failed."); return; }
                            setLockdownActive(Boolean(r.data?.emergency_lockdown));
                            setNotice(next ? "Emergency Lockdown ACTIVATED." : "Emergency Lockdown deactivated.");
                          }}
                          className={`px-4 py-2 rounded-xl text-sm font-semibold ${lockdownActive ? "bg-emerald-600 text-white" : "bg-rose-600 text-white"}`}
                        >
                          {lockdownActive ? "Deactivate Lockdown" : "Activate Emergency Lockdown"}
                        </button>
                      </div>
                    </div>
                  </ScrollReveal>

                  <ScrollReveal>
                    <div className="rounded-2xl border border-[#22FF22]/25 bg-[#0B1116] p-6 space-y-4">
                      <div className="flex items-center justify-between gap-3 flex-wrap">
                        <div>
                          <h2 className="text-lg font-semibold">Vault &amp; Recovery Center</h2>
                          <p className="text-sm text-[#94A3B8]">Encrypted SQLite backup snapshots.</p>
                        </div>
                        <div className="flex gap-2">
                          <button
                            onClick={async () => {
                              const r = await apiFetch<{ backups: typeof backupsList }>("/api/owner/backups");
                              if (r.ok && r.data) setBackupsList(r.data.backups);
                            }}
                            className="px-3 py-2 rounded-lg border border-[#22FF22]/30 text-xs font-medium"
                          >
                            Refresh Backups
                          </button>
                          <button
                            onClick={async () => {
                              const r = await apiFetch("/api/owner/backup", { method: "POST" });
                              if (!r.ok) { setError(r.error || "Backup failed."); return; }
                              setNotice("Manual encrypted backup created.");
                              const bl = await apiFetch<{ backups: typeof backupsList }>("/api/owner/backups");
                              if (bl.ok && bl.data) setBackupsList(bl.data.backups);
                            }}
                            className="px-3 py-2 rounded-lg bg-[#22FF22] text-[#05070A] text-xs font-semibold"
                          >
                            Create Backup Now
                          </button>
                        </div>
                      </div>
                      <div className="space-y-2 max-h-60 overflow-y-auto">
                        {backupsList.length === 0 ? (
                          <p className="text-xs text-[#94A3B8]">Click &quot;Refresh Backups&quot; to inspect available snapshots.</p>
                        ) : (
                          backupsList.map((b) => (
                            <div key={b.name} className="flex justify-between p-2.5 rounded-lg border border-[#22FF22]/20 bg-[#05070A] text-xs font-mono">
                              <span>{b.name}</span>
                              <span className="text-[#94A3B8]">{fmtBytes(b.size_bytes)} • {fmtDate(b.created_at)}</span>
                            </div>
                          ))
                        )}
                      </div>
                    </div>
                  </ScrollReveal>
                </div>
              )}

              {/* REPOSITORY INTELLIGENCE TAB */}
              {activeTab === "repo_intel" && (
                <div className="space-y-6">
                  <ScrollReveal>
                    <div className="rounded-2xl border border-[#22FF22]/25 bg-[#0B1116] p-6 space-y-4">
                      <div className="flex items-center justify-between gap-3 flex-wrap">
                        <div>
                          <h2 className="text-lg font-semibold">Repository Intelligence &amp; Command Discovery</h2>
                          <p className="text-sm text-[#94A3B8]">Read-only AST &amp; runtime scan of all cogs, commands, health, and prioritized recommendations.</p>
                        </div>
                        <button
                          onClick={async () => {
                            const r = await apiFetch<NonNullable<typeof repoScan>>("/api/owner/repo-intel/scan");
                            if (!r.ok || !r.data) { setError(r.error || "Scan failed."); return; }
                            setRepoScan(r.data);
                            setNotice(`Scanned ${r.data.files_scanned} files (${r.data.inventory.total_discovered} commands discovered).`);
                          }}
                          className="px-4 py-2 rounded-xl bg-[#22FF22] text-[#05070A] text-sm font-semibold"
                        >
                          Run Read-Only Scan
                        </button>
                      </div>
                      {repoScan && (
                        <>
                          <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-xs">
                            <div className="p-3.5 rounded-xl border border-[#22FF22]/20 bg-[#05070A]">
                              <span className="text-[#94A3B8]">Discovered Commands</span>
                              <p className="text-lg font-bold text-[#E0F7FF] mt-1">{repoScan.inventory.total_discovered}</p>
                              <p className="text-[#94A3B8]">H:{repoScan.inventory.hybrid} • P:{repoScan.inventory.prefix} • S:{repoScan.inventory.slash}</p>
                            </div>
                            <div className="p-3.5 rounded-xl border border-[#22FF22]/20 bg-[#05070A]">
                              <span className="text-[#94A3B8]">Runtime Registered</span>
                              <p className="text-lg font-bold text-[#22FF22] mt-1">{repoScan.inventory.registered_commands}</p>
                              <p className="text-[#94A3B8]">{repoScan.inventory.loaded_cogs} loaded cogs</p>
                            </div>
                            <div className="p-3.5 rounded-xl border border-[#22FF22]/20 bg-[#05070A]">
                              <span className="text-[#94A3B8]">Duplicates / Unloaded</span>
                              <p className="text-lg font-bold text-amber-400 mt-1">{repoScan.health.duplicates.length} / {repoScan.health.unregistered_in_runtime.length}</p>
                            </div>
                            <div className="p-3.5 rounded-xl border border-[#22FF22]/20 bg-[#05070A]">
                              <span className="text-[#94A3B8]">Missing Descriptions</span>
                              <p className="text-lg font-bold text-[#E0F7FF] mt-1">{repoScan.health.missing_descriptions.length}</p>
                            </div>
                          </div>
                          <div className="space-y-3">
                            <h3 className="text-sm font-semibold text-[#E0F7FF]">Recommended New Commands</h3>
                            {repoScan.recommendations.map((rec) => (
                              <div key={rec.name} className="p-4 rounded-xl border border-[#22FF22]/20 bg-[#05070A] space-y-2 text-xs">
                                <div className="flex items-center justify-between gap-2 flex-wrap">
                                  <div className="flex items-center gap-2">
                                    <span className="px-2 py-0.5 rounded bg-[#D946EF]/20 text-[#FCE7FF] font-bold">{rec.priority}</span>
                                    <span className="font-mono font-bold text-sm text-[#22FF22]">{rec.slash_syntax}</span>
                                    <span className="text-[#94A3B8]">({rec.category} • {rec.complexity})</span>
                                  </div>
                                  <span className="uppercase font-semibold text-[#94A3B8]">{rec.decision}</span>
                                </div>
                                <p className="text-[#E0F7FF]">{rec.purpose}</p>
                                <p className="text-[#94A3B8]">Reason: {rec.reason} | Perms: {rec.permissions}</p>
                                <div className="flex flex-wrap gap-2 pt-1">
                                  {(["approved", "saved", "rejected"] as const).map((dec) => (
                                    <button
                                      key={dec}
                                      onClick={async () => {
                                        const r = await apiFetch("/api/owner/repo-intel/decisions", { method: "POST", body: JSON.stringify({ name: rec.name, decision: dec }) });
                                        if (r.ok) {
                                          setRepoScan({ ...repoScan, recommendations: repoScan.recommendations.map((x) => x.name === rec.name ? { ...x, decision: dec } : x) });
                                        }
                                      }}
                                      className="px-2.5 py-1 rounded border border-[#22FF22]/30 hover:bg-[#22FF22]/10 capitalize"
                                    >
                                      {dec}
                                    </button>
                                  ))}
                                  <button
                                    onClick={() => { navigator.clipboard?.writeText(rec.prompt); setNotice(`Copied OpenCode prompt for /${rec.name}`); }}
                                    className="px-2.5 py-1 rounded border border-[#D946EF]/40 text-[#FCE7FF] hover:bg-[#D946EF]/10"
                                  >
                                    Copy OpenCode Prompt
                                  </button>
                                </div>
                              </div>
                            ))}
                          </div>
                        </>
                      )}
                    </div>
                  </ScrollReveal>
                </div>
              )}

              {/* ANALYTICS TAB */}
              {activeTab === "analytics" && (
                <div className="space-y-6">
                  <ScrollReveal>
                    <h2 className="text-xl font-semibold">Command Analytics</h2>
                    <div className="rounded-2xl border border-slate-200 bg-white overflow-hidden">
                      <table className="w-full">
                        <thead className="bg-[#F8F9FC] border-b border-slate-200">
                          <tr className="text-left text-sm font-semibold text-[#5B6475]">
                            <th className="p-4">Command</th>
                            <th className="p-4 text-right">Usage</th>
                            <th className="p-4 text-right">Errors</th>
                            <th className="p-4 text-right">Avg Latency</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-200">
                          {commandStats.length === 0 ? (
                            <tr><td className="p-4 text-center text-[#5B6475]" colSpan={4}>No command data available</td></tr>
                          ) : (
                            commandStats.slice(0, 20).map((cmd) => (
                              <tr key={cmd.command} className="hover:bg-[#F8F9FC]">
                                <td className="p-4 font-mono text-sm text-[#172033]">{cmd.command}</td>
                                <td className="p-4 text-right text-sm">{fmtNumber(cmd.count)}</td>
                                <td className="p-4 text-right text-sm text-rose-600">{cmd.errors}</td>
                                <td className="p-4 text-right text-sm">{cmd.avg_latency_ms.toFixed(1)}ms</td>
                              </tr>
                            ))
                          )}
                        </tbody>
                      </table>
                    </div>
                  </ScrollReveal>

                  <ScrollReveal>
                    <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                      <div className="rounded-2xl border border-slate-200 bg-white p-6">
                        <h3 className="text-lg font-semibold mb-4">Top Guilds by Members</h3>
                        <div className="space-y-3">
                          {guilds.slice(0, 10).map((g) => (
                            <div key={g.id} className="flex items-center justify-between gap-4 p-3 rounded-xl bg-[#F8FAFC]">
                              <div className="flex items-center gap-3 min-w-0">
                                {g.icon ? <img src={`https://cdn.discordapp.com/icons/${g.id}/${g.icon}.png`} alt="" className="w-8 h-8 rounded" /> : <div className="w-8 h-8 rounded bg-violet-100 flex items-center justify-center"><Server className="w-4 h-4 text-violet-600" /></div>}
                                <div className="min-w-0"><p className="font-medium text-[#172033] truncate">{g.name}</p><p className="text-xs text-[#5B6475]">{g.id}</p></div>
                              </div>
                              <span className="text-sm font-semibold text-[#5B6475] whitespace-nowrap">{fmtNumber(g.member_count)} members</span>
                            </div>
                          ))}
                        </div>
                      </div>
                      <div className="rounded-2xl border border-slate-200 bg-white p-6">
                        <h3 className="text-lg font-semibold mb-4">System Overview</h3>
                        <div className="space-y-3">
                          <MetricRow label="Total Guilds" value={fmtNumber(status?.bot.guild_count ?? 0)} />
                          <MetricRow label="Total Members" value={fmtNumber(guilds.reduce((sum, g) => sum + g.member_count, 0))} />
                          <MetricRow label="Commands Today" value={fmtNumber(status?.bot.commands_today ?? 0)} />
                          <MetricRow label="Errors Today" value={fmtNumber(status?.bot.errors_today ?? 0)} />
                          <MetricRow label="Avg Latency" value={`${status?.bot.latency_ms ?? 0}ms`} />
                          <MetricRow label="Uptime" value={status ? fmtUptime(status.bot.uptime_seconds) : "—"} />
                        </div>
                      </div>
                    </div>
                  </ScrollReveal>
                </div>
              )}

              {/* HEALTH TAB */}
              {activeTab === "health" && (
                <div className="space-y-6">
                  <ScrollReveal>
                    <div className="flex items-center justify-between gap-4 mb-4">
                      <div>
                        <h2 className="text-xl font-semibold">System Health</h2>
                        <p className="text-sm text-[#5B6475] mt-1">Real-time system metrics and resource utilization.</p>
                      </div>
                      <button onClick={loadHealth} disabled={healthLoading} className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl border border-slate-200 bg-white text-sm font-medium hover:border-violet-300 hover:bg-[#F8F9FC] transition-colors disabled:opacity-50"><RefreshCw className="w-4 h-4" /> Refresh</button>
                    </div>
                  </ScrollReveal>

                  {health && (
                    <>
                      <ScrollReveal>
                        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                          <HealthCard icon={<Cpu className="w-5 h-5 text-orange-600" />} label="CPU Usage" value={`${health.cpu_usage.toFixed(1)}%`} status={health.cpu_usage > 80 ? "warning" : health.cpu_usage > 50 ? "caution" : "healthy"} />
                          <HealthCard icon={<MemoryStick className="w-5 h-5 text-blue-600" />} label="Memory Usage" value={`${health.memory_usage.toFixed(1)}%`} status={health.memory_usage > 85 ? "warning" : health.memory_usage > 60 ? "caution" : "healthy"} />
                          <HealthCard icon={<HardDrive className="w-5 h-5 text-green-600" />} label="Disk Usage" value={`${health.disk_usage.toFixed(1)}%`} status={health.disk_usage > 90 ? "warning" : health.disk_usage > 70 ? "caution" : "healthy"} />
                          <HealthCard icon={<Zap className="w-5 h-5 text-purple-600" />} label="Event Loop Lag" value={`${health.event_loop_lag.toFixed(1)}ms`} status={health.event_loop_lag > 100 ? "warning" : health.event_loop_lag > 50 ? "caution" : "healthy"} />
                        </div>
                      </ScrollReveal>

                      <ScrollReveal>
                        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                          <div className="rounded-2xl border border-slate-200 bg-white p-6">
                            <h3 className="text-lg font-semibold mb-4 flex items-center gap-2"><Database className="w-5 h-5 text-violet-600" /> Database</h3>
                            <div className="space-y-3">
                              <MetricRow label="Database Size" value={fmtBytes(health.db_size_mb * 1024 * 1024)} />
                              <MetricRow label="WAL Size" value={fmtBytes(health.wal_size_mb * 1024 * 1024)} />
                              <MetricRow label="Last Backup" value={health.backup_status.last_backup ? fmtDate(health.backup_status.last_backup) : "Never"} />
                              <MetricRow label="Backup Count" value={String(health.backup_status.backup_count)} />
                              <MetricRow label="Backup Health" value={health.backup_status.healthy ? "Healthy" : "Needs Attention"} status={health.backup_status.healthy ? "healthy" : "warning"} />
                            </div>
                          </div>
                          <div className="rounded-2xl border border-slate-200 bg-white p-6">
                            <h3 className="text-lg font-semibold mb-4 flex items-center gap-2"><Shield className="w-5 h-5 text-blue-600" /> Rate Limits & Errors</h3>
                            <div className="space-y-3">
                              <MetricRow label="Active Rate Limits" value={String(health.rate_limits.active)} />
                              <MetricRow label="Blocked Today" value={fmtNumber(health.rate_limits.blocked_today)} />
                              <MetricRow label="Errors (Last Hour)" value={String(health.errors_last_hour)} status={health.errors_last_hour > 10 ? "warning" : "healthy"} />
                            </div>
                          </div>
                        </div>
                      </ScrollReveal>

                      <ScrollReveal>
                        <div className="rounded-2xl border border-slate-200 bg-white p-6">
                          <div className="flex items-center justify-between gap-4 mb-4">
                            <h3 className="text-lg font-semibold flex items-center gap-2"><Wrench className="w-5 h-5 text-orange-600" /> Maintenance Actions</h3>
                            <div className="flex gap-3">
                              <button onClick={triggerBackup} className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl border border-slate-200 bg-white text-sm font-medium hover:border-violet-300 hover:bg-[#F8F9FC] transition-colors"><Database className="w-4 h-4" /> Trigger Backup</button>
                              <button onClick={restartBot} className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl border border-rose-200 bg-rose-50 text-sm font-medium hover:border-rose-300 hover:bg-rose-100 transition-colors text-rose-700"><RefreshCw className="w-4 h-4" /> Restart Bot</button>
                            </div>
                          </div>
                          <p className="text-sm text-[#5B6475]">Use these actions with caution. Restarting will disconnect all voice connections.</p>
                        </div>
                      </ScrollReveal>
                    </>
                  )}
                </div>
              )}

              {/* AUDIT LOG TAB */}
              {activeTab === "audit" && (
                <div className="space-y-6">
                  <ScrollReveal>
                    <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 mb-4">
                      <div>
                        <h2 className="text-xl font-semibold">Audit Log</h2>
                        <p className="text-sm text-[#5B6475] mt-1">Track all owner dashboard actions.</p>
                      </div>
                      <div className="flex flex-wrap gap-3">
                        <input value={auditFilters.actor} onChange={(e) => setAuditFilters({...auditFilters, actor: e.target.value})} placeholder="Filter by actor ID" className="px-3 py-2 rounded-xl border border-slate-200 bg-white text-sm w-48" />
                        <input value={auditFilters.action} onChange={(e) => setAuditFilters({...auditFilters, action: e.target.value})} placeholder="Filter by action" className="px-3 py-2 rounded-xl border border-slate-200 bg-white text-sm w-48" />
                        <select value={auditFilters.limit} onChange={(e) => setAuditFilters({...auditFilters, limit: parseInt(e.target.value)})} className="px-3 py-2 rounded-xl border border-slate-200 bg-white text-sm">
                          <option value="25">25</option><option value="50">50</option><option value="100">100</option><option value="200">200</option>
                        </select>
                        <button onClick={loadAudit} disabled={auditLoading} className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl border border-slate-200 bg-white text-sm font-medium hover:border-violet-300 hover:bg-[#F8F9FC] transition-colors disabled:opacity-50"><RefreshCw className="w-4 h-4" /> Refresh</button>
                      </div>
                    </div>
                  </ScrollReveal>

                  <ScrollReveal>
                    {auditLoading ? (
                      <div className="rounded-2xl border border-slate-200 bg-white overflow-hidden">
                        <table className="w-full">
                          <thead className="bg-[#F8F9FC] border-b border-slate-200">
                            <tr className="text-left text-sm font-semibold text-[#5B6475]">
                              <th className="p-4">Time</th>
                              <th className="p-4">Actor</th>
                              <th className="p-4">Action</th>
                              <th className="p-4">Target</th>
                              <th className="p-4">Outcome</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-slate-200">
                            {[1,2,3,4,5].map(i => <AuditRowSkeleton key={i} />)}
                          </tbody>
                        </table>
                      </div>
                    ) : auditLogs.length === 0 ? (
                      <div className="rounded-2xl border border-slate-200 bg-white p-12 text-center">
                        <List className="w-12 h-12 mx-auto text-slate-300 mb-4" />
                        <h3 className="text-lg font-semibold text-[#172033]">No Audit Logs</h3>
                        <p className="text-sm text-[#5B6475] mt-2">No audit entries match your filters.</p>
                      </div>
                    ) : (
                      <div className="rounded-2xl border border-slate-200 bg-white overflow-hidden">
                        <table className="w-full">
                          <thead className="bg-[#F8F9FC] border-b border-slate-200">
                            <tr className="text-left text-sm font-semibold text-[#5B6475]">
                              <th className="p-4">Time</th>
                              <th className="p-4">Actor</th>
                              <th className="p-4">Action</th>
                              <th className="p-4">Target</th>
                              <th className="p-4">Outcome</th>
                              <th className="p-4">Details</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-slate-200">
                            {auditLogs.map((log) => (
                              <tr key={log.id} className="hover:bg-[#F8F9FC]">
                                <td className="p-4 text-sm font-mono text-[#5B6475]">{fmtDate(log.created_at)}</td>
                                <td className="p-4 text-sm font-mono text-[#172033]">{log.actor_discord_id}</td>
                                <td className="p-4 text-sm font-medium text-[#172033]">{log.action}</td>
                                <td className="p-4 text-sm text-[#5B6475]">{log.target_type ? `${log.target_type}:${log.target_id}` : "—"}</td>
                                <td className="p-4">
                                  <span className={`inline-flex items-center px-2 py-1 rounded-full text-xs font-medium ${log.outcome === "success" ? "bg-emerald-100 text-emerald-700" : log.outcome === "failure" ? "bg-rose-100 text-rose-700" : "bg-slate-100 text-slate-700"}`}>
                                    {log.outcome}
                                  </span>
                                </td>
                                <td className="p-4">
                                  <button onClick={() => alert(JSON.stringify(JSON.parse(log.metadata_json), null, 2))} className="text-xs text-violet-600 hover:underline font-mono">View JSON</button>
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </ScrollReveal>
                </div>
              )}

              {/* CONFIG TAB */}
              {activeTab === "config" && (
                <div className="space-y-6">
                  <ScrollReveal>
                    <h2 className="text-xl font-semibold">Bot Configuration</h2>
                    <div className="rounded-2xl border border-slate-200 bg-white p-6 space-y-6">
                      <div>
                        <h3 className="text-lg font-semibold mb-4 flex items-center gap-2"><GitBranch className="w-5 h-5 text-violet-600" /> Environment Status</h3>
                        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
                          {ENV_KEYS.map(({key, label, required}) => (
                            <ConfigRow key={key} label={label} value={process.env[key] ? "✓ Configured" : "✗ Missing"} status={process.env[key] ? "healthy" : required ? "warning" : "neutral"} />
                          ))}
                        </div>
                      </div>
                      <div className="border-t border-slate-200 pt-6">
                        <h3 className="text-lg font-semibold mb-4 flex items-center gap-2"><Shield className="w-5 h-5 text-blue-600" /> Security Settings</h3>
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                          <ConfigRow label="Owner IDs" value={BOT_OWNER_ID || "Not set"} status="healthy" />
                          <ConfigRow label="Session Secret" value={process.env.SESSION_SECRET_KEY ? "✓ Configured" : "✗ Missing"} status={process.env.SESSION_SECRET_KEY ? "healthy" : "warning"} />
                          <ConfigRow label="Vault Key" value={process.env.VAULT_ENCRYPTION_KEY ? "✓ Configured" : "✗ Missing"} status={process.env.VAULT_ENCRYPTION_KEY ? "healthy" : "warning"} />
                          <ConfigRow label="Gemini API" value={process.env.GEMINI_API_KEY ? "✓ Configured" : "✗ Missing"} status={process.env.GEMINI_API_KEY ? "healthy" : "neutral"} />
                          <ConfigRow label="Groq API" value={process.env.GROQ_API_KEY ? "✓ Configured" : "✗ Missing"} status={process.env.GROQ_API_KEY ? "healthy" : "neutral"} />
                          <ConfigRow label="Discord Client Secret" value={process.env.DISCORD_CLIENT_SECRET ? "✓ Configured" : "✗ Missing"} status={process.env.DISCORD_CLIENT_SECRET ? "healthy" : "warning"} />
                        </div>
                      </div>
                      <div className="border-t border-slate-200 pt-6">
                        <h3 className="text-lg font-semibold mb-4 flex items-center gap-2"><ExternalLink className="w-5 h-5 text-orange-600" /> External Services</h3>
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                          <ConfigRow label="Discord Redirect URI" value={process.env.DASHBOARD_REDIRECT_URI || "Not set"} status={process.env.DASHBOARD_REDIRECT_URI ? "healthy" : "warning"} />
                          <ConfigRow label="Frontend URL" value={process.env.DASHBOARD_FRONTEND_URL || "Not set"} status={process.env.DASHBOARD_FRONTEND_URL ? "healthy" : "warning"} />
                          <ConfigRow label="API Base URL" value={process.env.NEXT_PUBLIC_API_URL || "Not set"} status={process.env.NEXT_PUBLIC_API_URL ? "healthy" : "neutral"} />
                          <ConfigRow label="Site URL" value={process.env.NEXT_PUBLIC_SITE_URL || "Not set"} status={process.env.NEXT_PUBLIC_SITE_URL ? "healthy" : "neutral"} />
                        </div>
                      </div>
                    </div>
                  </ScrollReveal>
                </div>
              )}
            </motion.div>
          </>
        )}

        <div className="text-xs text-[#5B6475] p-4 text-center border-t border-slate-200">
          <p>KROVEX Owner Command Center • <Link href="/dashboard" className="text-[#4F46E5] hover:underline">Server Dashboard</Link> • <Link href="/support" className="text-[#4F46E5] hover:underline">Support</Link> • <Link href="/docs" className="text-[#4F46E5] hover:underline">Documentation</Link></p>
        </div>
      </main>
    </div>
  );
}

// Helper Components
function StatCard({ icon, label, value, trend, trendLabel }: { icon: React.ReactNode; label: string; value: string; trend: "up" | "down" | "neutral"; trendLabel: string }) {
  const trendColors = { up: "text-emerald-600 bg-emerald-50", down: "text-rose-600 bg-rose-50", neutral: "text-slate-600 bg-slate-50" };
  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-5">
      <div className="flex items-center justify-between">
        <div className="p-2 rounded-xl bg-violet-100">{icon}</div>
        <span className={`inline-flex items-center px-2 py-1 rounded-full text-xs font-medium ${trendColors[trend]}`}>{trendLabel}</span>
      </div>
      <p className="mt-3 text-2xl font-bold text-[#172033]">{value}</p>
      <p className="mt-1 text-[11px] font-semibold uppercase tracking-wider text-[#64748B]">{label}</p>
    </div>
  );
}

function StatCardSkeleton() {
  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-5 animate-pulse">
      <div className="h-5 w-10 bg-slate-200 rounded mb-3" />
      <div className="h-8 w-20 bg-slate-200 rounded mb-2" />
      <div className="h-3 w-16 bg-slate-200 rounded" />
    </div>
  );
}

function HealthCard({ icon, label, value, status }: { icon: React.ReactNode; label: string; value: string; status: "healthy" | "caution" | "warning" }) {
  const statusColors = { healthy: "text-emerald-600 bg-emerald-50", caution: "text-amber-600 bg-amber-50", warning: "text-rose-600 bg-rose-50" };
  const statusLabels = { healthy: "Healthy", caution: "Caution", warning: "Warning" };
  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-5">
      <div className="flex items-center justify-between">
        <div className="p-2 rounded-xl bg-blue-100">{icon}</div>
        <span className={`inline-flex items-center px-2 py-1 rounded-full text-xs font-medium ${statusColors[status]}`}>{statusLabels[status]}</span>
      </div>
      <p className="mt-3 text-2xl font-bold text-[#172033]">{value}</p>
      <p className="mt-1 text-[11px] font-semibold uppercase tracking-wider text-[#64748B]">{label}</p>
    </div>
  );
}

function MetricRow({ label, value, status = "neutral" }: { label: string; value: string; status?: "healthy" | "caution" | "warning" | "neutral" }) {
  const statusColors = { healthy: "text-emerald-600", caution: "text-amber-600", warning: "text-rose-600", neutral: "text-[#172033]" };
  return (
    <div className="flex items-center justify-between py-2 border-b border-slate-100 last:border-0">
      <span className="text-sm text-[#5B6475]">{label}</span>
      <span className={`text-sm font-semibold ${statusColors[status]}`}>{value}</span>
    </div>
  );
}

function ConfigRow({ label, value, status }: { label: string; value: string; status: "healthy" | "caution" | "warning" | "neutral" }) {
  const statusColors = { healthy: "text-emerald-600 bg-emerald-50", caution: "text-amber-600 bg-amber-50", warning: "text-rose-600 bg-rose-50", neutral: "text-slate-600 bg-slate-50" };
  const statusLabels = { healthy: "Configured", caution: "Optional", warning: "Missing", neutral: "Not Set" };
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4">
      <p className="text-sm font-medium text-[#172033]">{label}</p>
      <p className="mt-1 text-sm font-mono text-[#5B6475]">{value}</p>
      <span className={`mt-2 inline-flex items-center px-2 py-1 rounded-full text-xs font-medium ${statusColors[status]}`}>{statusLabels[status]}</span>
    </div>
  );
}

function GuildCard({ guild, onLeave }: { guild: GuildInfo; onLeave: () => void }) {
  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-5 hover:border-violet-200 transition-colors">
      <div className="flex items-start gap-4">
        <div className="w-14 h-14 rounded-xl bg-violet-100 flex items-center justify-center flex-shrink-0">
          {guild.icon ? (
            <img src={`https://cdn.discordapp.com/icons/${guild.id}/${guild.icon}.png`} alt="" className="w-full h-full rounded-xl object-cover" />
          ) : (
            <Server className="w-7 h-7 text-violet-600" />
          )}
        </div>
        <div className="flex-1 min-w-0">
          <p className="font-semibold text-[#172033] truncate">{guild.name}</p>
          <p className="text-xs text-[#5B6475] font-mono mt-1">{guild.id}</p>
          <div className="flex flex-wrap gap-3 mt-3 text-[11px] text-[#64748B]">
            <span className="inline-flex items-center gap-1"><Users className="w-3 h-3" /> {guild.member_count.toLocaleString()} members</span>
            <span className="inline-flex items-center gap-1"><Shield className="w-3 h-3" /> Level {guild.security_level ?? "N/A"}</span>
            <span className={`inline-flex items-center gap-1 ${guild.bot_present ? "text-emerald-600" : "text-rose-600"}`}><Activity className="w-3 h-3" /> {guild.bot_present ? "Bot Present" : "Bot Missing"}</span>
          </div>
        </div>
        <button onClick={onLeave} className="px-3 py-1.5 rounded-lg border border-rose-200 bg-rose-50 text-rose-700 text-xs font-medium hover:bg-rose-100 transition-colors flex-shrink-0">Leave</button>
      </div>
    </div>
  );
}

function GuildCardSkeleton() {
  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-5 animate-pulse">
      <div className="flex items-start gap-4">
        <div className="w-14 h-14 rounded-xl bg-slate-200" />
        <div className="flex-1">
          <div className="h-5 w-40 bg-slate-200 rounded mb-2" />
          <div className="h-4 w-24 bg-slate-200 rounded mb-3" />
          <div className="flex gap-3"><div className="h-3 w-20 bg-slate-200 rounded" /><div className="h-3 w-20 bg-slate-200 rounded" /><div className="h-3 w-24 bg-slate-200 rounded" /></div>
        </div>
      </div>
    </div>
  );
}

function AuditRowSkeleton() {
  return (
    <tr className="animate-pulse">
      <td className="p-4"><div className="h-4 w-28 bg-slate-200 rounded" /></td>
      <td className="p-4"><div className="h-4 w-24 bg-slate-200 rounded" /></td>
      <td className="p-4"><div className="h-4 w-32 bg-slate-200 rounded" /></td>
      <td className="p-4"><div className="h-4 w-20 bg-slate-200 rounded" /></td>
      <td className="p-4"><div className="h-4 w-16 bg-slate-200 rounded" /></td>
      <td className="p-4"><div className="h-4 w-16 bg-slate-200 rounded" /></td>
    </tr>
  );
}

const PRESETS = [
  { name: "Protecting Servers", type: "playing", status: "online", url: "" },
  { name: "Monitoring Security", type: "watching", status: "online", url: "" },
  { name: "Listening for Threats", type: "listening", status: "online", url: "" },
  { name: "Maintenance Mode", type: "competing", status: "dnd", url: "" },
  { name: "Streaming Security Tips", type: "streaming", status: "online", url: "https://twitch.tv/krovex" },
  { name: "Standby", type: "playing", status: "idle", url: "" },
];

const ENV_KEYS = [
  { key: "DISCORD_CLIENT_ID", label: "Discord Client ID", required: true },
  { key: "DISCORD_CLIENT_SECRET", label: "Discord Client Secret", required: true },
  { key: "BOT_OWNER_ID", label: "Bot Owner ID(s)", required: true },
  { key: "SESSION_SECRET_KEY", label: "Session Secret", required: true },
  { key: "VAULT_ENCRYPTION_KEY", label: "Vault Encryption Key", required: false },
  { key: "GEMINI_API_KEY", label: "Gemini API Key", required: false },
  { key: "GROQ_API_KEY", label: "Groq API Key", required: false },
  { key: "DASHBOARD_REDIRECT_URI", label: "Dashboard Redirect URI", required: true },
  { key: "DASHBOARD_FRONTEND_URL", label: "Frontend URL", required: true },
  { key: "NEXT_PUBLIC_API_URL", label: "API Base URL", required: true },
  { key: "NEXT_PUBLIC_SITE_URL", label: "Site URL", required: false },
  { key: "NEXT_PUBLIC_DISCORD_CLIENT_ID", label: "Public Discord Client ID", required: true },
  { key: "NEXT_PUBLIC_BOT_OWNER_ID", label: "Public Bot Owner ID", required: true },
  { key: "SPOTIFY_CLIENT_ID", label: "Spotify Client ID", required: false },
  { key: "SPOTIFY_CLIENT_SECRET", label: "Spotify Client Secret", required: false },
  { key: "YOUTUBE_API_KEY", label: "YouTube API Key", required: false },
];