"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { motion, AnimatePresence } from "framer-motion";
import {
  Shield,
  Terminal,
  Sliders,
  Lock,
  ArrowRight,
  ChevronDown,
  Sparkles,
} from "lucide-react";
import { API_BASE, INVITE_URL, apiFetch } from "@/lib/api";
import { PublicNavbar } from "@/components/PublicNavbar";
import { SpotlightCard } from "@/components/SpotlightCard";
import { MagneticButton } from "@/components/MagneticButton";

const PAGE_DIRECTORY = [
  {
    icon: Shield,
    href: "/features",
    tag: "11 Modules",
    title: "Security & Multipurpose Features",
    desc: "Explore Unbypassable Anti-Nuke, Composite Anti-Raid, Automod, Moderation, Logging, Music V2, Tickets, Giveaways, Economy, and Vault.",
    cta: "Explore Features",
  },
  {
    icon: Terminal,
    href: "/commands",
    tag: "30+ Commands",
    title: "Commands Directory",
    desc: "Search and copy slash & prefix commands across Security, Moderation, Vault & Logs, Music, Community, and Economy.",
    cta: "Browse Commands",
  },
  {
    icon: Sliders,
    href: "/owner",
    tag: "guild.owner === true",
    title: "Owner Portal & Permission Builder",
    desc: "Select which bot functions to run, customize exact Discord permissions (no Admin required), and generate your OAuth2 invite link.",
    cta: "Open Owner Portal",
  },
  {
    icon: Lock,
    href: "/dashboard",
    tag: "Owner-Only SOC",
    title: "Server Security Dashboard",
    desc: "Verify Discord Server Ownership via OAuth2 to manage live Anti-Nuke thresholds, incident timelines, and structure snapshots.",
    cta: "Open Dashboard",
  },
];

const FAQS = [
  {
    q: "Who can use the KROVEX Web Dashboard & Owner Portal?",
    a: "Only the verified Discord Server Owner (guild.owner === true). Administrators and moderators are strictly blocked from accessing or modifying security policies on the web.",
  },
  {
    q: "Does KROVEX require Discord Administrator permission?",
    a: "No. KROVEX invites with least-privilege permissions (bitmask 1374690864374, Administrator = false). Just place KROVEX's role above member and moderator roles.",
  },
  {
    q: "Will /security unlockdown break my #rules or #announcements channels?",
    a: "No. KROVEX snapshots each channel's existing @everyone send_messages overwrite in SQLite before locking and restores the exact prior state on unlockdown.",
  },
  {
    q: "Can I choose which permissions and functions KROVEX uses?",
    a: "Yes. Visit the Owner Portal (/owner) to select your modules, customize Discord permissions, and generate your exact OAuth2 invite link.",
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
        {/* Clean Centered Hero */}
        <section className="max-w-5xl mx-auto px-6 pt-16 pb-12 sm:pt-24 sm:pb-14 text-center">
          <motion.div
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.35, ease: [0.16, 1, 0.3, 1] }}
            className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-[#101421] border border-slate-800 text-xs text-[#94A3B8] mb-6"
          >
            <Sparkles className="w-3.5 h-3.5 text-[#8B5CF6]" />
            <span>KROVEX Security V3 • Multipurpose &amp; Owner-Only</span>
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
            Unbypassable Anti-Nuke, Automod, Moderation, Detailed Logging, High Quality Music, Tickets,
            Giveaways, and Economy—managed strictly by the Discord Server Owner.
          </motion.p>

          <motion.div
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.42, delay: 0.16, ease: [0.16, 1, 0.3, 1] }}
            className="mt-8 flex flex-wrap items-center justify-center gap-3.5"
          >
            <MagneticButton>
              <a
                href={INVITE_URL}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-2 px-6 py-3 rounded-xl bg-[#8B5CF6] hover:bg-[#7C3AED] hover:-translate-y-0.5 text-white text-sm font-semibold transition"
              >
                Invite KROVEX <ArrowRight className="w-4 h-4" />
              </a>
            </MagneticButton>
            <MagneticButton>
              <Link
                href="/owner"
                className="inline-flex items-center gap-2 px-6 py-3 rounded-xl bg-[#101421] border border-slate-700 hover:border-[#22D3EE] hover:-translate-y-0.5 text-[#F8FAFC] text-sm font-semibold transition"
              >
                <Lock className="w-4 h-4 text-[#22D3EE]" /> Owner Portal
              </Link>
            </MagneticButton>
            <Link
              href="/commands"
              className="inline-flex items-center px-4 py-3 text-sm font-medium text-[#94A3B8] hover:text-[#F8FAFC] transition"
            >
              Browse Commands →
            </Link>
          </motion.div>
        </section>

        {/* Dedicated Page Directory Cards */}
        <section className="max-w-6xl mx-auto px-6 py-10">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
            {PAGE_DIRECTORY.map((item, idx) => (
              <motion.div
                key={item.href}
                initial={{ opacity: 0, y: 14 }}
                whileInView={{ opacity: 1, y: 0 }}
                viewport={{ once: true, amount: 0.15 }}
                transition={{ duration: 0.4, delay: idx * 0.06, ease: [0.16, 1, 0.3, 1] }}
                whileHover={{ y: -3 }}
              >
                <Link href={item.href} className="block group h-full">
                  <SpotlightCard className="p-6 h-full rounded-xl border border-slate-800/90 bg-[#0D111C] group-hover:border-[#8B5CF6]/60 transition">
                    <div className="flex items-center justify-between gap-2 mb-4">
                      <div className="w-10 h-10 rounded-lg bg-[#171D2E] border border-slate-800 flex items-center justify-center text-[#8B5CF6] group-hover:scale-105 transition-transform">
                        <item.icon className="w-5 h-5" />
                      </div>
                      <span className="text-[11px] font-mono px-2.5 py-0.5 rounded-full bg-[#101421] border border-slate-800 text-[#22D3EE]">
                        {item.tag}
                      </span>
                    </div>
                    <h2 className="text-lg font-semibold text-[#F8FAFC] mb-2">{item.title}</h2>
                    <p className="text-sm text-[#94A3B8] leading-relaxed mb-4">{item.desc}</p>
                    <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#22D3EE] group-hover:translate-x-1 transition-transform">
                      {item.cta} <ArrowRight className="w-3.5 h-3.5" />
                    </span>
                  </SpotlightCard>
                </Link>
              </motion.div>
            ))}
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
            <Link href="/owner" className="hover:text-[#F8FAFC]">Owner Portal</Link>
            <Link href="/docs" className="hover:text-[#F8FAFC]">Docs</Link>
            <Link href="/support" className="hover:text-[#F8FAFC]">Support</Link>
            <Link href="/dashboard" className="hover:text-[#22D3EE]">Dashboard</Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
