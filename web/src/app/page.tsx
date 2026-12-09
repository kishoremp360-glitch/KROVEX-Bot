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
  Users,
} from "lucide-react";
import { INVITE_URL, apiFetch } from "@/lib/api";
import { PublicNavbar } from "@/components/PublicNavbar";

const protectionLayers = [
  {
    icon: Fingerprint,
    label: "ANTI-NUKE",
    title: "Catch destructive changes",
    detail: "Correlate risky actions with Discord audit logs.",
    href: "/features/antinuke",
    tint: "bg-violet-100 text-violet-700",
  },
  {
    icon: Radar,
    label: "ANTI-RAID",
    title: "Spot suspicious join waves",
    detail: "Score join risk and use reversible lockdowns.",
    href: "/features/antiraid",
    tint: "bg-sky-100 text-sky-700",
  },
  {
    icon: ShieldCheck,
    label: "MESSAGE SAFETY",
    title: "Filter scams and spam",
    detail: "Check new messages and edits for phishing patterns.",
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
  {
    number: "01",
    title: "Set the thresholds",
    detail: "Choose response levels and tune security settings for this server.",
    icon: LockKeyhole,
  },
  {
    number: "02",
    title: "Act on the signal",
    detail: "Use focused controls for destructive changes or risky join waves.",
    icon: Activity,
  },
  {
    number: "03",
    title: "Review the record",
    detail: "Check incident evidence, moderation cases, and configured event logs.",
    icon: Clock3,
  },
];

export default function HomePage() {
  const [apiOnline, setApiOnline] = useState<boolean | null>(null);

  useEffect(() => {
    apiFetch<{ status: string }>("/health").then((res) => setApiOnline(res.ok));
  }, []);

  return (
    <div className="min-h-screen flex flex-col overflow-hidden bg-[#F5F7FB] text-[#172033]">
      <PublicNavbar />

      <main className="relative flex-1">
        <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_78%_12%,rgba(109,92,231,0.14),transparent_38%),radial-gradient(ellipse_at_8%_50%,rgba(79,70,229,0.07),transparent_35%)]" />

        <section className="relative mx-auto grid max-w-6xl items-center gap-12 px-6 pb-20 pt-16 sm:pt-20 lg:grid-cols-[1.05fr_.95fr] lg:gap-16 lg:pb-24 lg:pt-24">
          <motion.div
            initial={{ opacity: 0, y: 18 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.55, ease: [0.16, 1, 0.3, 1] }}
          >
            <div className="mb-6 inline-flex items-center gap-2 rounded-full border border-violet-200 bg-white/80 px-3 py-1.5 text-[11px] font-bold uppercase tracking-[0.16em] text-violet-700 shadow-sm">
              <Shield className="h-3.5 w-3.5" />
              Built for the moments that test a server
            </div>

            <h1 className="max-w-2xl text-[clamp(2.8rem,6.7vw,5.25rem)] font-bold leading-[1.02] tracking-[-0.055em]">
              See the signal.
              <span className="mt-2 block text-[#5B4BD8]">Choose the response.</span>
            </h1>

            <p className="mt-7 max-w-xl text-base leading-8 text-slate-600 sm:text-lg">
              KROVEX connects audit-log checks, join-risk scoring, and message
              safeguards to controls your moderators can tune. Keep incident
              evidence and follow-up close at hand when something goes wrong.
            </p>

            <div className="mt-8 flex flex-wrap items-center gap-3">
              <a
                href={INVITE_URL}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-2 rounded-xl bg-[#5B4BD8] px-5 py-3.5 text-sm font-bold text-white shadow-[0_10px_30px_rgba(91,75,216,0.22)] transition hover:-translate-y-0.5 hover:bg-[#4F3FC6]"
              >
                <Bot className="h-4 w-4" />
                Add KROVEX to Discord
                <ArrowRight className="h-4 w-4" />
              </a>
              <Link
                href="/features"
                className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white/80 px-5 py-3.5 text-sm font-bold text-[#172033] transition hover:-translate-y-0.5 hover:border-violet-300"
              >
                Explore security controls
                <ArrowDownRight className="h-4 w-4 text-violet-700" />
              </Link>
            </div>

            <div className="mt-7 flex flex-wrap items-center gap-x-5 gap-y-2 text-xs text-slate-500">
              <span className="inline-flex items-center gap-2">
                <span
                  className={`h-2 w-2 rounded-full ${
                    apiOnline === null
                      ? "bg-amber-500"
                      : apiOnline
                        ? "bg-emerald-500"
                        : "bg-rose-500"
                  }`}
                />
                {apiOnline === null
                  ? "Checking KROVEX API"
                  : apiOnline
                    ? "KROVEX API responding"
                    : "KROVEX API unavailable"}
              </span>
              <span className="hidden h-4 w-px bg-slate-300 sm:block" />
              <span>Built for server owners and moderators</span>
            </div>
          </motion.div>

          <motion.aside
            initial={{ opacity: 0, x: 18 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ duration: 0.6, delay: 0.12, ease: [0.16, 1, 0.3, 1] }}
            aria-label="KROVEX protection areas"
            className="relative"
          >
            <div className="absolute -inset-4 rounded-[2rem] bg-gradient-to-br from-violet-200/60 via-sky-100/70 to-indigo-100/80 blur-2xl" />
            <div className="relative overflow-hidden rounded-[1.75rem] border border-white bg-white/90 p-5 shadow-[0_24px_70px_rgba(57,66,100,0.13)] sm:p-7">
              <div className="flex items-start justify-between gap-4 border-b border-slate-100 pb-5">
                <div>
                  <p className="text-[11px] font-bold uppercase tracking-[0.16em] text-violet-700">
                    KROVEX / SERVER SAFEGUARDS
                  </p>
                  <h2 className="mt-2 text-xl font-bold tracking-tight sm:text-2xl">
                    Three ways to reduce risk.
                  </h2>
                </div>
                <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-violet-100 text-violet-700">
                  <ShieldCheck className="h-5 w-5" />
                </div>
              </div>

              <div className="mt-2 divide-y divide-slate-100">
                {protectionLayers.map((layer, index) => (
                  <Link
                    key={layer.label}
                    href={layer.href}
                    className="group flex items-center gap-4 py-4 transition"
                  >
                    <span
                      className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-xl ${layer.tint}`}
                    >
                      <layer.icon className="h-5 w-5" />
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="block text-[10px] font-bold tracking-[0.14em] text-slate-400">
                        0{index + 1} / {layer.label}
                      </span>
                      <span className="mt-1 block text-sm font-bold text-[#172033]">
                        {layer.title}
                      </span>
                      <span className="mt-1 block text-xs leading-5 text-slate-500">
                        {layer.detail}
                      </span>
                    </span>
                    <ArrowRight className="h-4 w-4 shrink-0 text-slate-300 transition group-hover:translate-x-1 group-hover:text-violet-700" />
                  </Link>
                ))}
              </div>

              <div className="mt-2 flex items-center justify-between rounded-xl bg-[#F5F7FB] px-4 py-3">
                <span className="text-xs font-medium text-slate-600">
                  One dashboard for the whole toolkit
                </span>
                <Link
                  href="/dashboard"
                  className="text-xs font-bold text-violet-700 hover:text-violet-900"
                >
                  Open dashboard
                </Link>
              </div>
            </div>
          </motion.aside>
        </section>

        <section className="relative border-y border-slate-200 bg-white/75 py-16 sm:py-20">
          <div className="mx-auto max-w-6xl px-6">
            <div className="grid gap-8 lg:grid-cols-[0.8fr_1.2fr] lg:items-end">
              <div>
                <p className="text-xs font-bold uppercase tracking-[0.16em] text-violet-700">
                  After the alert
                </p>
                <h2 className="mt-3 max-w-md text-3xl font-bold leading-tight tracking-tight sm:text-4xl">
                  The response is only half the story.
                </h2>
              </div>
              <p className="max-w-2xl text-sm leading-7 text-slate-600 sm:text-base">
                KROVEX brings server-specific settings, focused containment
                actions, and reviewable records into the same workflow. Your
                moderators can see what the bot did and decide what to do next.
              </p>
            </div>

            <div className="mt-10 grid gap-4 md:grid-cols-3">
              {responseSteps.map((step) => (
                <article
                  key={step.number}
                  className="rounded-2xl border border-slate-200 bg-[#F8F9FC] p-6 transition hover:-translate-y-1 hover:border-violet-200 hover:bg-white hover:shadow-lg hover:shadow-slate-900/5"
                >
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-xs font-bold tracking-widest text-violet-700">
                      {step.number}
                    </span>
                    <step.icon className="h-5 w-5 text-slate-400" />
                  </div>
                  <h3 className="mt-8 text-lg font-bold">{step.title}</h3>
                  <p className="mt-2 text-sm leading-6 text-slate-600">{step.detail}</p>
                </article>
              ))}
            </div>
          </div>
        </section>

        <section className="relative py-20 sm:py-24">
          <div className="mx-auto max-w-6xl px-6">
            <div className="flex flex-col justify-between gap-5 sm:flex-row sm:items-end">
              <div>
                <p className="text-xs font-bold uppercase tracking-[0.16em] text-violet-700">
                  Useful after the incident, too
                </p>
                <h2 className="mt-3 text-3xl font-bold tracking-tight sm:text-4xl">
                  Tools for the follow-through.
                </h2>
              </div>
              <Link
                href="/features"
                className="inline-flex items-center gap-2 text-sm font-bold text-violet-700 hover:text-violet-900"
              >
                Browse every feature <ArrowRight className="h-4 w-4" />
              </Link>
            </div>

            <div className="mt-9 grid gap-5 md:grid-cols-3">
              {operationalTools.map((tool) => (
                <Link
                  key={tool.label}
                  href={tool.href}
                  className="group rounded-2xl border border-slate-200 bg-white p-6 shadow-sm transition hover:-translate-y-1 hover:border-violet-300 hover:shadow-xl hover:shadow-violet-950/5"
                >
                  <div className="flex items-center justify-between">
                    <span
                      className={`flex h-11 w-11 items-center justify-center rounded-xl ${tool.tint}`}
                    >
                      <tool.icon className="h-5 w-5" />
                    </span>
                    <ArrowRight className="h-4 w-4 text-slate-300 transition group-hover:translate-x-1 group-hover:text-violet-700" />
                  </div>
                  <p className="mt-6 text-[10px] font-bold tracking-[0.14em] text-slate-400">
                    {tool.label}
                  </p>
                  <h3 className="mt-2 text-lg font-bold">{tool.title}</h3>
                  <p className="mt-2 text-sm leading-6 text-slate-600">{tool.detail}</p>
                </Link>
              ))}
            </div>

            <div className="mt-6 flex flex-col gap-5 rounded-2xl bg-[#E9EAFB] p-6 sm:flex-row sm:items-center sm:justify-between sm:p-8">
              <div className="flex items-start gap-4">
                <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-white text-violet-700">
                  <Users className="h-5 w-5" />
                </span>
                <div>
                  <h3 className="font-bold">Built for more than incident response.</h3>
                  <p className="mt-1 max-w-2xl text-sm leading-6 text-slate-600">
                    Tickets, welcome tools, music, and server utilities sit beside
                    the security suite, so everyday tasks stay in reach.
                  </p>
                </div>
              </div>
              <Link
                href="/features"
                className="inline-flex shrink-0 items-center gap-2 text-sm font-bold text-violet-800 hover:text-violet-950"
              >
                See the full toolkit <ArrowRight className="h-4 w-4" />
              </Link>
            </div>
          </div>
        </section>

        <section className="relative overflow-hidden border-y border-violet-200 bg-gradient-to-r from-[#F0EEFF] via-[#F7F8FC] to-[#E8F0FF] py-16 sm:py-20">
          <div className="pointer-events-none absolute -right-20 -top-32 h-72 w-72 rounded-full bg-violet-300/20 blur-3xl" />
          <div className="relative mx-auto flex max-w-6xl flex-col gap-7 px-6 sm:flex-row sm:items-center sm:justify-between">
            <div className="max-w-2xl">
              <p className="text-xs font-bold uppercase tracking-[0.16em] text-violet-700">
                Put your server&apos;s needs first
              </p>
              <h2 className="mt-3 text-3xl font-bold tracking-tight sm:text-4xl">
                Give moderators context to act.
              </h2>
              <p className="mt-3 text-sm leading-7 text-slate-600 sm:text-base">
                Add KROVEX, review the available controls, and choose what fits your team.
              </p>
            </div>
            <div className="flex shrink-0 flex-wrap gap-3">
              <a
                href={INVITE_URL}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-2 rounded-xl bg-[#5B4BD8] px-5 py-3.5 text-sm font-bold text-white transition hover:bg-[#4F3FC6]"
              >
                <Bot className="h-4 w-4" /> Add to Discord
              </a>
              <Link
                href="/support"
                className="inline-flex items-center gap-2 rounded-xl border border-slate-300 bg-white/80 px-5 py-3.5 text-sm font-bold text-[#172033] transition hover:border-violet-300"
              >
                Talk to support
              </Link>
            </div>
          </div>
        </section>
      </main>

      <footer className="border-t border-slate-200 bg-white">
        <div className="mx-auto max-w-6xl px-6 py-12">
          <div className="grid grid-cols-2 gap-8 md:grid-cols-4">
            <div className="col-span-2">
              <div className="text-xl font-bold">KROVEX</div>
              <p className="mt-3 max-w-sm text-sm leading-7 text-slate-600">
                Server protection, moderator history, and community tools—organized
                for the people who keep a Discord running.
              </p>
            </div>
            <div>
              <h3 className="text-sm">Explore</h3>
              <div className="mt-4 flex flex-col gap-3 text-sm text-slate-600">
                <Link href="/features" className="hover:text-[#172033]">Features</Link>
                <Link href="/commands" className="hover:text-[#172033]">Commands</Link>
                <Link href="/dashboard" className="hover:text-[#172033]">Dashboard</Link>
              </div>
            </div>
            <div>
              <h3 className="text-sm">Get help</h3>
              <div className="mt-4 flex flex-col gap-3 text-sm text-slate-600">
                <Link href="/docs" className="hover:text-[#172033]">Documentation</Link>
                <Link href="/support" className="hover:text-[#172033]">Support server</Link>
                <Link href="/owner" className="hover:text-[#172033]">Bot owner</Link>
              </div>
            </div>
          </div>
          <div className="mt-10 border-t border-slate-200 pt-6 text-xs text-slate-500">
            © 2026 KROVEX Security. All rights reserved.
          </div>
        </div>
      </footer>
    </div>
  );
}
