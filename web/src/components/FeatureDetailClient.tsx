"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { motion } from "framer-motion";
import {
  ArrowLeft,
  ArrowRight,
  Check,
  CheckCircle2,
  Copy,
  Lock,
  LogIn,
  Power,
  Save,
  ShieldAlert,
  Sliders,
  Terminal,
  Plus,
  Trash2,
} from "lucide-react";
import {
  API_BASE,
  AuthUser,
  GuildSummary,
  SecurityDashboardData,
  apiFetch,
} from "@/lib/api";
import { FEATURES_DATA, type FeatureSpec } from "@/lib/featuresData";

const PUNISHMENT_LEVELS = [
  { lvl: 0, label: "Level 0 — Monitor Only (Log event, no punishment)" },
  { lvl: 1, label: "Level 1 — Alert Moderators (Send alert embed)" },
  { lvl: 2, label: "Level 2 — Safe Containment (Timeout instead of ban/kick)" },
  { lvl: 3, label: "Level 3 — Configured Punishment (Quarantine / Kick / Ban)" },
  { lvl: 4, label: "Level 4 — Emergency Lockdown (Contain + Lock channels)" },
];

export function FeatureDetailClient({ feature }: { feature: FeatureSpec }) {
  const apiBase = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
  const loginUrl = `${apiBase}/api/auth/login`;
  const [user, setUser] = useState<AuthUser | null>(null);
  const [ownedGuilds, setOwnedGuilds] = useState<GuildSummary[]>([]);
  const [selectedGuildId, setSelectedGuildId] = useState<string>("");
  const [authLoading, setAuthLoading] = useState(true);

  const [guildSecurity, setGuildSecurity] = useState<SecurityDashboardData | null>(null);
  const [formSettings, setFormSettings] = useState<Record<string, any>>({
    response_level: 3,
    anti_nuke: true,
    anti_bot: true,
    anti_webhook: true,
    mass_ban_threshold: 3,
    mass_kick_threshold: 3,
    channel_del_threshold: 3,
    role_del_threshold: 3,
    time_window_seconds: 15,
    anti_raid: true,
    auto_lockdown_enabled: true,
    join_rate_max: 5,
    join_rate_seconds: 10,
    account_age_threshold_hours: 24,
    anti_phishing: true,
    anti_spam: true,
  });

  const [allowlist, setAllowlist] = useState<string[]>([]);
  const [domainInput, setDomainInput] = useState("");
  const [saving, setSaving] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errMsg, setErrMsg] = useState<string | null>(null);
  const [copiedText, setCopiedText] = useState<string | null>(null);

  useEffect(() => {
    async function loadSession() {
      setAuthLoading(true);
      const me = await apiFetch<AuthUser>("/api/auth/me");
      if (me.ok && me.data) {
        setUser(me.data);
        const gRes = await apiFetch<{ guilds: GuildSummary[] }>("/api/auth/guilds");
        if (gRes.ok && gRes.data) {
          const owned = (gRes.data.guilds || []).filter((g) => Boolean(g.owner));
          setOwnedGuilds(owned);
          if (owned.length > 0) setSelectedGuildId(owned[0].id);
        }
      }
      setAuthLoading(false);
    }
    loadSession();
  }, []);

  const loadGuildState = useCallback(async (gid: string) => {
    if (!gid) return;
    const res = await apiFetch<SecurityDashboardData>(`/api/guilds/${gid}/security`);
    if (res.ok && res.data) {
      setGuildSecurity(res.data);
      if (res.data.settings) {
        setFormSettings((prev) => ({ ...prev, ...res.data!.settings }));
      }
      setErrMsg(null);
    } else {
      setGuildSecurity(null);
    }

    if (feature.slug === "automod") {
      const al = await apiFetch<{ allowlist: string[] }>(`/api/guilds/${gid}/security/allowlist`);
      if (al.ok && al.data) setAllowlist(al.data.allowlist || []);
    }
  }, [feature.slug]);

  useEffect(() => {
    if (selectedGuildId) {
      loadGuildState(selectedGuildId);
    }
  }, [selectedGuildId, loadGuildState]);

  const isFeatureActive = Boolean(
    feature.settingKey && guildSecurity?.settings?.[feature.settingKey]
  );

  async function saveSettingsPatch(patch: Record<string, any>, message: string) {
    if (!user) { setStatusMsg("Please log in as the server owner to save live settings."); return; }
    if (!selectedGuildId) { setStatusMsg("Select a server to apply this setting."); return; }
    setSaving(true);
    setStatusMsg(null);
    setErrMsg(null);
    const res = await apiFetch(`/api/guilds/${selectedGuildId}/security/settings`, {
      method: "POST",
      headers: user?.csrf_token ? { "X-CSRF-Token": user.csrf_token } : {},
      body: JSON.stringify(patch),
    });
    setSaving(false);
    if (res.ok) {
      setStatusMsg(message);
      await loadGuildState(selectedGuildId);
    } else {
      setErrMsg(res.error || "Unable to save settings. Make sure KROVEX is in this server.");
    }
  }

  async function handleFeatureSettingsSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (feature.slug === "antinuke") {
      await saveSettingsPatch(
        {
          response_level: Number(formSettings.response_level ?? 3),
          anti_nuke: Boolean(formSettings.anti_nuke),
          anti_bot: Boolean(formSettings.anti_bot),
          anti_webhook: Boolean(formSettings.anti_webhook),
          mass_ban_threshold: Number(formSettings.mass_ban_threshold ?? 3),
          mass_kick_threshold: Number(formSettings.mass_kick_threshold ?? 3),
          channel_del_threshold: Number(formSettings.channel_del_threshold ?? 3),
          role_del_threshold: Number(formSettings.role_del_threshold ?? 3),
          time_window_seconds: Number(formSettings.time_window_seconds ?? 15),
        },
        "Anti-Nuke punishment level & thresholds saved."
      );
    } else if (feature.slug === "antiraid") {
      await saveSettingsPatch(
        {
          response_level: Number(formSettings.response_level ?? 3),
          anti_raid: Boolean(formSettings.anti_raid),
          auto_lockdown_enabled: Boolean(formSettings.auto_lockdown_enabled),
          join_rate_max: Number(formSettings.join_rate_max ?? 5),
          join_rate_seconds: Number(formSettings.join_rate_seconds ?? 10),
          account_age_threshold_hours: Number(formSettings.account_age_threshold_hours ?? 24),
        },
        "Anti-Raid thresholds & lockdown punishment saved."
      );
    } else if (feature.slug === "automod") {
      await saveSettingsPatch(
        {
          response_level: Number(formSettings.response_level ?? 3),
          anti_phishing: Boolean(formSettings.anti_phishing),
          anti_spam: Boolean(formSettings.anti_spam),
        },
        "AutoMod & Anti-Phishing settings saved."
      );
    }
  }

  async function mutateAllowlist(action: "add" | "remove", domain: string) {
    if (!selectedGuildId || !domain.trim()) return;
    const res = await apiFetch<{ allowlist: string[] }>(
      `/api/guilds/${selectedGuildId}/security/allowlist`,
      {
        method: "POST",
        headers: user?.csrf_token ? { "X-CSRF-Token": user.csrf_token } : {},
        body: JSON.stringify({ action, domain: domain.trim() }),
      }
    );
    if (res.ok && res.data) {
      setAllowlist(res.data.allowlist || []);
      setDomainInput("");
      setStatusMsg(`Domain allowlist updated.`);
    } else {
      setErrMsg(res.error || "Could not update domain allowlist.");
    }
  }

  const copyValue = (val: string) => {
    navigator.clipboard?.writeText(val);
    setCopiedText(val);
    window.setTimeout(() => setCopiedText(null), 1400);
  };

  const hasConfigurableSettings = ["antinuke", "antiraid", "automod"].includes(feature.slug);

  return (
    <div className="max-w-6xl w-full mx-auto px-6 py-10 space-y-10">
      {/* Breadcrumb & Feature Header */}
      <div>
        <Link
          href="/features"
          className="inline-flex items-center gap-1.5 text-xs text-[#5B6475] hover:text-[#172033] mb-5 transition"
        >
          <ArrowLeft className="w-3.5 h-3.5" /> Back to All Features
        </Link>

        <motion.div
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.3 }}
          className="flex flex-col md:flex-row md:items-end justify-between gap-4 border-b border-slate-200/80 pb-6"
        >
          <div className="space-y-2 max-w-2xl">
            <span className="inline-flex items-center gap-1.5 text-xs font-mono px-2.5 py-0.5 rounded-full bg-[#FFFFFF] border border-slate-200 text-[#4F46E5]">
              {feature.badge}
            </span>
            <h1 className="text-3xl sm:text-4xl font-bold text-[#172033]">{feature.name}</h1>
            <p className="text-sm sm:text-base text-[#5B6475] leading-relaxed">{feature.longDesc}</p>
          </div>

          {selectedGuildId && (
            <Link
              href={`/dashboard/${selectedGuildId}${feature.dashboardSubpath}`}
              className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl bg-[#FFFFFF] border border-slate-300 hover:border-[#4F46E5] text-xs font-semibold text-[#172033] transition shrink-0"
            >
              Open Full Module Console <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          )}
        </motion.div>
      </div>

      {/* Main 2-Column Workspace: Owner Activation + Feature Settings & Punishments */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        {/* Left 5 cols: Server Owner Activation + Highlights */}
        <div className="lg:col-span-5 space-y-6">
          <div className="rounded-xl border border-slate-200 bg-[#FFFFFF] p-6 space-y-4">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-xs font-mono uppercase text-[#4F46E5]">
                <Power className="w-4 h-4" /> Activate Feature
              </div>
              <span className="inline-flex items-center gap-1 text-[10px] font-mono px-2 py-0.5 rounded bg-[#6D5CE7]/15 border border-[#6D5CE7]/40 text-[#5144B5]">
                <Lock className="w-2.5 h-2.5" /> Server Owner Only
              </span>
            </div>

            {authLoading ? (
              <div className="text-xs text-[#5B6475] py-3">Checking Discord Server Owner session...</div>
            ) : !user ? (
              <div className="rounded-lg bg-[#FFFFFF] border border-slate-200 p-4 space-y-3">
                <p className="text-xs text-[#5B6475] leading-relaxed">
                  Sign in with Discord as the Server Owner to activate{" "}
                  <strong className="text-[#172033]">{feature.name}</strong> and configure punishments
                  for your server.
                </p>
                <a
                  href={`${API_BASE}/login`}
                  className="inline-flex items-center gap-2 px-4 py-2.5 rounded-lg bg-[#6D5CE7] hover:bg-[#5B4BD8] text-white text-xs font-semibold transition"
                >
                  <LogIn className="w-3.5 h-3.5" /> Login with Discord (Owner Only)
                </a>
              </div>
            ) : ownedGuilds.length === 0 ? (
              <div className="rounded-lg bg-[#FFFFFF] border border-slate-200 p-4 text-xs text-[#5B6475]">
                Signed in as <strong className="text-[#172033]">{user.username}</strong>, but no servers
                were found where you are the Discord Server Owner.
              </div>
            ) : (
              <div className="space-y-4">
                <div>
                  <label className="block text-xs text-[#5B6475] mb-1.5">
                    Select Owned Discord Server ({user.username})
                  </label>
                  <select
                    value={selectedGuildId}
                    onChange={(e) => setSelectedGuildId(e.target.value)}
                    className="w-full rounded-lg bg-[#FFFFFF] border border-slate-300 px-3 py-2 text-xs text-[#172033] focus:outline-none focus:border-[#4F46E5]"
                  >
                    {ownedGuilds.map((g) => (
                      <option key={g.id} value={g.id}>
                        {g.name} ({g.id})
                      </option>
                    ))}
                  </select>
                </div>

                {feature.settingKey ? (
                  <div className="rounded-lg bg-[#FFFFFF] border border-slate-200 p-4 flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <div className="text-xs font-semibold text-[#172033]">Module Status</div>
                      <div className="text-[11px] text-[#5B6475] mt-0.5">
                        {guildSecurity
                          ? isFeatureActive
                            ? "Active on this server"
                            : "Paused (click Activate to enable)"
                          : "Select a server you own to apply live changes"}
                      </div>
                    </div>
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        aria-disabled={saving}
                        onClick={() => {
                          if (saving) return;
                          if (!user) { setStatusMsg("Please log in as the server owner to save live settings."); return; }
                          if (!guildSecurity || !selectedGuildId) { setStatusMsg("Select a server you own to apply this setting."); return; }
                          saveSettingsPatch({ [feature.settingKey!]: true }, `${feature.name} activated.`);
                        }}
                        className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold transition cursor-pointer ${
                          isFeatureActive
                            ? "bg-[#22C55E]/20 border border-[#22C55E] text-[#15803D]"
                            : "bg-[#6D5CE7] hover:bg-[#5B4BD8] text-white"
                        } ${saving ? "opacity-70" : ""}`}
                      >
                        {saving ? "Working..." : isFeatureActive ? "Active" : "Activate"}
                      </button>
                      {isFeatureActive && (
                        <button
                          type="button"
                          aria-disabled={saving}
                          onClick={() => {
                            if (saving) return;
                            if (!user) { setStatusMsg("Please log in as the server owner to save live settings."); return; }
                            if (!guildSecurity || !selectedGuildId) { setStatusMsg("Select a server you own to apply this setting."); return; }
                            saveSettingsPatch({ [feature.settingKey!]: false }, `${feature.name} paused.`);
                          }}
                          className={`px-3 py-1.5 rounded-lg bg-[#F5F7FB] border border-slate-300 text-xs text-[#5B6475] hover:text-[#EF4444] cursor-pointer ${saving ? "opacity-70" : ""}`}
                        >
                          {saving ? "Working..." : "Pause"}
                        </button>
                      )}
                    </div>
                  </div>
                ) : (
                  <div className="rounded-lg bg-[#FFFFFF] border border-slate-200 p-4 flex flex-wrap items-center justify-between gap-3">
                    <div className="text-xs text-[#5B6475]">
                      Manage this module in your server&apos;s Owner Dashboard.
                    </div>
                    <Link
                      href={`/dashboard/${selectedGuildId}${feature.dashboardSubpath}`}
                      className="px-3.5 py-2 rounded-lg bg-[#6D5CE7] hover:bg-[#5B4BD8] text-white text-xs font-semibold transition"
                    >
                      Open Module →
                    </Link>
                  </div>
                )}

                {statusMsg && (
                  <div className="rounded-lg bg-[#22C55E]/10 border border-[#22C55E]/40 px-3 py-2 text-xs text-[#15803D]">
                    {statusMsg}
                  </div>
                )}
                {errMsg && (
                  <div className="rounded-lg bg-[#EF4444]/10 border border-[#EF4444]/40 px-3 py-2 text-xs text-[#EF4444]">
                    {errMsg}
                  </div>
                )}
              </div>
            )}
          </div>

          <div className="rounded-xl border border-slate-200 bg-[#FFFFFF] p-6 space-y-3">
            <h2 className="text-sm font-semibold text-[#172033]">Included Capabilities</h2>
            <ul className="space-y-2 text-xs sm:text-sm text-[#5B6475]">
              {feature.highlights.map((h) => (
                <li key={h} className="flex items-start gap-2">
                  <CheckCircle2 className="w-4 h-4 text-[#15803D] shrink-0 mt-0.5" />
                  <span>{h}</span>
                </li>
              ))}
            </ul>
          </div>
        </div>

        {/* Right 7 cols: Feature Setting Details & Punishment Policy */}
        <div className="lg:col-span-7 space-y-6">
          <div className="rounded-xl border border-slate-200 bg-[#FFFFFF] p-6 space-y-5">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-xs font-mono uppercase text-[#6D5CE7]">
                <ShieldAlert className="w-4 h-4" /> Feature Settings &amp; Punishments
              </div>
              <span className="text-[11px] text-[#5B6475]">
                Saved directly to your server&apos;s security policy
              </span>
            </div>

            {hasConfigurableSettings ? (
              <form onSubmit={handleFeatureSettingsSubmit} className="space-y-5">
                {/* Punishment / Containment Level Selector */}
                <div>
                  <label className="block text-xs font-medium text-[#172033] mb-1.5">
                    Punishment / Response Policy (Levels 0–4)
                  </label>
                  <select
                    value={Number(formSettings.response_level ?? 3)}
                    onChange={(e) =>
                      setFormSettings({ ...formSettings, response_level: Number(e.target.value) })
                    }
                    className="w-full rounded-lg bg-[#FFFFFF] border border-slate-300 px-3 py-2.5 text-xs text-[#172033] focus:outline-none focus:border-[#6D5CE7]"
                  >
                    {PUNISHMENT_LEVELS.map((p) => (
                      <option key={p.lvl} value={p.lvl}>
                        {p.label}
                      </option>
                    ))}
                  </select>
                </div>

                {/* Anti-Nuke Specific Thresholds */}
                {feature.slug === "antinuke" && (
                  <>
                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                      {[
                        { key: "anti_nuke", label: "Anti-Nuke Core" },
                        { key: "anti_bot", label: "Rogue Bot Guard" },
                        { key: "anti_webhook", label: "Webhook Guard" },
                      ].map((t) => (
                        <label
                          key={t.key}
                          className="flex items-center justify-between p-3 rounded-lg bg-[#FFFFFF] border border-slate-200 cursor-pointer text-xs text-[#172033]"
                        >
                          <span>{t.label}</span>
                          <input
                            type="checkbox"
                            checked={Boolean(formSettings[t.key])}
                            onChange={(e) =>
                              setFormSettings({ ...formSettings, [t.key]: e.target.checked })
                            }
                            className="accent-[#6D5CE7] w-4 h-4"
                          />
                        </label>
                      ))}
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
                      {[
                        { key: "mass_ban_threshold", label: "Mass Ban Limit (1–20)", min: 1, max: 20 },
                        { key: "mass_kick_threshold", label: "Mass Kick Limit (1–20)", min: 1, max: 20 },
                        { key: "channel_del_threshold", label: "Channel Delete Limit (1–20)", min: 1, max: 20 },
                        { key: "role_del_threshold", label: "Role Delete Limit (1–20)", min: 1, max: 20 },
                        { key: "time_window_seconds", label: "Window (5–120s)", min: 5, max: 120 },
                      ].map((f) => (
                        <div key={f.key}>
                          <label className="block text-[11px] text-[#5B6475] mb-1">{f.label}</label>
                          <input
                            type="number"
                            min={f.min}
                            max={f.max}
                            value={Number(formSettings[f.key] ?? f.min)}
                            onChange={(e) =>
                              setFormSettings({ ...formSettings, [f.key]: Number(e.target.value) })
                            }
                            className="w-full px-3 py-2 rounded-lg bg-[#FFFFFF] border border-slate-300 text-xs text-[#172033]"
                          />
                        </div>
                      ))}
                    </div>
                  </>
                )}

                {/* Anti-Raid Specific Thresholds */}
                {feature.slug === "antiraid" && (
                  <>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      <label className="flex items-center justify-between p-3 rounded-lg bg-[#FFFFFF] border border-slate-200 cursor-pointer text-xs text-[#172033]">
                        <span>Anti-Raid Join Detection</span>
                        <input
                          type="checkbox"
                          checked={Boolean(formSettings.anti_raid)}
                          onChange={(e) =>
                            setFormSettings({ ...formSettings, anti_raid: e.target.checked })
                          }
                          className="accent-[#6D5CE7] w-4 h-4"
                        />
                      </label>
                      <label className="flex items-center justify-between p-3 rounded-lg bg-[#FFFFFF] border border-slate-200 cursor-pointer text-xs text-[#172033]">
                        <span>Auto-Lockdown (15m auto-unlock)</span>
                        <input
                          type="checkbox"
                          checked={Boolean(formSettings.auto_lockdown_enabled)}
                          onChange={(e) =>
                            setFormSettings({
                              ...formSettings,
                              auto_lockdown_enabled: e.target.checked,
                            })
                          }
                          className="accent-[#6D5CE7] w-4 h-4"
                        />
                      </label>
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                      <div>
                        <label className="block text-[11px] text-[#5B6475] mb-1">
                          Max Joins in Burst (2–50)
                        </label>
                        <input
                          type="number"
                          min={2}
                          max={50}
                          value={Number(formSettings.join_rate_max ?? 5)}
                          onChange={(e) =>
                            setFormSettings({
                              ...formSettings,
                              join_rate_max: Number(e.target.value),
                            })
                          }
                          className="w-full px-3 py-2 rounded-lg bg-[#FFFFFF] border border-slate-300 text-xs text-[#172033]"
                        />
                      </div>
                      <div>
                        <label className="block text-[11px] text-[#5B6475] mb-1">
                          Burst Window (5–120s)
                        </label>
                        <input
                          type="number"
                          min={5}
                          max={120}
                          value={Number(formSettings.join_rate_seconds ?? 10)}
                          onChange={(e) =>
                            setFormSettings({
                              ...formSettings,
                              join_rate_seconds: Number(e.target.value),
                            })
                          }
                          className="w-full px-3 py-2 rounded-lg bg-[#FFFFFF] border border-slate-300 text-xs text-[#172033]"
                        />
                      </div>
                      <div>
                        <label className="block text-[11px] text-[#5B6475] mb-1">
                          Min Account Age (Hours)
                        </label>
                        <input
                          type="number"
                          min={1}
                          max={720}
                          value={Number(formSettings.account_age_threshold_hours ?? 24)}
                          onChange={(e) =>
                            setFormSettings({
                              ...formSettings,
                              account_age_threshold_hours: Number(e.target.value),
                            })
                          }
                          className="w-full px-3 py-2 rounded-lg bg-[#FFFFFF] border border-slate-300 text-xs text-[#172033]"
                        />
                      </div>
                    </div>
                  </>
                )}

                {/* Automod & Phishing Specific Settings */}
                {feature.slug === "automod" && (
                  <>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      <label className="flex items-center justify-between p-3 rounded-lg bg-[#FFFFFF] border border-slate-200 cursor-pointer text-xs text-[#172033]">
                        <span>Zero-Day Anti-Phishing &amp; Homoglyphs</span>
                        <input
                          type="checkbox"
                          checked={Boolean(formSettings.anti_phishing)}
                          onChange={(e) =>
                            setFormSettings({ ...formSettings, anti_phishing: e.target.checked })
                          }
                          className="accent-[#6D5CE7] w-4 h-4"
                        />
                      </label>
                      <label className="flex items-center justify-between p-3 rounded-lg bg-[#FFFFFF] border border-slate-200 cursor-pointer text-xs text-[#172033]">
                        <span>Anti-Spam &amp; Mention Flood</span>
                        <input
                          type="checkbox"
                          checked={Boolean(formSettings.anti_spam)}
                          onChange={(e) =>
                            setFormSettings({ ...formSettings, anti_spam: e.target.checked })
                          }
                          className="accent-[#6D5CE7] w-4 h-4"
                        />
                      </label>
                    </div>

                    {selectedGuildId && (
                      <div className="rounded-lg bg-[#FFFFFF] border border-slate-200 p-4 space-y-3">
                        <div className="text-xs font-medium text-[#172033]">
                          Domain Allowlist (Exempted from Link Filtering)
                        </div>
                        <div className="flex gap-2">
                          <input
                            value={domainInput}
                            onChange={(e) => setDomainInput(e.target.value)}
                            placeholder="e.g. partner-site.org"
                            className="flex-1 px-3 py-2 rounded-lg bg-[#F5F7FB] border border-slate-300 text-xs text-[#172033]"
                          />
                          <button
                            type="button"
                            onClick={() => mutateAllowlist("add", domainInput)}
                            className="inline-flex items-center gap-1 px-3 py-2 rounded-lg bg-[#6D5CE7] hover:bg-[#5B4BD8] text-xs font-semibold text-white cursor-pointer"
                          >
                            <Plus className="w-3.5 h-3.5" /> Add
                          </button>
                        </div>
                        <div className="flex flex-wrap gap-2">
                          {allowlist.map((d) => (
                            <span
                              key={d}
                              className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded bg-[#F5F7FB] border border-slate-200 text-xs font-mono text-[#172033]"
                            >
                              {d}
                              <button
                                type="button"
                                onClick={() => mutateAllowlist("remove", d)}
                                className="text-[#EF4444] hover:text-red-700 cursor-pointer"
                              >
                                <Trash2 className="w-3 h-3" />
                              </button>
                            </span>
                          ))}
                          {allowlist.length === 0 && (
                            <span className="text-[11px] text-[#5B6475]">
                              No custom allowlisted domains.
                            </span>
                          )}
                        </div>
                      </div>
                    )}
                  </>
                )}

                <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
                  <button
                    type="submit"
                    aria-disabled={saving}
                    className={`inline-flex items-center gap-2 px-5 py-2.5 rounded-lg bg-[#6D5CE7] hover:bg-[#5B4BD8] text-white text-xs font-semibold transition cursor-pointer ${saving ? "opacity-70" : ""}`}
                  >
                    <Save className="w-4 h-4" />
                    {saving ? "Saving..." : "Save Punishments & Settings"}
                  </button>
                  {!user && (
                    <a href={loginUrl} className="text-[11px] text-[#6D5CE7] underline underline-offset-2 hover:text-[#4F46E5]">
                      Login as server owner to apply live settings
                    </a>
                  )}
                </div>
              </form>
            ) : (
              <div className="rounded-lg bg-[#FFFFFF] border border-slate-200 p-4 space-y-3">
                <div className="flex items-center gap-2 text-xs font-semibold text-[#172033]">
                  <Sliders className="w-4 h-4 text-[#4F46E5]" /> Module Configuration &amp; Controls
                </div>
                <p className="text-xs text-[#5B6475] leading-relaxed">
                  Configure {feature.name} settings, logs, and module parameters inside your server&apos;s
                  Owner Dashboard or via the Discord commands below.
                </p>
                {selectedGuildId ? (
                  <Link
                    href={`/dashboard/${selectedGuildId}${feature.dashboardSubpath}`}
                    className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-[#6D5CE7] hover:bg-[#5B4BD8] text-white text-xs font-semibold transition"
                  >
                    Open {feature.name} Settings <ArrowRight className="w-3.5 h-3.5" />
                  </Link>
                ) : (
                  <a
                    href={`${API_BASE}/login`}
                    className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-[#EEF1F7] border border-slate-300 hover:border-[#4F46E5] text-[#172033] text-xs font-semibold transition"
                  >
                    <LogIn className="w-3.5 h-3.5" /> Login as Server Owner to Configure
                  </a>
                )}
              </div>
            )}
          </div>

          {/* Commands for this Feature */}
          <div className="rounded-xl border border-slate-200 bg-[#FFFFFF] p-6 space-y-3">
            <div className="flex items-center gap-2 text-xs font-mono uppercase text-[#15803D]">
              <Terminal className="w-4 h-4" /> Commands for {feature.name}
            </div>
            <div className="divide-y divide-slate-200/80 border border-slate-200 rounded-lg bg-[#F5F7FB]">
              {feature.commands.map((c) => (
                <div key={c.cmd} className="px-4 py-3 flex items-center justify-between gap-3">
                  <div className="min-w-0">
                    <code className="text-xs font-mono text-[#4F46E5]">{c.cmd}</code>
                    <p className="text-[11px] text-[#5B6475] mt-0.5">{c.desc}</p>
                  </div>
                  <button
                    type="button"
                    onClick={() => copyValue(c.cmd)}
                    className="shrink-0 inline-flex items-center gap-1 px-2.5 py-1 rounded bg-[#EEF1F7] border border-slate-300 text-[11px] text-[#172033] hover:border-[#4F46E5] transition"
                  >
                    {copiedText === c.cmd ? (
                      <>
                        <Check className="w-3 h-3 text-[#15803D]" /> Copied
                      </>
                    ) : (
                      <>
                        <Copy className="w-3 h-3" /> Copy
                      </>
                    )}
                  </button>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* Quick Switcher to Other Separate Feature Pages */}
      <div className="border-t border-slate-200/80 pt-8">
        <div className="text-xs font-mono uppercase text-[#5B6475] mb-3">
          Switch to Another Feature Page
        </div>
        <div className="flex flex-wrap gap-2">
          {FEATURES_DATA.map((f) => {
            const current = f.slug === feature.slug;
            return (
              <Link
                key={f.slug}
                href={`/features/${f.slug}`}
                className={`px-3 py-1.5 rounded-lg text-xs border transition ${
                  current
                    ? "bg-[#6D5CE7]/20 border-[#6D5CE7] text-[#172033] font-semibold"
                    : "bg-[#FFFFFF] border-slate-200 text-[#5B6475] hover:text-[#172033] hover:border-slate-300"
                }`}
              >
                {f.name}
              </Link>
            );
          })}
        </div>
      </div>
    </div>
  );
}
