"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { motion } from "framer-motion";
import {
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  ChevronRight,
  LockKeyhole,
  LogIn,
  Loader2,
  Server,
  Shield,
  ShieldCheck,
} from "lucide-react";
import { API_BASE, AuthUser, GuildSummary, apiFetch } from "@/lib/api";
import { KrovexEmblemReveal } from "@/components/KrovexEmblemReveal";

export default function DashboardGuildSelectorPage() {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [guilds, setGuilds] = useState<GuildSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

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
      setGuilds((result.data.guilds || []).filter((guild) => guild.owner === true));
    }
    setLoading(false);
  }, []);

  useEffect(() => {
    void loadDashboard();
  }, [loadDashboard]);

  return (
    <main className="relative min-h-screen overflow-hidden bg-[#080A12] text-[#F8FAFC] cyber-grid">
      <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_50%_0%,rgba(139,92,246,0.12),transparent_48%)]" />
      <div className="relative mx-auto flex min-h-screen max-w-6xl flex-col px-5 py-6 sm:px-8">
        <header className="flex items-center justify-between">
          <Link href="/" className="inline-flex items-center gap-2.5 text-sm font-semibold tracking-wide">
            <KrovexEmblemReveal size={25} />
            KROVEX
          </Link>
          <Link
            href="/"
            className="inline-flex items-center gap-2 rounded-lg border border-slate-800 bg-[#101421]/80 px-3 py-2 text-xs text-[#94A3B8] transition hover:border-slate-600 hover:text-white"
          >
            <ArrowLeft className="h-3.5 w-3.5" /> Back to site
          </Link>
        </header>

        <section className="flex flex-1 items-center justify-center py-12">
          <motion.div
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.35 }}
            className={`w-full ${user ? "max-w-4xl" : "max-w-lg"}`}
          >
            {!user ? (
              <div className="rounded-2xl border border-slate-800/90 bg-[#0D111C]/95 p-7 text-center shadow-[0_24px_100px_rgba(0,0,0,0.35)] sm:p-10">
                <div className="mx-auto mb-7 flex h-20 w-20 items-center justify-center rounded-full border border-[#8B5CF6]/30 bg-[#8B5CF6]/10 shadow-[0_0_45px_rgba(139,92,246,0.12)]">
                  <ShieldCheck className="h-9 w-9 text-[#A78BFA]" />
                </div>
                <span className="inline-flex items-center gap-2 rounded-full border border-[#8B5CF6]/25 bg-[#8B5CF6]/10 px-3 py-1 text-[10px] font-semibold uppercase tracking-[0.16em] text-[#C4B5FD]">
                  <LockKeyhole className="h-3 w-3" /> Owner-only control plane
                </span>
                <h1 className="mt-5 text-3xl font-bold tracking-tight sm:text-4xl">Welcome to KROVEX</h1>
                <p className="mx-auto mt-3 max-w-sm text-sm leading-6 text-[#94A3B8]">
                  Sign in with Discord to manage security for servers you own.
                </p>

                {error && (
                  <p role="alert" className="mt-5 rounded-lg border border-[#EF4444]/25 bg-[#EF4444]/10 px-4 py-3 text-left text-xs text-[#FCA5A5]">
                    {error}
                  </p>
                )}

                <a
                  href={`${API_BASE}/login`}
                  className="mt-7 inline-flex w-full items-center justify-center gap-2.5 rounded-xl bg-[#5865F2] px-5 py-3.5 text-sm font-semibold text-white transition hover:bg-[#4752C4] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#22D3EE]"
                >
                  <LogIn className="h-4 w-4" /> Login with Discord
                </a>

                <div className="mt-6 flex items-start justify-center gap-2 text-xs leading-5 text-[#64748B]">
                  <LockKeyhole className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#22D3EE]" />
                  <p>Access is limited to verified Discord server owners. Admins and moderators cannot change server security policies.</p>
                </div>
              </div>
            ) : (
              <div>
                <div className="mb-7 flex flex-wrap items-end justify-between gap-4">
                  <div>
                    <span className="text-xs font-semibold uppercase tracking-[0.16em] text-[#22D3EE]">Security dashboard</span>
                    <h1 className="mt-2 text-3xl font-bold tracking-tight">Select your server</h1>
                    <p className="mt-2 text-sm text-[#94A3B8]">Choose a server you own to open its security console.</p>
                  </div>
                  <span className="rounded-lg border border-slate-800 bg-[#101421] px-3 py-2 text-xs text-[#CBD5E1]">
                    Signed in as <span className="font-semibold text-white">{user.username}</span>
                  </span>
                </div>

                {error && (
                  <div role="alert" className="mb-5 flex items-center justify-between gap-4 rounded-xl border border-[#EF4444]/30 bg-[#EF4444]/10 p-4 text-sm text-[#FCA5A5]">
                    <span>{error}</span>
                    <button onClick={() => void loadDashboard()} className="shrink-0 underline underline-offset-4">Retry</button>
                  </div>
                )}

                {loading ? (
                  <div className="flex items-center justify-center gap-3 rounded-xl border border-slate-800 bg-[#0D111C] py-16 text-sm text-[#94A3B8]">
                    <Loader2 className="h-4 w-4 animate-spin text-[#22D3EE]" /> Loading owned servers
                  </div>
                ) : guilds.length === 0 ? (
                  <div className="rounded-xl border border-slate-800 bg-[#0D111C] px-6 py-12 text-center">
                    <Server className="mx-auto h-8 w-8 text-[#64748B]" />
                    <h2 className="mt-4 font-semibold">No owned servers found</h2>
                    <p className="mx-auto mt-2 max-w-md text-sm leading-6 text-[#94A3B8]">
                      This Discord account does not own a server available to KROVEX. Server administrators and moderators are not eligible for this dashboard.
                    </p>
                    <button
                      onClick={() => void loadDashboard()}
                      className="mt-5 inline-flex items-center gap-2 rounded-lg border border-slate-700 px-4 py-2 text-xs font-medium text-white transition hover:border-[#22D3EE]"
                    >
                      Check again <ArrowRight className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ) : (
                  <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
                    {guilds.map((guild, index) => (
                      <motion.div
                        key={guild.id}
                        initial={{ opacity: 0, y: 10 }}
                        animate={{ opacity: 1, y: 0 }}
                        transition={{ delay: index * 0.04 }}
                      >
                        <Link
                          href={`/dashboard/${guild.id}`}
                          className="group flex min-h-36 items-center justify-between gap-4 rounded-xl border border-slate-800 bg-[#0D111C] p-5 transition hover:-translate-y-0.5 hover:border-[#8B5CF6]/60 hover:bg-[#101421]"
                        >
                          <div className="flex min-w-0 items-center gap-4">
                            <div className="flex h-12 w-12 shrink-0 items-center justify-center overflow-hidden rounded-xl border border-slate-700 bg-[#171D2E]">
                              {guild.icon ? (
                                // Discord guild icons may be animated GIFs, so use a plain image element.
                                // eslint-disable-next-line @next/next/no-img-element
                                <img src={`https://cdn.discordapp.com/icons/${guild.id}/${guild.icon}.png?size=96`} alt="" className="h-full w-full object-cover" />
                              ) : (
                                <Server className="h-5 w-5 text-[#A78BFA]" />
                              )}
                            </div>
                            <div className="min-w-0">
                              <h2 className="truncate font-semibold text-white">{guild.name}</h2>
                              <p className="mt-1 truncate font-mono text-[11px] text-[#64748B]">{guild.id}</p>
                              <span className="mt-3 inline-flex items-center gap-1 text-[11px] text-[#22C55E]">
                                <CheckCircle2 className="h-3 w-3" /> Owner verified
                              </span>
                            </div>
                          </div>
                          <ChevronRight className="h-4 w-4 shrink-0 text-[#64748B] transition group-hover:translate-x-1 group-hover:text-[#22D3EE]" />
                        </Link>
                      </motion.div>
                    ))}
                  </div>
                )}

                <div className="mt-6 flex items-center justify-between text-xs text-[#64748B]">
                  <span>Only servers where you are the owner are shown.</span>
                  <button onClick={() => void loadDashboard()} className="hover:text-white">Refresh list</button>
                </div>
              </div>
            )}
          </motion.div>
        </section>

        <footer className="flex items-center justify-center gap-2 border-t border-slate-800/60 py-5 text-[11px] text-[#64748B]">
          <Shield className="h-3.5 w-3.5" /> Protected by KROVEX • Owner verification enabled
          <span className="hidden sm:inline">·</span>
          <Link href="/docs" className="hidden hover:text-[#CBD5E1] sm:inline">Help &amp; documentation</Link>
        </footer>
      </div>
    </main>
  );
}
