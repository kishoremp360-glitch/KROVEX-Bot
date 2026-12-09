"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { motion } from "framer-motion";
import { Activity, ArrowRight, Bot, Lock, Shield, Terminal, Users, Zap } from "lucide-react";
import { INVITE_URL, apiFetch } from "@/lib/api";
import { PublicNavbar } from "@/components/PublicNavbar";
import { FEATURES_DATA } from "@/lib/featuresData";

export default function HomePage() {
  const [apiOnline, setApiOnline] = useState<boolean | null>(null);

  useEffect(() => {
    apiFetch<{ status: string }>("/health").then((res) => setApiOnline(res.ok));
  }, []);

  return (
    <div className="min-h-screen flex flex-col overflow-hidden bg-[#090000] text-white">
      <PublicNavbar />

      <main className="relative flex-1">
        <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_78%_18%,rgba(239,68,68,0.12),transparent_42%),radial-gradient(circle_at_12%_65%,rgba(127,29,29,0.14),transparent_38%)]" />

        <section className="relative max-w-6xl mx-auto px-6 min-h-[690px] flex items-center pt-24 pb-16">
          <motion.div
            initial={{ opacity: 0, y: 18 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.55, ease: [0.16, 1, 0.3, 1] }}
            className="max-w-3xl"
          >
            <h1 className="text-[clamp(2.8rem,7vw,5.4rem)] leading-[1.02] tracking-[-0.04em] font-bold">
              Secure your server
              <span className="block mt-3 text-[#ef4444]">Extreme Precision</span>
            </h1>

            <p className="mt-8 max-w-xl text-base sm:text-lg leading-8 text-white/60">
              KROVEX protects your community with advanced anti-nuke systems,
              intelligent automod, and high-fidelity utility tools.
            </p>

            <div className="mt-9 flex flex-wrap items-center gap-4">
              <a
                href={INVITE_URL}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-2 rounded-xl bg-[#dc2626] px-6 py-3.5 text-sm font-bold text-white shadow-[0_10px_35px_rgba(220,38,38,0.22)] transition hover:-translate-y-0.5 hover:bg-[#ef4444]"
              >
                <Bot className="h-4 w-4" /> Add to Discord
              </a>
              <Link
                href="/support"
                className="inline-flex items-center rounded-xl border border-white/15 bg-white/[0.04] px-6 py-3.5 text-sm font-bold text-white transition hover:-translate-y-0.5 hover:border-white/30 hover:bg-white/[0.08]"
              >
                Support Server
              </Link>
            </div>

            <div className="mt-14 grid grid-cols-3 gap-4 sm:gap-10 max-w-xl">
              {[
                ["L4", "Active Protection"],
                ["V3", "Community Tools"],
                ["538+", "Commands"],
              ].map(([value, label]) => (
                <div key={label} className="border-l border-white/10 pl-4 first:border-l-0 first:pl-0">
                  <div className="text-2xl sm:text-4xl font-bold tracking-tight text-white">{value}</div>
                  <div className="mt-1 text-[10px] sm:text-xs font-bold uppercase tracking-[0.12em] text-white/45">{label}</div>
                </div>
              ))}
            </div>

            <div className="mt-8 flex flex-wrap items-center gap-3 text-xs text-white/55">
              <span className="inline-flex items-center gap-2">
                <span className={`h-2 w-2 rounded-full ${apiOnline ? "bg-[#22c55e] shadow-[0_0_12px_#22c55e]" : "bg-[#ef4444]"}`} />
                {apiOnline === null ? "Checking systems" : apiOnline ? "Global systems online" : "Systems reconnecting"}
              </span>
              <span className="text-white/20">|</span>
              <Link href="/support" className="inline-flex items-center gap-1.5 text-white/70 hover:text-white">
                <Users className="h-3.5 w-3.5" /> Join Support Server
              </Link>
            </div>
          </motion.div>
        </section>

        <section className="relative max-w-6xl mx-auto px-6 pb-24">
          <div className="rounded-2xl border border-white/[0.07] bg-white/[0.025] p-5 sm:p-7 backdrop-blur-md">
            <div className="mb-7 flex items-center justify-between">
              <div>
                <h2 className="text-xl sm:text-2xl font-bold">Live Statistics</h2>
                <p className="mt-1 text-sm text-white/45">Real-time bot performance metrics</p>
              </div>
              <span className="inline-flex items-center gap-2 rounded-full border border-emerald-400/20 bg-emerald-400/10 px-3 py-1.5 text-xs font-bold text-emerald-400">
                <Activity className="h-3.5 w-3.5" /> Live
              </span>
            </div>

            <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
              {[
                { icon: Shield, label: "Security Modules", value: "Active" },
                { icon: Lock, label: "Owner Access", value: "Strict" },
                { icon: Terminal, label: "Command Suite", value: "538+" },
                { icon: Zap, label: "System Status", value: apiOnline ? "Online" : "Checking" },
              ].map((stat) => (
                <div key={stat.label} className="rounded-xl border border-white/[0.06] bg-black/20 p-5">
                  <stat.icon className="h-5 w-5 text-[#ef4444]" />
                  <div className="mt-5 text-xl font-bold">{stat.value}</div>
                  <div className="mt-1 text-xs font-bold uppercase tracking-wider text-white/40">{stat.label}</div>
                </div>
              ))}
            </div>
          </div>
        </section>

        <section className="relative border-t border-white/[0.04] bg-[#0d0202]/80 py-24">
          <div className="max-w-6xl mx-auto px-6">
            <div className="mb-12 text-center">
              <h2 className="text-3xl sm:text-4xl font-bold">Everything you need</h2>
              <p className="mt-3 text-sm sm:text-base text-white/45">
                KROVEX packs security and community tools into one powerful bot.
              </p>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
              {FEATURES_DATA.slice(0, 9).map((feature, index) => (
                <motion.div
                  key={feature.slug}
                  initial={{ opacity: 0, y: 14 }}
                  whileInView={{ opacity: 1, y: 0 }}
                  viewport={{ once: true, amount: 0.15 }}
                  transition={{ duration: 0.35, delay: (index % 3) * 0.05 }}
                >
                  <Link href={`/features/${feature.slug}`} className="group block h-full">
                    <article className="h-full rounded-2xl border border-white/[0.07] bg-white/[0.025] p-7 transition duration-300 group-hover:-translate-y-2 group-hover:border-red-500/30 group-hover:bg-red-500/[0.035]">
                      <div className="flex h-12 w-12 items-center justify-center rounded-xl border border-red-500/20 bg-red-500/10 text-[#ef4444] transition group-hover:bg-[#ef4444] group-hover:text-white">
                        {feature.slug === "antinuke" ? <Shield /> : feature.slug === "moderation" ? <Lock /> : <Zap className="h-5 w-5" />}
                      </div>
                      <h3 className="mt-6 text-lg font-bold">{feature.name}</h3>
                      <p className="mt-3 text-sm leading-7 text-white/48">{feature.shortDesc}</p>
                      <span className="mt-5 inline-flex items-center gap-1.5 text-xs font-bold text-[#f87171] opacity-0 transition group-hover:opacity-100">
                        Explore <ArrowRight className="h-3.5 w-3.5" />
                      </span>
                    </article>
                  </Link>
                </motion.div>
              ))}
            </div>
          </div>
        </section>
      </main>

      <footer className="border-t border-white/[0.06] bg-[#090000]">
        <div className="max-w-6xl mx-auto px-6 py-12">
          <div className="grid grid-cols-2 md:grid-cols-4 gap-8">
            <div className="col-span-2">
              <div className="text-xl font-bold">KROVEX</div>
              <p className="mt-3 max-w-sm text-sm leading-7 text-white/45">
                Advanced Discord protection and multipurpose tools for modern communities.
              </p>
            </div>
            <div>
              <h3 className="text-sm">Quick Links</h3>
              <div className="mt-4 flex flex-col gap-3 text-sm text-white/45">
                <Link href="/features" className="hover:text-white">Features</Link>
                <Link href="/commands" className="hover:text-white">Commands</Link>
                <Link href="/dashboard" className="hover:text-white">Dashboard</Link>
              </div>
            </div>
            <div>
              <h3 className="text-sm">Support</h3>
              <div className="mt-4 flex flex-col gap-3 text-sm text-white/45">
                <Link href="/docs" className="hover:text-white">Documentation</Link>
                <Link href="/support" className="hover:text-white">Support</Link>
                <Link href="/owner" className="hover:text-white">Bot Owner</Link>
              </div>
            </div>
          </div>
          <div className="mt-10 border-t border-white/[0.06] pt-6 text-xs text-white/35">
            © 2026 KROVEX Security. All rights reserved.
          </div>
        </div>
      </footer>
    </div>
  );
}
