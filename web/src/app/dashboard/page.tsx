"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { motion } from "framer-motion";
import {
  ArrowLeft,
  ArrowRight,
  Activity,
  CheckCircle2,
  ChevronRight,
  LockKeyhole,
  LogIn,
  Loader2,
  Server,
  Shield,
  ShieldCheck,
} from "lucide-react";
import { API_BASE, INVITE_URL, AuthUser, GuildSummary, apiFetch, captureSessionTokenFromUrl, setSessionToken } from "@/lib/api";
import { KrovexEmblemReveal } from "@/components/KrovexEmblemReveal";
import { LiquidButton } from "@/components/LiquidButton";

const AUTH_ERROR_MESSAGES: Record<string, string> = {
  access_denied: "Discord sign-in was cancelled. You can try again when you're ready.",
  InvalidState: "Your sign-in session expired or was already used. Please try signing in again.",
  TokenExchangeFailed: "Discord couldn't complete sign-in. Please try again. If this keeps happening, contact support.",
  ProfileFetchFailed: "Signed in to Discord, but your profile couldn't be loaded. Please try again.",
};

export default function DashboardGuildSelectorPage() {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [guilds, setGuilds] = useState<GuildSummary[]>([]);
  const [allGuildCount, setAllGuildCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [authNotice, setAuthNotice] = useState<string | null>(null);

  const loadDashboard = useCallback(async () => {
    setLoading(true);
    setError(null);
    const me = await apiFetch<AuthUser>("/api/auth/me");
    if (!me.ok || !me.data) {
      setUser(null);
      setGuilds([]);
      setError(me.status === 0 ? "KROVEX API is unavailable. Try again shortly." : null);
      setLoading(false);
      return;
    }

    setUser(me.data);
    const result = await apiFetch<{ guilds: GuildSummary[] }>("/api/auth/guilds");
    if (!result.ok || !result.data) {
      setError(result.error || "Could not load servers you own.");
      setGuilds([]);
    } else {
      const all = result.data.guilds || [];
      setAllGuildCount(all.length);
      setGuilds(all.filter((guild) => guild.owner === true));
    }
    setLoading(false);
  }, []);

  useEffect(() => {
    captureSessionTokenFromUrl();
    try {
      const params = new URLSearchParams(window.location.search);
      const authError = params.get("auth_error");
      if (authError) {
        setAuthNotice(AUTH_ERROR_MESSAGES[authError] || "Sign-in couldn't be completed. Please try again.");
        params.delete("auth_error");
        const clean = window.location.pathname + (params.toString() ? `?${params.toString()}` : "") + window.location.hash;
        window.history.replaceState(null, "", clean);
      }
    } catch {
      /* ignore */
    }
    void loadDashboard();
    const onReady = () => { void loadDashboard(); };
    const onErr = (e: Event) => {
      const msg = (e as CustomEvent<{ message?: string }>)?.detail?.message;
      setAuthNotice(msg || "Sign-in could not be completed. Please try again.");
      setLoading(false);
    };
    window.addEventListener("krovex:session-ready", onReady);
    window.addEventListener("krovex:session-error", onErr as EventListener);
    return () => {
      window.removeEventListener("krovex:session-ready", onReady);
      window.removeEventListener("krovex:session-error", onErr as EventListener);
    };
  }, [loadDashboard]);

  return (
    <main className="relative min-h-screen overflow-hidden bg-[#F5F7FB] text-[#172033]">
      <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_12%_18%,rgba(109,92,231,0.12),transparent_36%),radial-gradient(ellipse_at_92%_82%,rgba(79,70,229,0.08),transparent_34%)]" />
      <div className="relative mx-auto flex min-h-screen max-w-7xl flex-col px-5 py-5 sm:px-8 lg:px-10">
        <header className="flex items-center justify-between">
          <Link href="/" className="inline-flex items-center gap-3">
            <KrovexEmblemReveal size={26} />
            <span>
              <span className="block text-sm font-bold tracking-wide">KROVEX</span>
              <span className="block text-[9px] font-semibold uppercase tracking-[0.18em] text-[#64748B]">
                Server control
              </span>
            </span>
          </Link>
          <Link
            href="/"
            className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white/80 px-3.5 py-2.5 text-xs font-medium text-[#5B6475] transition hover:border-violet-300 hover:text-[#172033]"
          >
            <ArrowLeft className="h-3.5 w-3.5" /> Back to site
          </Link>
        </header>

        <section className="grid flex-1 items-center gap-10 py-10 lg:grid-cols-[0.92fr_1.08fr] lg:gap-16 lg:py-14">
          <motion.div
            initial={{ opacity: 0, y: 14 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.4 }}
            className="order-2 max-w-xl lg:order-1"
          >
            <span className="inline-flex items-center gap-2 rounded-full border border-violet-200 bg-white/80 px-3 py-1.5 text-[10px] font-bold uppercase tracking-[0.16em] text-violet-700 shadow-sm">
              <ShieldCheck className="h-3.5 w-3.5" /> KROVEX OWNER WORKSPACE
            </span>
            <h1 className="mt-6 text-4xl font-bold leading-[1.08] tracking-[-0.045em] sm:text-5xl">
              The controls that keep your server
              <span className="text-[#5B4BD8]"> yours.</span>
            </h1>
            <p className="mt-5 max-w-lg text-sm leading-7 text-[#5B6475] sm:text-base">
              Configure protection, check incidents, and keep your community&apos;s
              structure in view—all from a workspace reserved for server owners.
            </p>

            <div className="mt-9 space-y-3">
              <div className="flex items-start gap-4 rounded-2xl border border-white/80 bg-white/70 p-4 shadow-sm">
                <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-violet-100 text-violet-700">
                  <Shield className="h-5 w-5" />
                </span>
                <div>
                  <h2 className="text-sm font-bold">Tune protection</h2>
                  <p className="mt-1 text-xs leading-5 text-[#64748B]">
                    Adjust response levels, thresholds, and exemptions for your server.
                  </p>
                </div>
              </div>
              <div className="flex items-start gap-4 rounded-2xl border border-white/80 bg-white/70 p-4 shadow-sm">
                <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-sky-100 text-sky-700">
                  <Activity className="h-5 w-5" />
                </span>
                <div>
                  <h2 className="text-sm font-bold">Follow incident activity</h2>
                  <p className="mt-1 text-xs leading-5 text-[#64748B]">
                    Review security incidents and staff actions with their context.
                  </p>
                </div>
              </div>
              <div className="flex items-start gap-4 rounded-2xl border border-white/80 bg-white/70 p-4 shadow-sm">
                <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-emerald-100 text-emerald-700">
                  <Server className="h-5 w-5" />
                </span>
                <div>
                  <h2 className="text-sm font-bold">Look after server integrity</h2>
                  <p className="mt-1 text-xs leading-5 text-[#64748B]">
                    Inspect saved structure snapshots and manage connected modules.
                  </p>
                </div>
              </div>
            </div>

            <div className="mt-6 flex items-start gap-3 rounded-xl border border-violet-200/80 bg-violet-50/80 p-4 text-xs leading-5 text-violet-950">
              <LockKeyhole className="mt-0.5 h-4 w-4 shrink-0 text-violet-700" />
              <p>
                Only the verified Discord server owner can change security policies.
                Admin or moderator permissions alone do not grant dashboard access.
              </p>
            </div>
          </motion.div>

          <motion.div
            initial={{ opacity: 0, y: 14 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.45, delay: 0.08 }}
            className="order-1 w-full lg:order-2"
          >
            <div className="relative">
              <div className="absolute -inset-3 rounded-[2rem] bg-gradient-to-br from-violet-200/70 via-sky-100/70 to-indigo-100/70 blur-2xl" />
              <div className="relative rounded-[1.75rem] border border-white bg-white/95 p-6 shadow-[0_24px_80px_rgba(23,32,51,0.11)] sm:p-8">
                {!user ? (
                  <div className="mx-auto max-w-md">
                    <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-[#5865F2]/10 text-[#5865F2]">
                      <LogIn className="h-5 w-5" />
                    </div>
                    <p className="mt-6 text-[10px] font-bold uppercase tracking-[0.16em] text-violet-700">
                      Owner sign-in
                    </p>
                    <h2 className="mt-2 text-2xl font-bold tracking-tight sm:text-3xl">
                      Open your server workspace.
                    </h2>
                    <p className="mt-3 text-sm leading-6 text-[#5B6475]">
                      Continue with Discord to verify ownership and load the servers
                      available to your account.
                    </p>

                    {loading && (
                      <p className="mt-5 inline-flex items-center gap-2 text-xs text-[#64748B]">
                        <Loader2 className="h-3.5 w-3.5 animate-spin text-violet-700" />
                        Checking for an existing session
                      </p>
                    )}

                    {authNotice && (
                      <div role="alert" className="mt-5 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-left text-xs leading-5 text-amber-900">
                        <p className="font-semibold">Sign-in issue</p>
                        <p className="mt-1">{authNotice}</p>
                      </div>
                    )}

                    {error && (
                      <div role="alert" className="mt-5 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-left text-xs leading-5 text-rose-800">
                        <p>{error}</p>
                        <p className="mt-2 text-rose-700/90">Tip: try a fresh tab/hard refresh. If you signed in but got sent back, your browser may have blocked the session cookie (we now use a secure fallback automatically).</p>
                      </div>
                    )}

                    <div className="mt-6">
                      <LiquidButton href={`${API_BASE}/login`} className="w-full">
                        <LogIn className="h-4 w-4" /> Continue with Discord
                        <ChevronRight className="h-4 w-4" />
                      </LiquidButton>
                    </div>

                    <p className="mt-5 text-center text-xs leading-5 text-[#64748B]">
                      Discord handles sign-in. KROVEX only uses it to confirm which
                      servers you own.
                    </p>
                    <details className="mt-4 rounded-xl border border-slate-200 bg-slate-50/80 p-3 text-left">
                      <summary className="cursor-pointer text-xs font-semibold text-[#172033]">Trouble signing in?</summary>
                      <ul className="mt-2 list-disc space-y-1 pl-4 text-[11px] leading-5 text-[#5B6475]">
                        <li>Use a fresh tab and complete Discord sign-in once.</li>
                        <li>If it loops back to login, disable strict cross-site tracking for this site or try Chrome/Edge.</li>
                        <li>Dashboard access is owner-only (server ownership required).</li>
                      </ul>
                    </details>
                  </div>
                ) : (
                  <div>
                    <div className="flex flex-col justify-between gap-4 border-b border-slate-100 pb-5 sm:flex-row sm:items-end">
                      <div>
                        <p className="text-[10px] font-bold uppercase tracking-[0.16em] text-violet-700">
                          Server selection
                        </p>
                        <h2 className="mt-2 text-2xl font-bold tracking-tight">
                          Where are we working?
                        </h2>
                        <p className="mt-2 text-sm text-[#5B6475]">
                          Choose an owned server to open its controls.
                        </p>
                      </div>
                      <div className="flex items-center gap-2">
                        <span className="inline-flex w-fit items-center gap-2 rounded-full border border-slate-200 bg-[#F8F9FC] px-3 py-1.5 text-xs text-[#5B6475]">
                          <span className="h-2 w-2 rounded-full bg-emerald-500" />
                          {user.username}
                        </span>
                        <button
                          onClick={async () => {
                            if (!window.confirm("Sign out of KROVEX dashboard?")) return;
                            const me = await apiFetch<AuthUser>("/api/auth/me");
                            const res = await apiFetch<{ success: boolean }>("/logout", {
                              method: "POST",
                              headers: me.data?.csrf_token ? { "X-CSRF-Token": me.data.csrf_token } : {},
                            });
                            setSessionToken(null);
                            setUser(null);
                            setGuilds([]);
                            setAllGuildCount(0);
                            if (!res.ok && res.status !== 401) {
                              setError("Signed out locally, but the server session could not be confirmed. If this was a shared device, sign in and sign out again.");
                            }
                          }}
                          className="text-xs font-medium text-[#5B6475] hover:text-[#172033] underline underline-offset-4"
                        >
                          Sign out
                        </button>
                      </div>
                    </div>

                    {error && (
                      <div
                        role="alert"
                        className="mt-5 flex items-center justify-between gap-4 rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800"
                      >
                        <span>{error}</span>
                        <button
                          onClick={() => void loadDashboard()}
                          className="shrink-0 font-semibold underline underline-offset-4"
                        >
                          Retry
                        </button>
                      </div>
                    )}

                    {loading ? (
                      <div className="mt-5 flex min-h-48 items-center justify-center gap-3 rounded-2xl border border-slate-200 bg-[#F8F9FC] text-sm text-[#5B6475]">
                        <Loader2 className="h-4 w-4 animate-spin text-violet-700" />
                        Loading your servers
                      </div>
                    ) : guilds.length === 0 ? (
                      <div className="mt-5 rounded-2xl border border-dashed border-slate-300 bg-[#F8F9FC] px-6 py-8 text-center">
                        <Server className="mx-auto h-8 w-8 text-violet-700" />
                        <h3 className="mt-4 font-bold">No owned servers to show</h3>
                        <p className="mx-auto mt-2 max-w-sm text-sm leading-6 text-[#5B6475]">
                          You&apos;re signed in, but no server where you are the <strong>Discord Server Owner</strong> was found.
                        </p>
                        {allGuildCount > 0 && (
                          <p className="mx-auto mt-2 max-w-sm text-xs leading-5 text-[#64748B]">We detected {allGuildCount} server{allGuildCount === 1 ? "" : "s"} on your Discord account, but you are not the owner of them (owner-only access).</p>
                        )}
                        <div className="mt-5 flex flex-wrap items-center justify-center gap-3">
                          <LiquidButton href={INVITE_URL} target="_blank" rel="noopener noreferrer" variant="secondary" size="sm">Add KROVEX to a server <ArrowRight className="h-3.5 w-3.5" /></LiquidButton>
                          <LiquidButton onClick={() => void loadDashboard()} variant="secondary" size="sm">Check again</LiquidButton>
                          <LiquidButton href="/docs" variant="ghost" size="sm" className="border border-violet-200 bg-violet-50 text-violet-800">Setup help</LiquidButton>
                        </div>
                        <details className="mx-auto mt-5 max-w-md rounded-xl border border-slate-200 bg-white p-4 text-left">
                          <summary className="cursor-pointer text-sm font-semibold text-[#172033]">Why no servers?</summary>
                          <div className="mt-3 space-y-2 text-xs leading-5 text-[#5B6475]">
                            <p><strong>Owner-only access:</strong> this dashboard is limited to the verified Discord Server Owner (admin/mod roles don&apos;t grant access).</p>
                            <p><strong>Bot not installed:</strong> invite KROVEX to the server you own, then refresh.</p>
                            <p><strong>Wrong Discord account:</strong> sign in with the account that owns the server.</p>
                            <p><strong>Just transferred ownership?</strong> refresh after Discord ownership updates.</p>
                          </div>
                        </details>
                      </div>
                    ) : (
                      <div className="mt-5 grid grid-cols-1 gap-3 sm:grid-cols-2">
                        {guilds.map((guild, index) => (
                          <motion.div
                            key={guild.id}
                            initial={{ opacity: 0, y: 8 }}
                            animate={{ opacity: 1, y: 0 }}
                            transition={{ delay: index * 0.04 }}
                          >
                            <Link
                              href={`/dashboard/${guild.id}`}
                              className="group flex min-h-28 items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-white p-4 transition hover:-translate-y-0.5 hover:border-violet-300 hover:shadow-lg hover:shadow-violet-950/5"
                            >
                              <div className="flex min-w-0 items-center gap-3">
                                <div className="flex h-11 w-11 shrink-0 items-center justify-center overflow-hidden rounded-xl bg-violet-50 text-violet-700">
                                  {guild.icon ? (
                                    // Discord guild icons may be animated GIFs, so use a plain image element.
                                    // eslint-disable-next-line @next/next/no-img-element
                                    <img
                                      src={`https://cdn.discordapp.com/icons/${guild.id}/${guild.icon}.png?size=96`}
                                      alt=""
                                      className="h-full w-full object-cover"
                                    />
                                  ) : (
                                    <Server className="h-5 w-5" />
                                  )}
                                </div>
                                <div className="min-w-0">
                                  <h3 className="truncate text-sm font-bold">{guild.name}</h3>
                                  <span className="mt-1 inline-flex items-center gap-1 text-[10px] font-medium text-emerald-700">
                                    <CheckCircle2 className="h-3 w-3" /> Owner verified
                                  </span>
                                </div>
                              </div>
                              <ChevronRight className="h-4 w-4 shrink-0 text-slate-400 transition group-hover:translate-x-1 group-hover:text-violet-700" />
                            </Link>
                          </motion.div>
                        ))}
                      </div>
                    )}

                    <div className="mt-5 flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-4 text-xs text-[#64748B]">
                      <span>Showing servers you own</span>
                      <button
                        onClick={() => void loadDashboard()}
                        className="font-semibold text-violet-700 hover:text-violet-900"
                      >
                        Refresh server list
                      </button>
                    </div>
                  </div>
                )}
              </div>
            </div>
          </motion.div>
        </section>

        <footer className="flex flex-wrap items-center justify-center gap-2 border-t border-slate-200/70 py-5 text-[11px] text-[#64748B]">
          <Shield className="h-3.5 w-3.5 text-violet-700" />
          KROVEX Server Control
          <span className="hidden sm:inline">·</span>
          Owner access only
          <span className="hidden sm:inline">·</span>
          <Link href="/docs" className="hover:text-[#172033]">
            Help &amp; documentation
          </Link>
        </footer>
      </div>
    </main>
  );
}
