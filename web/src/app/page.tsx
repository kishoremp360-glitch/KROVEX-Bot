"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { motion } from "framer-motion";
import {
  Activity,
  ArrowDownRight,
  ArrowRight,
  Bot,
  Clock3,
  Fingerprint,
  LockKeyhole,
  Radar,
  Shield,
  ShieldCheck,
  Sparkles,
  Users,
  Zap,
} from "lucide-react";
import { INVITE_URL, apiFetch } from "@/lib/api";
import { PublicNavbar } from "@/components/PublicNavbar";
import { AmbientBackground } from "@/components/AmbientBackground";
import { LiquidButton } from "@/components/LiquidButton";

const protectionLayers = [
  {
    icon: Fingerprint,
    label: "ANTI-NUKE",
    title: "Catch destructive changes",
    detail: "Correlate risky actions with Discord audit logs before damage spreads.",
    href: "/features/antinuke",
    tint: "bg-violet-100 text-violet-700",
  },
  {
    icon: Radar,
    label: "ANTI-RAID",
    title: "Spot suspicious join waves",
    detail: "Score join risk and use reversible lockdowns when raids hit.",
    href: "/features/antiraid",
    tint: "bg-sky-100 text-sky-700",
  },
  {
    icon: ShieldCheck,
    label: "MESSAGE SAFETY",
    title: "Filter scams and spam",
    detail: "Check new messages and edits for phishing patterns and abuse.",
    href: "/features/automod",
    tint: "bg-emerald-100 text-emerald-700",
  },
];

const operationalTools = [
  {
    icon: Clock3,
    label: "MODERATION HISTORY",
    title: "Keep decisions traceable",
    detail: "Review tracked bans, timeouts, warnings, and moderator cases.",
    href: "/features/moderation",
    tint: "bg-amber-100 text-amber-700",
  },
  {
    icon: ShieldCheck,
    label: "SERVER SNAPSHOTS",
    title: "Check structure before restore",
    detail: "Compare role and channel snapshots before confirming a recovery.",
    href: "/features/vault",
    tint: "bg-violet-100 text-violet-700",
  },
  {
    icon: Activity,
    label: "EVENT LOGS",
    title: "Keep the right context",
    detail: "Route message edits, joins, role changes, and security alerts to logs.",
    href: "/features/logging",
    tint: "bg-sky-100 text-sky-700",
  },
];

const responseSteps = [
  { number: "01", title: "Set the thresholds", detail: "Choose response levels and tune security settings for this server.", icon: LockKeyhole },
  { number: "02", title: "Act on the signal", detail: "Use focused controls for destructive changes or risky join waves.", icon: Activity },
  { number: "03", title: "Review the record", detail: "Check incident evidence, moderation cases, and configured event logs.", icon: Clock3 },
];

const EASE_OUT = [0.16, 1, 0.3, 1] as const;

const fadeUp = {
  hidden: { opacity: 0, y: 22 },
  show: (i: number) => ({
    opacity: 1,
    y: 0,
    transition: { duration: 0.55, delay: i * 0.08, ease: EASE_OUT },
  }),
};

function LiveSignal() {
  return (
    <div className="relative mx-auto aspect-square w-full max-w-[420px]">
      <motion.div className="absolute inset-0 rounded-full border border-violet-200/70" animate={{ scale: [1, 1.04, 1], opacity: [0.7, 1, 0.7] }} transition={{ duration: 5, repeat: Infinity, ease: "easeInOut" }} />
      <motion.div className="absolute inset-[10%] rounded-full border border-indigo-200/70 bg-white/30 backdrop-blur-sm" animate={{ rotate: 360 }} transition={{ duration: 28, repeat: Infinity, ease: "linear" }} />
      <motion.div className="absolute inset-[20%] rounded-full border border-violet-200/80" animate={{ scale: [1, 0.97, 1] }} transition={{ duration: 4, repeat: Infinity, ease: "easeInOut" }} />
      <div className="absolute inset-[30%] rounded-full border border-violet-300/60 bg-gradient-to-br from-violet-50 to-indigo-50 shadow-[0_0_0_10px_rgba(109,92,231,0.05)]" />
      <motion.div className="absolute inset-[10%]" animate={{ rotate: 360 }} transition={{ duration: 7, repeat: Infinity, ease: "linear" }}>
        <div className="absolute left-1/2 top-0 h-1/2 w-px origin-bottom bg-gradient-to-b from-violet-500/70 to-transparent" />
        <div className="absolute left-1/2 top-0 -translate-x-1/2 h-2.5 w-2.5 rounded-full bg-violet-500 shadow-[0_0_18px_rgba(109,92,231,0.9)]" />
      </motion.div>
      <div className="absolute inset-0 flex items-center justify-center">
        <motion.div className="flex h-24 w-24 items-center justify-center rounded-3xl bg-white shadow-xl shadow-violet-900/10 border border-violet-100" animate={{ y: [0, -8, 0] }} transition={{ duration: 4.5, repeat: Infinity, ease: "easeInOut" }}>
          <Shield className="h-10 w-10 text-violet-700" />
        </motion.div>
      </div>
      {[
        { label: "Anti-Nuke", pos: "left-[2%] top-[18%]", delay: 0 },
        { label: "Anti-Raid", pos: "right-[0%] top-[28%]", delay: 0.6 },
        { label: "AutoMod", pos: "left-[6%] bottom-[14%]", delay: 1.2 },
        { label: "Live Logs", pos: "right-[4%] bottom-[10%]", delay: 1.8 },
      ].map((p) => (
        <motion.div key={p.label} className={`absolute ${p.pos} rounded-xl border border-white/90 bg-white/90 px-3 py-2 shadow-lg shadow-slate-900/5 backdrop-blur`} animate={{ y: [0, -6, 0] }} transition={{ duration: 3.8, delay: p.delay, repeat: Infinity, ease: "easeInOut" }}>
          <div className="flex items-center gap-2">
            <span className="relative flex h-2 w-2">
              <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-70" />
              <span className="relative inline-flex h-2 w-2 rounded-full bg-emerald-500" />
            </span>
            <span className="text-[11px] font-semibold text-[#172033]">{p.label}</span>
          </div>
        </motion.div>
      ))}
    </div>
  );
}

const AUTH_ERROR_MESSAGES: Record<string, string> = {
  access_denied: "Discord sign-in was cancelled. You can try again when you're ready.",
  InvalidState: "Your sign-in session expired or was already used. Please try signing in again.",
  TokenExchangeFailed: "Discord couldn't complete sign-in. Please try again.",
  ProfileFetchFailed: "Signed in to Discord, but your profile couldn't be loaded. Please try again.",
};

export default function HomePage() {
  const [apiOnline, setApiOnline] = useState<boolean | null>(null);
  const [authNotice, setAuthNotice] = useState<string | null>(null);

  useEffect(() => {
    apiFetch<{ status: string }>("/health").then((res) => setApiOnline(res.ok));
  }, []);

  useEffect(() => {
    try {
      const params = new URLSearchParams(window.location.search);
      const authError = params.get("auth_error");
      if (authError) {
        setAuthNotice(AUTH_ERROR_MESSAGES[authError] || "Sign-in couldn't be completed. Please try again.");
        params.delete("auth_error");
        const clean = window.location.pathname + (params.toString() ? `?${params.toString()}` : "") + window.location.hash;
        window.history.replaceState(null, "", clean);
      }
    } catch {}
  }, []);

  return (
    <div className="min-h-screen flex flex-col overflow-hidden bg-[#F5F7FB] text-[#172033]">
      <PublicNavbar />

      <main className="relative flex-1 overflow-x-clip">
        <AmbientBackground />

        <section className="relative mx-auto grid max-w-6xl items-center gap-10 px-6 pb-16 pt-14 sm:pt-18 lg:grid-cols-[1.05fr_.95fr] lg:gap-10 lg:pb-20 lg:pt-20">
          <div>
            {authNotice && (
              <div role="alert" className="mb-5 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900 shadow-sm">
                <p className="font-semibold">Sign-in issue</p>
                <p className="mt-1 text-amber-800">{authNotice} <Link href="/dashboard" className="font-semibold underline underline-offset-4">Open dashboard</Link></p>
              </div>
            )}
            <motion.div custom={0} variants={fadeUp} initial="hidden" animate="show" className="mb-6 inline-flex items-center gap-2 rounded-full border border-violet-200 bg-white/80 px-3 py-1.5 text-[11px] font-bold uppercase tracking-[0.16em] text-violet-700 shadow-sm backdrop-blur">
              <Sparkles className="h-3.5 w-3.5" />
              Built for the moments that test a server
            </motion.div>

            <motion.h1 custom={1} variants={fadeUp} initial="hidden" animate="show" className="max-w-2xl text-[clamp(2.8rem,6.7vw,5.2rem)] font-bold leading-[1.02] tracking-[-0.055em]">
              See the signal.
              <span className="mt-2 block text-gradient animate-gradient">Choose the response.</span>
            </motion.h1>

            <motion.p custom={2} variants={fadeUp} initial="hidden" animate="show" className="mt-7 max-w-xl text-base leading-8 text-slate-600 sm:text-lg">
              KROVEX connects audit-log checks, join-risk scoring, and message safeguards to controls your moderators can tune. Keep incident evidence and follow-up close at hand when something goes wrong.
            </motion.p>

            <motion.div custom={3} variants={fadeUp} initial="hidden" animate="show" className="mt-8 flex flex-wrap items-center gap-3">
              <LiquidButton href={INVITE_URL} target="_blank" rel="noreferrer">
                <Bot className="h-4 w-4 transition-transform group-hover:scale-110" />
                Add KROVEX to Discord
                <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-1" />
              </LiquidButton>
              <LiquidButton href="/features" variant="secondary">
                Explore security controls
                <ArrowDownRight className="h-4 w-4 text-violet-700 transition-transform group-hover:translate-x-0.5 group-hover:translate-y-0.5" />
              </LiquidButton>
            </motion.div>

            <motion.div custom={4} variants={fadeUp} initial="hidden" animate="show" className="mt-8 flex flex-wrap items-center gap-x-5 gap-y-2 text-xs text-slate-500">
              <span className="inline-flex items-center gap-2 rounded-full border border-slate-200 bg-white/70 px-3 py-1.5 backdrop-blur">
                <span className={`h-2 w-2 rounded-full ${apiOnline === null ? "bg-amber-500 animate-pulse" : apiOnline ? "bg-emerald-500" : "bg-rose-500"}`} />
                {apiOnline === null ? "Checking KROVEX API" : apiOnline ? "KROVEX API responding" : "KROVEX API unavailable"}
              </span>
              <span className="inline-flex items-center gap-1.5"><Zap className="h-3.5 w-3.5 text-violet-600" /> Real-time protection, owner-only control</span>
            </motion.div>
          </div>

          <motion.div initial={{ opacity: 0, scale: 0.96 }} animate={{ opacity: 1, scale: 1 }} transition={{ duration: 0.7, delay: 0.15, ease: [0.16, 1, 0.3, 1] }} className="relative">
            <div className="absolute -inset-6 rounded-[2rem] bg-gradient-to-br from-violet-200/50 via-sky-100/40 to-indigo-100/60 blur-2xl" />
            <div className="relative glass-panel rounded-[2rem] p-6 sm:p-8 shadow-[0_24px_70px_rgba(57,66,100,0.13)]">
              <LiveSignal />
              <div className="mt-4 grid grid-cols-3 gap-3 text-center">
                {[{ v: "13+", l: "Modules" }, { v: "24/7", l: "Monitoring" }, { v: "Owner", l: "Only access" }].map((s) => (
                  <div key={s.l} className="rounded-xl border border-slate-200/80 bg-white/70 px-3 py-3">
                    <div className="text-lg font-bold text-[#172033]">{s.v}</div>
                    <div className="mt-0.5 text-[10px] font-semibold uppercase tracking-wider text-slate-500">{s.l}</div>
                  </div>
                ))}
              </div>
            </div>
          </motion.div>
        </section>

        <section className="relative mx-auto max-w-6xl px-6 pb-6">
          <motion.div initial={{ opacity: 0, y: 18 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true, amount: 0.2 }} transition={{ duration: 0.5 }} className="rounded-2xl border border-slate-200 bg-white/80 backdrop-blur p-2 shadow-sm">
            <div className="grid gap-2 md:grid-cols-3">
              {protectionLayers.map((layer, index) => (
                <Link key={layer.label} href={layer.href} className="group flex items-center gap-4 rounded-xl p-4 transition hover:bg-[#F7F8FC]">
                  <span className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-xl ${layer.tint} transition-transform duration-300 group-hover:scale-110 group-hover:-rotate-3`}>
                    <layer.icon className="h-5 w-5" />
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block text-[10px] font-bold tracking-[0.14em] text-slate-400">0{index + 1} / {layer.label}</span>
                    <span className="mt-1 block text-sm font-bold text-[#172033]">{layer.title}</span>
                    <span className="mt-1 block text-xs leading-5 text-slate-500">{layer.detail}</span>
                  </span>
                  <ArrowRight className="h-4 w-4 shrink-0 text-slate-300 transition group-hover:translate-x-1 group-hover:text-violet-700" />
                </Link>
              ))}
            </div>
          </motion.div>
        </section>

        <section className="relative border-y border-slate-200 bg-white/75 py-16 sm:py-20">
          <div className="mx-auto max-w-6xl px-6">
            <div className="grid gap-8 lg:grid-cols-[0.8fr_1.2fr] lg:items-end">
              <motion.div initial={{ opacity: 0, y: 16 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true }} transition={{ duration: 0.5 }}>
                <p className="text-xs font-bold uppercase tracking-[0.16em] text-violet-700">After the alert</p>
                <h2 className="mt-3 max-w-md text-3xl font-bold leading-tight tracking-tight sm:text-4xl">The response is only half the story.</h2>
              </motion.div>
              <motion.p initial={{ opacity: 0, y: 16 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true }} transition={{ duration: 0.5, delay: 0.05 }} className="max-w-2xl text-sm leading-7 text-slate-600 sm:text-base">
                KROVEX brings server-specific settings, focused containment actions, and reviewable records into the same workflow. Your moderators can see what the bot did and decide what to do next.
              </motion.p>
            </div>

            <div className="mt-10 grid gap-4 md:grid-cols-3">
              {responseSteps.map((step, i) => (
                <motion.article key={step.number} initial={{ opacity: 0, y: 20 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true }} transition={{ duration: 0.45, delay: i * 0.08 }} className="hover-lift rounded-2xl border border-slate-200 bg-[#F8F9FC] p-6 hover:border-violet-200 hover:bg-white">
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-xs font-bold tracking-widest text-violet-700">{step.number}</span>
                    <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-violet-50 text-violet-700"><step.icon className="h-4.5 w-4.5" /></span>
                  </div>
                  <h3 className="mt-8 text-lg font-bold">{step.title}</h3>
                  <p className="mt-2 text-sm leading-6 text-slate-600">{step.detail}</p>
                </motion.article>
              ))}
            </div>
          </div>
        </section>

        <section className="relative py-20 sm:py-24">
          <div className="mx-auto max-w-6xl px-6">
            <div className="flex flex-col justify-between gap-5 sm:flex-row sm:items-end">
              <div>
                <p className="text-xs font-bold uppercase tracking-[0.16em] text-violet-700">Useful after the incident, too</p>
                <h2 className="mt-3 text-3xl font-bold tracking-tight sm:text-4xl">Tools for the follow-through.</h2>
              </div>
              <Link href="/features" className="inline-flex items-center gap-2 text-sm font-bold text-violet-700 hover:text-violet-900">Browse every feature <ArrowRight className="h-4 w-4" /></Link>
            </div>

            <div className="mt-9 grid gap-5 md:grid-cols-3">
              {operationalTools.map((tool, i) => (
                <motion.div key={tool.label} initial={{ opacity: 0, y: 20 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true }} transition={{ duration: 0.45, delay: i * 0.08 }}>
                  <Link href={tool.href} className="group block rounded-2xl border border-slate-200 bg-white p-6 shadow-sm transition hover:-translate-y-1.5 hover:border-violet-300 hover:shadow-xl hover:shadow-violet-950/5">
                    <div className="flex items-center justify-between">
                      <span className={`flex h-11 w-11 items-center justify-center rounded-xl ${tool.tint} transition-transform duration-300 group-hover:scale-110`}><tool.icon className="h-5 w-5" /></span>
                      <ArrowRight className="h-4 w-4 text-slate-300 transition group-hover:translate-x-1 group-hover:text-violet-700" />
                    </div>
                    <p className="mt-6 text-[10px] font-bold tracking-[0.14em] text-slate-400">{tool.label}</p>
                    <h3 className="mt-2 text-lg font-bold">{tool.title}</h3>
                    <p className="mt-2 text-sm leading-6 text-slate-600">{tool.detail}</p>
                  </Link>
                </motion.div>
              ))}
            </div>

            <motion.div initial={{ opacity: 0, y: 18 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true }} transition={{ duration: 0.5 }} className="mt-6 flex flex-col gap-5 rounded-2xl border border-violet-100 bg-gradient-to-r from-[#EEECFF] via-[#F7F8FC] to-[#EAF2FF] p-6 sm:flex-row sm:items-center sm:justify-between sm:p-8">
              <div className="flex items-start gap-4">
                <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-white text-violet-700 shadow-sm"><Users className="h-5 w-5" /></span>
                <div>
                  <h3 className="font-bold">Built for more than incident response.</h3>
                  <p className="mt-1 max-w-2xl text-sm leading-6 text-slate-600">Tickets, welcome tools, music, leveling, economy, and server utilities sit beside the security suite, so everyday tasks stay in reach.</p>
                </div>
              </div>
              <Link href="/features" className="inline-flex shrink-0 items-center gap-2 text-sm font-bold text-violet-800 hover:text-violet-950">See the full toolkit <ArrowRight className="h-4 w-4" /></Link>
            </motion.div>
          </div>
        </section>

        <section className="relative overflow-hidden border-y border-violet-200 bg-gradient-to-r from-[#F0EEFF] via-[#F7F8FC] to-[#E8F0FF] py-16 sm:py-20 [overflow:clip]">
          <div className="pointer-events-none absolute -right-20 -top-32 h-72 w-72 rounded-full bg-violet-300/25 blur-3xl" />
          <div className="pointer-events-none absolute -left-16 -bottom-24 h-72 w-72 rounded-full bg-sky-200/30 blur-3xl" />
          <motion.div initial={{ opacity: 0, y: 18 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true }} transition={{ duration: 0.5 }} className="relative mx-auto flex max-w-6xl flex-col gap-7 px-6 sm:flex-row sm:items-center sm:justify-between">
            <div className="max-w-2xl">
              <p className="text-xs font-bold uppercase tracking-[0.16em] text-violet-700">Put your server&apos;s needs first</p>
              <h2 className="mt-3 text-3xl font-bold tracking-tight sm:text-4xl">Give moderators context to act.</h2>
              <p className="mt-3 text-sm leading-7 text-slate-600 sm:text-base">Add KROVEX, review the available controls, and choose what fits your team.</p>
            </div>
            <div className="flex shrink-0 flex-wrap gap-3">
              <LiquidButton href={INVITE_URL} target="_blank" rel="noreferrer"><Bot className="h-4 w-4" /> Add to Discord</LiquidButton>
              <LiquidButton href="/support" variant="secondary">Talk to support</LiquidButton>
            </div>
          </motion.div>
        </section>
      </main>

      <footer className="border-t border-slate-200 bg-white/90 backdrop-blur">
        <div className="mx-auto max-w-6xl px-6 py-12">
          <div className="grid grid-cols-2 gap-8 md:grid-cols-4">
            <div className="col-span-2">
              <div className="text-xl font-bold text-gradient animate-gradient inline-block">KROVEX</div>
              <p className="mt-3 max-w-sm text-sm leading-7 text-slate-600">Server protection, moderator history, and community tools — organized for the people who keep a Discord running.</p>
            </div>
            <div>
              <h3 className="text-sm font-semibold">Explore</h3>
              <div className="mt-4 flex flex-col gap-3 text-sm text-slate-600">
                <Link href="/features" className="hover:text-[#172033] transition">Features</Link>
                <Link href="/commands" className="hover:text-[#172033] transition">Commands</Link>
                <Link href="/dashboard" className="hover:text-[#172033] transition">Dashboard</Link>
              </div>
            </div>
            <div>
              <h3 className="text-sm font-semibold">Get help</h3>
              <div className="mt-4 flex flex-col gap-3 text-sm text-slate-600">
                <Link href="/docs" className="hover:text-[#172033] transition">Documentation</Link>
                <Link href="/support" className="hover:text-[#172033] transition">Support server</Link>
                <Link href="/owner" className="hover:text-[#172033] transition">Bot owner</Link>
              </div>
            </div>
          </div>
                    <div className="mt-10 border-t border-slate-200 pt-6 text-xs text-slate-500">© 2026 KROVEX Security. All rights reserved.</div>
        </div>
      </footer>
    </div>
  );
}