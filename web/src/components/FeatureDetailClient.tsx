"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { motion } from "framer-motion";
import {
  ArrowLeft,
  ArrowRight,
  Check,
  CheckCircle2,
  Copy,
  ExternalLink,
  Lock,
  LogIn,
  Power,
  Shield,
  Terminal,
  AlertTriangle,
} from "lucide-react";
import {
  API_BASE,
  AuthUser,
  DISCORD_CLIENT_ID,
  GuildSummary,
  SecurityDashboardData,
  apiFetch,
} from "@/lib/api";
import {
  ALL_DISCORD_PERMISSIONS,
  FEATURES_DATA,
  type FeatureSpec,
} from "@/lib/featuresData";

export function FeatureDetailClient({ feature }: { feature: FeatureSpec }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [ownedGuilds, setOwnedGuilds] = useState<GuildSummary[]>([]);
  const [selectedGuildId, setSelectedGuildId] = useState<string>("");
  const [authLoading, setAuthLoading] = useState(true);

  const [guildSecurity, setGuildSecurity] = useState<SecurityDashboardData | null>(null);
  const [saving, setSaving] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errMsg, setErrMsg] = useState<string | null>(null);

  const [selectedPerms, setSelectedPerms] = useState<string[]>(() =>
    feature.permissions.map((p) => p.key)
  );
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
      setErrMsg(null);
    } else {
      setGuildSecurity(null);
    }
  }, []);

  useEffect(() => {
    if (selectedGuildId) {
      loadGuildState(selectedGuildId);
    }
  }, [selectedGuildId, loadGuildState]);

  const isFeatureActive = Boolean(
    feature.settingKey && guildSecurity?.settings?.[feature.settingKey]
  );

  async function toggleFeatureActivation(enable: boolean) {
    if (!selectedGuildId || !feature.settingKey) return;
    setSaving(true);
    setStatusMsg(null);
    setErrMsg(null);
    const res = await apiFetch(`/api/guilds/${selectedGuildId}/security/settings`, {
      method: "POST",
      headers: user?.csrf_token ? { "X-CSRF-Token": user.csrf_token } : {},
      body: JSON.stringify({ [feature.settingKey]: enable }),
    });
    setSaving(false);
    if (res.ok) {
      setStatusMsg(`${feature.name} ${enable ? "activated" : "paused"} for server ${selectedGuildId}.`);
      await loadGuildState(selectedGuildId);
    } else {
      setErrMsg(res.error || "Unable to update feature state. Make sure KROVEX is in this server.");
    }
  }

  const togglePerm = (key: string) => {
    setSelectedPerms((prev) =>
      prev.includes(key) ? prev.filter((p) => p !== key) : [...prev, key]
    );
  };

  const bitmask = useMemo(() => {
    return ALL_DISCORD_PERMISSIONS.reduce((acc, p) => {
      if (!selectedPerms.includes(p.key)) return acc;
      return acc + Math.pow(2, p.bit);
    }, 0);
  }, [selectedPerms]);

  const guildQuery = selectedGuildId ? `&guild_id=${selectedGuildId}` : "";
  const oauthInviteUrl = `https://discord.com/oauth2/authorize?client_id=${DISCORD_CLIENT_ID}&permissions=${bitmask}&scope=bot%20applications.commands${guildQuery}`;

  const copyValue = (val: string) => {
    navigator.clipboard?.writeText(val);
    setCopiedText(val);
    window.setTimeout(() => setCopiedText(null), 1400);
  };

  return (
    <div className="max-w-6xl w-full mx-auto px-6 py-10 space-y-10">
      {/* Breadcrumb & Feature Header */}
      <div>
        <Link
          href="/features"
          className="inline-flex items-center gap-1.5 text-xs text-[#94A3B8] hover:text-[#F8FAFC] mb-5 transition"
        >
          <ArrowLeft className="w-3.5 h-3.5" /> Back to All Features
        </Link>

        <motion.div
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.3 }}
          className="flex flex-col md:flex-row md:items-end justify-between gap-4 border-b border-slate-800/80 pb-6"
        >
          <div className="space-y-2 max-w-2xl">
            <span className="inline-flex items-center gap-1.5 text-xs font-mono px-2.5 py-0.5 rounded-full bg-[#101421] border border-slate-800 text-[#22D3EE]">
              {feature.badge}
            </span>
            <h1 className="text-3xl sm:text-4xl font-bold text-[#F8FAFC]">{feature.name}</h1>
            <p className="text-sm sm:text-base text-[#94A3B8] leading-relaxed">{feature.longDesc}</p>
          </div>

          <div className="flex flex-wrap gap-2 shrink-0">
            {selectedGuildId && (
              <Link
                href={`/dashboard/${selectedGuildId}${feature.dashboardSubpath}`}
                className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl bg-[#101421] border border-slate-700 hover:border-[#22D3EE] text-xs font-semibold text-[#F8FAFC] transition"
              >
                Open Module Console <ArrowRight className="w-3.5 h-3.5" />
              </Link>
            )}
          </div>
        </motion.div>
      </div>

      {/* Main 2-Column Workspace: Owner Activation + Permission Setup */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        {/* Left 6 cols: Server Owner Activation & Highlights */}
        <div className="lg:col-span-6 space-y-6">
          {/* Owner Activation Panel */}
          <div className="rounded-xl border border-slate-800 bg-[#0D111C] p-6 space-y-4">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-xs font-mono uppercase text-[#22D3EE]">
                <Power className="w-4 h-4" /> Activate Feature (Server Owner Only)
              </div>
              <span className="inline-flex items-center gap-1 text-[10px] font-mono px-2 py-0.5 rounded bg-[#8B5CF6]/15 border border-[#8B5CF6]/40 text-[#C4B5FD]">
                <Lock className="w-2.5 h-2.5" /> guild.owner === true
              </span>
            </div>

            {authLoading ? (
              <div className="text-xs text-[#94A3B8] py-3">Checking Discord Server Owner session...</div>
            ) : !user ? (
              <div className="rounded-lg bg-[#101421] border border-slate-800 p-4 space-y-3">
                <p className="text-xs text-[#94A3B8] leading-relaxed">
                  Sign in with Discord to verify you are the Server Owner, select your server, and activate{" "}
                  <strong className="text-[#F8FAFC]">{feature.name}</strong> directly from this page.
                </p>
                <a
                  href={`${API_BASE}/login`}
                  className="inline-flex items-center gap-2 px-4 py-2.5 rounded-lg bg-[#8B5CF6] hover:bg-[#7C3AED] text-white text-xs font-semibold transition"
                >
                  <LogIn className="w-3.5 h-3.5" /> Login with Discord (Owner Only)
                </a>
              </div>
            ) : ownedGuilds.length === 0 ? (
              <div className="rounded-lg bg-[#101421] border border-slate-800 p-4 text-xs text-[#94A3B8]">
                Signed in as <strong className="text-[#F8FAFC]">{user.username}</strong>, but no servers
                were found where you are the Discord Server Owner.
              </div>
            ) : (
              <div className="space-y-4">
                <div>
                  <label className="block text-xs text-[#94A3B8] mb-1.5">
                    Select Owned Discord Server ({user.username})
                  </label>
                  <select
                    value={selectedGuildId}
                    onChange={(e) => setSelectedGuildId(e.target.value)}
                    className="w-full rounded-lg bg-[#101421] border border-slate-700 px-3 py-2 text-xs text-[#F8FAFC] focus:outline-none focus:border-[#22D3EE]"
                  >
                    {ownedGuilds.map((g) => (
                      <option key={g.id} value={g.id}>
                        {g.name} ({g.id})
                      </option>
                    ))}
                  </select>
                </div>

                {feature.settingKey ? (
                  <div className="rounded-lg bg-[#101421] border border-slate-800 p-4 flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <div className="text-xs font-semibold text-[#F8FAFC]">
                        Live Feature Status
                      </div>
                      <div className="text-[11px] text-[#94A3B8] mt-0.5">
                        {guildSecurity
                          ? isFeatureActive
                            ? "Active on this server"
                            : "Currently disabled on this server"
                          : "Connect KROVEX to this server to toggle live"}
                      </div>
                    </div>
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        disabled={saving || !guildSecurity}
                        onClick={() => toggleFeatureActivation(true)}
                        className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold transition disabled:opacity-40 cursor-pointer ${
                          isFeatureActive
                            ? "bg-[#22C55E]/20 border border-[#22C55E] text-[#22C55E]"
                            : "bg-[#8B5CF6] hover:bg-[#7C3AED] text-white"
                        }`}
                      >
                        {isFeatureActive ? "Active" : "Activate"}
                      </button>
                      {isFeatureActive && (
                        <button
                          type="button"
                          disabled={saving}
                          onClick={() => toggleFeatureActivation(false)}
                          className="px-3 py-1.5 rounded-lg bg-[#080A12] border border-slate-700 text-xs text-[#94A3B8] hover:text-[#EF4444] cursor-pointer"
                        >
                          Pause
                        </button>
                      )}
                    </div>
                  </div>
                ) : (
                  <div className="rounded-lg bg-[#101421] border border-slate-800 p-4 flex flex-wrap items-center justify-between gap-3">
                    <div className="text-xs text-[#94A3B8]">
                      Authorize permissions on the right and open this module in your Owner Dashboard.
                    </div>
                    <Link
                      href={`/dashboard/${selectedGuildId}${feature.dashboardSubpath}`}
                      className="px-3.5 py-2 rounded-lg bg-[#8B5CF6] hover:bg-[#7C3AED] text-white text-xs font-semibold transition"
                    >
                      Configure in Dashboard →
                    </Link>
                  </div>
                )}

                {statusMsg && (
                  <div className="rounded-lg bg-[#22C55E]/10 border border-[#22C55E]/40 px-3 py-2 text-xs text-[#22C55E]">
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

          {/* Highlights */}
          <div className="rounded-xl border border-slate-800 bg-[#0D111C] p-6 space-y-3">
            <h2 className="text-sm font-semibold text-[#F8FAFC]">Included Capabilities</h2>
            <ul className="space-y-2 text-xs sm:text-sm text-[#94A3B8]">
              {feature.highlights.map((h) => (
                <li key={h} className="flex items-start gap-2">
                  <CheckCircle2 className="w-4 h-4 text-[#22C55E] shrink-0 mt-0.5" />
                  <span>{h}</span>
                </li>
              ))}
            </ul>
          </div>
        </div>

        {/* Right 6 cols: Set Discord Permissions for this Feature */}
        <div className="lg:col-span-6 space-y-6">
          <div className="rounded-xl border border-slate-800 bg-[#0D111C] p-6 space-y-4">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-xs font-mono uppercase text-[#8B5CF6]">
                <Shield className="w-4 h-4" /> Set Discord Permissions
              </div>
              <button
                type="button"
                onClick={() => setSelectedPerms(feature.permissions.map((p) => p.key))}
                className="text-[11px] text-[#22D3EE] hover:underline"
              >
                Reset to Recommended
              </button>
            </div>

            <div className="max-h-[290px] overflow-y-auto pr-1 space-y-1.5">
              {ALL_DISCORD_PERMISSIONS.map((perm) => {
                const checked = selectedPerms.includes(perm.key);
                const isRecommended = feature.permissions.some((fp) => fp.key === perm.key);
                const isAdmin = perm.key === "administrator";
                return (
                  <label
                    key={perm.key}
                    className={`flex items-start gap-2.5 p-2.5 rounded-lg border cursor-pointer transition ${
                      isAdmin && checked
                        ? "bg-[#EF4444]/10 border-[#EF4444]/50"
                        : checked
                          ? "bg-[#101421] border-slate-700"
                          : "bg-[#080A12] border-slate-800/70 hover:border-slate-800"
                    }`}
                  >
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() => togglePerm(perm.key)}
                      className="mt-0.5 accent-[#8B5CF6] cursor-pointer"
                    />
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-medium text-[#F8FAFC]">
                          {perm.label}{" "}
                          {isRecommended && (
                            <span className="text-[10px] font-mono text-[#22D3EE] ml-1">
                              Recommended
                            </span>
                          )}
                        </span>
                        <span className="text-[10px] font-mono text-slate-500">bit {perm.bit}</span>
                      </div>
                      <div className="text-[11px] text-[#94A3B8]">{perm.note}</div>
                    </div>
                  </label>
                );
              })}
            </div>

            <div className="rounded-lg bg-[#080A12] border border-slate-800 p-4 space-y-3">
              <div className="flex items-center justify-between text-xs">
                <span className="text-[#94A3B8]">Computed Permission Bitmask</span>
                <code className="font-mono text-[#22D3EE]">{bitmask}</code>
              </div>
              {selectedPerms.includes("administrator") && (
                <div className="flex items-center gap-1.5 text-[11px] text-[#F59E0B]">
                  <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
                  Administrator is optional — KROVEX runs securely without it.
                </div>
              )}
              <div className="flex flex-wrap gap-2">
                <a
                  href={oauthInviteUrl}
                  target="_blank"
                  rel="noreferrer"
                  className="flex-1 inline-flex items-center justify-center gap-1.5 px-4 py-2.5 rounded-lg bg-[#8B5CF6] hover:bg-[#7C3AED] text-white text-xs font-semibold transition"
                >
                  Apply Permissions in Discord <ExternalLink className="w-3.5 h-3.5" />
                </a>
                <button
                  type="button"
                  onClick={() => copyValue(oauthInviteUrl)}
                  className="inline-flex items-center gap-1 px-3 py-2.5 rounded-lg bg-[#171D2E] border border-slate-700 text-xs text-[#F8FAFC] hover:border-slate-500 transition"
                >
                  {copiedText === oauthInviteUrl ? (
                    <>
                      <Check className="w-3.5 h-3.5 text-[#22C55E]" /> Copied
                    </>
                  ) : (
                    <>
                      <Copy className="w-3.5 h-3.5" /> Copy URL
                    </>
                  )}
                </button>
              </div>
            </div>
          </div>

          {/* Commands for this Feature */}
          <div className="rounded-xl border border-slate-800 bg-[#0D111C] p-6 space-y-3">
            <div className="flex items-center gap-2 text-xs font-mono uppercase text-[#22C55E]">
              <Terminal className="w-4 h-4" /> Commands to Run in Discord
            </div>
            <div className="divide-y divide-slate-800/80 border border-slate-800 rounded-lg bg-[#080A12]">
              {feature.commands.map((c) => (
                <div key={c.cmd} className="px-4 py-3 flex items-center justify-between gap-3">
                  <div className="min-w-0">
                    <code className="text-xs font-mono text-[#22D3EE]">{c.cmd}</code>
                    <p className="text-[11px] text-[#94A3B8] mt-0.5">{c.desc}</p>
                  </div>
                  <button
                    type="button"
                    onClick={() => copyValue(c.cmd)}
                    className="shrink-0 inline-flex items-center gap-1 px-2.5 py-1 rounded bg-[#171D2E] border border-slate-700 text-[11px] text-[#F8FAFC] hover:border-[#22D3EE] transition"
                  >
                    {copiedText === c.cmd ? (
                      <>
                        <Check className="w-3 h-3 text-[#22C55E]" /> Copied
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
      <div className="border-t border-slate-800/80 pt-8">
        <div className="text-xs font-mono uppercase text-[#94A3B8] mb-3">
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
                    ? "bg-[#8B5CF6]/20 border-[#8B5CF6] text-[#F8FAFC] font-semibold"
                    : "bg-[#101421] border-slate-800 text-[#94A3B8] hover:text-[#F8FAFC] hover:border-slate-700"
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
