"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { motion, AnimatePresence } from "framer-motion";
import {
  ArrowRight,
  ChevronDown,
  Lock,
  Sparkles,
  Shield,
  Sliders,
  Terminal,
} from "lucide-react";
import { API_BASE, INVITE_URL, apiFetch } from "@/lib/api";
import { PublicNavbar } from "@/components/PublicNavbar";
import { SpotlightCard } from "@/components/SpotlightCard";
import { MagneticButton } from "@/components/MagneticButton";
import { FEATURES_DATA } from "@/lib/featuresData";

const FAQS = [
  {
    q: "Who can activate features and use the KROVEX Web Dashboard?",
    a: "Only the verified Discord Server Owner (guild.owner === true). Administrators and moderators are strictly blocked from accessing or modifying security policies on the web.",
  },
  {
    q: "Does KROVEX require Discord Administrator permission?",
    a: "No. Every feature page computes a least-privilege Discord OAuth2 permission bitmask (Administrator = false). Just place KROVEX's role above member and moderator roles.",
  },
  {
    q: "Will /security unlockdown break my #rules or #announcements channels?",
    a: "No. KROVEX snapshots each channel's existing @everyone send_messages overwrite in SQLite before locking and restores the exact prior state on unlockdown.",
  },
  {
    q: "How do I activate a feature and set permissions for my server?",
    a: "Click any feature below to open its dedicated page, sign in with Discord (Server Owner only), select your server, activate the module, and apply the permissions to Discord.",
  },
];

export default function HomePage() {
  const [apiOnline, setApiOnline] = useState<boolean | null>(null);
  const [openFaq, setOpenFaq] = useState<number | null>(0);

  useEffect(() => {
    apiFetch<{ status: string }>("/health").then((res) => {
      setApiOnline(res.ok);
    });
  }, []);

  return (
    <div className="min-h-screen flex flex-col bg-[#080A12] text-[#F8FAFC] cyber-grid">
      <PublicNavbar />

      <main className="flex-1">
        {/* Hero */}
        <section className="max-w-5xl mx-auto px-6 pt-16 pb-12 sm:pt-22 sm:pb-14 text-center">
          <motion.div
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.35, ease: [0.16, 1, 0.3, 1] }}
            className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-[#101421] border border-slate-800 text-xs text-[#94A3B8] mb-6"
          >
            <Sparkles className="w-3.5 h-3.5 text-[#8B5CF6]" />
            <span>KROVEX Security V3 • Owner-Only Control Plane</span>
            <span className="text-slate-700">|</span>
            <span
              className={`inline-flex items-center gap-1.5 ${
                apiOnline === null
                  ? "text-[#22D3EE]"
                  : apiOnline
                    ? "text-[#22C55E]"
                    : "text-[#F59E0B]"
              }`}
            >
              <span
                className={`w-1.5 h-1.5 rounded-full ${
                  apiOnline === null
                    ? "bg-[#22D3EE] animate-pulse"
                    : apiOnline
                      ? "bg-[#22C55E]"
                      : "bg-[#F59E0B]"
                }`}
              />
              {apiOnline === null ? "Checking API" : apiOnline ? "Online" : `Waking (${API_BASE})`}
            </span>
          </motion.div>

          <motion.h1
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.42, delay: 0.05, ease: [0.16, 1, 0.3, 1] }}
            className="text-4xl sm:text-5xl lg:text-6xl font-bold tracking-tight text-[#F8FAFC] leading-[1.08]"
          >
            The Fastest Anti-Nuke &amp;{" "}
            <span className="text-[#8B5CF6]">Multipurpose</span> Discord Bot
          </motion.h1>

          <motion.p
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.42, delay: 0.1, ease: [0.16, 1, 0.3, 1] }}
            className="mt-5 text-[#94A3B8] text-base sm:text-lg max-w-2xl mx-auto leading-relaxed"
          >
            Pick any feature below to open its dedicated page—activate it for your server, set exact Discord
            permissions, and copy commands. Strictly for Discord Server Owners.
          </motion.p>

          <motion.div
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.42, delay: 0.16, ease: [0.16, 1, 0.3, 1] }}
            className="mt-8 flex flex-wrap items-center justify-center gap-3.5"
          >
            <MagneticButton>
              <Link
                href="/features"
                className="inline-flex items-center gap-2 px-6 py-3 rounded-xl bg-[#8B5CF6] hover:bg-[#7C3AED] hover:-translate-y-0.5 text-white text-sm font-semibold transition"
              >
                <Sliders className="w-4 h-4" /> Explore Features <ArrowRight className="w-4 h-4" />
              </Link>
            </MagneticButton>
            <MagneticButton>
              <Link
                href="/dashboard"
                className="inline-flex items-center gap-2 px-6 py-3 rounded-xl bg-[#101421] border border-slate-700 hover:border-[#22D3EE] hover:-translate-y-0.5 text-[#F8FAFC] text-sm font-semibold transition"
              >
                <Lock className="w-4 h-4 text-[#22D3EE]" /> Server Dashboard
              </Link>
            </MagneticButton>
            <a
              href={INVITE_URL}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center px-4 py-3 text-sm font-medium text-[#94A3B8] hover:text-[#F8FAFC] transition"
            >
              Invite KROVEX →
            </a>
          </motion.div>
        </section>

        {/* Separate Pages for Each Feature */}
        <section className="max-w-6xl mx-auto px-6 py-10">
          <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3 mb-7">
            <div>
              <h2 className="text-2xl sm:text-3xl font-bold text-[#F8FAFC]">
                Choose a Feature Page
              </h2>
              <p className="text-sm text-[#94A3B8] mt-1">
                Each feature has its own page to activate modules and set Discord permissions.
              </p>
            </div>
            <Link
              href="/features"
              className="text-xs font-semibold text-[#22D3EE] hover:underline inline-flex items-center gap-1 shrink-0"
            >
              View all features <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
            {FEATURES_DATA.map((f, idx) => (
              <motion.div
                key={f.slug}
                initial={{ opacity: 0, y: 12 }}
                whileInView={{ opacity: 1, y: 0 }}
                viewport={{ once: true, amount: 0.12 }}
                transition={{ duration: 0.35, delay: idx * 0.04, ease: [0.16, 1, 0.3, 1] }}
                whileHover={{ y: -3 }}
              >
                <Link href={`/features/${f.slug}`} className="block group h-full">
                  <SpotlightCard className="p-6 h-full rounded-xl border border-slate-800/90 bg-[#0D111C] group-hover:border-[#8B5CF6]/60 transition flex flex-col justify-between">
                    <div>
                      <div className="flex items-center justify-between gap-2 mb-3">
                        <span className="text-[11px] font-mono px-2.5 py-0.5 rounded-full bg-[#101421] border border-slate-800 text-[#22D3EE]">
                          {f.badge}
                        </span>
                        <span className="text-[11px] font-mono text-[#94A3B8]">
                          /features/{f.slug}
                        </span>
                      </div>
                      <h3 className="text-base font-semibold text-[#F8FAFC] mb-2">{f.name}</h3>
                      <p className="text-sm text-[#94A3B8] leading-relaxed mb-4">{f.shortDesc}</p>
                    </div>
                    <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#22D3EE] group-hover:translate-x-1 transition-transform">
                      Configure Settings &amp; Punishments <ArrowRight className="w-3.5 h-3.5" />
                    </span>
                  </SpotlightCard>
                </Link>
              </motion.div>
            ))}
          </div>
        </section>

        {/* Quick Redirect Strip to Features, Commands & Server Dashboard */}
        <section className="max-w-6xl mx-auto px-6 py-8">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <Link
              href="/features"
              className="rounded-xl border border-slate-800 bg-[#101421] hover:border-[#8B5CF6] p-5 transition flex items-center justify-between gap-3"
            >
              <div>
                <div className="text-sm font-semibold text-[#F8FAFC] flex items-center gap-2">
                  <Sliders className="w-4 h-4 text-[#8B5CF6]" /> Feature Pages
                </div>
                <div className="text-xs text-[#94A3B8] mt-1">Activate modules &amp; set server permissions</div>
              </div>
              <ArrowRight className="w-4 h-4 text-[#94A3B8]" />
            </Link>

            <Link
              href="/commands"
              className="rounded-xl border border-slate-800 bg-[#101421] hover:border-[#22D3EE] p-5 transition flex items-center justify-between gap-3"
            >
              <div>
                <div className="text-sm font-semibold text-[#F8FAFC] flex items-center gap-2">
                  <Terminal className="w-4 h-4 text-[#22D3EE]" /> Commands Directory
                </div>
                <div className="text-xs text-[#94A3B8] mt-1">Search &amp; copy all Discord commands</div>
              </div>
              <ArrowRight className="w-4 h-4 text-[#94A3B8]" />
            </Link>

            <Link
              href="/dashboard"
              className="rounded-xl border border-slate-800 bg-[#101421] hover:border-[#22C55E] p-5 transition flex items-center justify-between gap-3"
            >
              <div>
                <div className="text-sm font-semibold text-[#F8FAFC] flex items-center gap-2">
                  <Shield className="w-4 h-4 text-[#22C55E]" /> Server Dashboard
                </div>
                <div className="text-xs text-[#94A3B8] mt-1">For Server Owners (guild.owner === true)</div>
              </div>
              <ArrowRight className="w-4 h-4 text-[#94A3B8]" />
            </Link>
          </div>
        </section>

        {/* Compact FAQ */}
        <section className="max-w-4xl mx-auto px-6 py-12">
          <h2 className="text-2xl font-bold text-[#F8FAFC] text-center mb-7">
            Frequently Asked Questions
          </h2>
          <div className="divide-y divide-slate-800/80 border-y border-slate-800/80">
            {FAQS.map((item, idx) => {
              const isOpen = openFaq === idx;
              return (
                <div key={item.q}>
                  <button
                    type="button"
                    onClick={() => setOpenFaq(isOpen ? null : idx)}
                    className="w-full py-4 flex items-center justify-between gap-4 text-left"
                  >
                    <span className="text-sm font-medium text-[#F8FAFC]">{item.q}</span>
                    <ChevronDown
                      className={`w-4 h-4 text-[#94A3B8] shrink-0 transition-transform duration-200 ${
                        isOpen ? "rotate-180 text-[#F8FAFC]" : ""
                      }`}
                    />
                  </button>
                  <AnimatePresence initial={false}>
                    {isOpen && (
                      <motion.div
                        initial={{ height: 0, opacity: 0 }}
                        animate={{ height: "auto", opacity: 1 }}
                        exit={{ height: 0, opacity: 0 }}
                        transition={{ duration: 0.16 }}
                        className="overflow-hidden"
                      >
                        <p className="pb-4 text-sm text-[#94A3B8] leading-relaxed">{item.a}</p>
                      </motion.div>
                    )}
                  </AnimatePresence>
                </div>
              );
            })}
          </div>
        </section>
      </main>

      <footer className="border-t border-slate-800/80 py-8 text-xs text-[#94A3B8]">
        <div className="max-w-6xl mx-auto px-6 flex flex-col sm:flex-row items-center justify-between gap-3">
          <span>KROVEX Security • Owner-Only Discord Protection &amp; Multipurpose Bot</span>
          <div className="flex items-center gap-5">
            <Link href="/features" className="hover:text-[#F8FAFC]">Features</Link>
            <Link href="/commands" className="hover:text-[#F8FAFC]">Commands</Link>
            <Link href="/docs" className="hover:text-[#F8FAFC]">Docs</Link>
            <Link href="/support" className="hover:text-[#F8FAFC]">Support</Link>
            <Link href="/dashboard" className="hover:text-[#22D3EE]">Server Dashboard</Link>
            <Link href="/owner" className="hover:text-[#8B5CF6]">Bot Owner</Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
