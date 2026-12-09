"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { motion, AnimatePresence } from "framer-motion";
import { ArrowRight, ChevronDown, Lock } from "lucide-react";
import { API_BASE, INVITE_URL, apiFetch } from "@/lib/api";
import { PublicNavbar } from "@/components/PublicNavbar";
import { MagneticButton } from "@/components/MagneticButton";
import { TerminalCommandCenter } from "@/components/TerminalCommandCenter";
import { InviteCommandBuilder } from "@/components/InviteCommandBuilder";

const SPEC_ROWS = [
  {
    subsystem: "Anti-Nuke Engine",
    command: "!securitylevel <0-4>",
    guarantee: "15s audit-log actor/target correlation + per-guild async locks",
  },
  {
    subsystem: "Composite Anti-Raid",
    command: "/security lockdown",
    guarantee: "0–100 join risk score + SQLite overwrite backup + 15m auto-unlock",
  },
  {
    subsystem: "Phishing & AutoMod",
    command: "!antiphishing enable",
    guarantee: "Unicode homoglyph/punycode scan + edit-bypass protection",
  },
  {
    subsystem: "Vault Recovery",
    command: "!vault diff",
    guarantee: "Fernet AES-128-CBC + SHA-256 backups & 6h structure snapshots",
  },
  {
    subsystem: "Quarantine Guard",
    command: "/security audit",
    guarantee: "Least-privilege bitmask (Administrator = false) + anti-bypass role guard",
  },
  {
    subsystem: "Owner Control Plane",
    command: "Discord OAuth2",
    guarantee: "Strict guild.owner === true enforcement (admins & mods blocked)",
  },
];

const FAQS = [
  {
    q: "Why can only the Discord Server Owner use the web dashboard?",
    a: "If a moderator or administrator account is compromised, an attacker must not be able to disable anti-nuke or whitelist themselves via the web. KROVEX enforces guild.owner === true via Discord OAuth2.",
  },
  {
    q: "Does KROVEX require Discord Administrator permission?",
    a: "No. KROVEX uses least-privilege permissions (bitmask 1374690864374, Administrator = false). Drag KROVEX's role above member and moderator roles in Server Settings → Roles.",
  },
  {
    q: "Will /security unlockdown break read-only #rules or #announcements channels?",
    a: "No. Before locking any channel, KROVEX saves its existing @everyone send_messages overwrite in SQLite and restores that exact prior state on unlockdown.",
  },
  {
    q: "How are backups and structure snapshots protected?",
    a: "Vault backups use Fernet AES-128-CBC + HMAC-SHA256 encryption with SHA-256 verification. Structure snapshots run delta checks every 6 hours.",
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
        {/* Warp / Terminal-First Hero */}
        <section className="max-w-6xl mx-auto px-6 pt-12 pb-12 sm:pt-16">
          <div className="flex flex-col lg:flex-row lg:items-end justify-between gap-6 mb-8">
            <div className="max-w-2xl">
              <div className="inline-flex items-center gap-2 px-2.5 py-1 rounded-full bg-[#101421] border border-slate-800 text-xs font-mono text-[#94A3B8] mb-4">
                <span
                  className={`w-2 h-2 rounded-full ${
                    apiOnline === null
                      ? "bg-[#22D3EE] animate-pulse"
                      : apiOnline
                        ? "bg-[#22C55E]"
                        : "bg-[#F59E0B]"
                  }`}
                />
                {apiOnline === null
                  ? "checking krovex-bot.onrender.com..."
                  : apiOnline
                    ? "api online • krovex-bot.onrender.com"
                    : `api waking • ${API_BASE}`}
              </div>

              <motion.h1
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.35, ease: [0.16, 1, 0.3, 1] }}
                className="text-3xl sm:text-5xl font-semibold tracking-tight text-[#F8FAFC] leading-[1.08]"
              >
                Run KROVEX security from Discord or the owner console.
              </motion.h1>

              <p className="mt-3 text-sm sm:text-base text-[#94A3B8] max-w-xl">
                Choose your bot functions, customize exact Discord permissions, and run verified security commands—exclusively
                for <span className="text-[#F8FAFC] font-mono">guild.owner</span>.
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2.5 shrink-0">
              <MagneticButton>
                <Link
                  href="/owner"
                  className="inline-flex items-center gap-2 px-4 py-2.5 rounded-lg bg-[#8B5CF6] hover:bg-[#7C3AED] text-white text-sm font-medium transition"
                >
                  <Lock className="w-3.5 h-3.5" /> Owner Portal <ArrowRight className="w-4 h-4" />
                </Link>
              </MagneticButton>
              <Link
                href="/dashboard"
                className="inline-flex items-center gap-2 px-4 py-2.5 rounded-lg bg-[#101421] border border-slate-700 hover:border-slate-500 text-[#F8FAFC] text-sm font-medium transition"
              >
                Dashboard
              </Link>
              <a
                href={INVITE_URL}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center px-3 py-2.5 text-sm text-[#94A3B8] hover:text-[#F8FAFC] transition"
              >
                Add to Discord
              </a>
            </div>
          </div>

          {/* Front-and-Center Interactive Terminal Command Runner */}
          <motion.div
            initial={{ opacity: 0, y: 14 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.4, delay: 0.08, ease: [0.16, 1, 0.3, 1] }}
          >
            <TerminalCommandCenter />
          </motion.div>
        </section>

        {/* Function, Discord Permission Bitmask & Command Builder */}
        <section className="max-w-6xl mx-auto px-6 pb-14">
          <InviteCommandBuilder />
        </section>

        {/* Monospace Spec Table + Compact FAQ */}
        <section className="max-w-6xl mx-auto px-6 py-12 border-t border-slate-800/80 grid grid-cols-1 lg:grid-cols-12 gap-10">
          <div className="lg:col-span-7 space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-semibold text-[#F8FAFC]">Verified System Guarantees</h2>
              <Link href="/features" className="text-xs font-mono text-[#22D3EE] hover:underline">
                /features →
              </Link>
            </div>
            <div className="rounded-xl border border-slate-800/90 bg-[#0B0E17] overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-[#101421] text-[#94A3B8] font-mono border-b border-slate-800">
                  <tr>
                    <th className="px-4 py-2.5">Subsystem</th>
                    <th className="px-4 py-2.5">Command</th>
                    <th className="px-4 py-2.5">Guarantee</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {SPEC_ROWS.map((row) => (
                    <tr key={row.subsystem} className="hover:bg-[#101421]/60 transition-colors">
                      <td className="px-4 py-3 font-medium text-[#F8FAFC] whitespace-nowrap">{row.subsystem}</td>
                      <td className="px-4 py-3 font-mono text-[#22D3EE] whitespace-nowrap">{row.command}</td>
                      <td className="px-4 py-3 text-[#94A3B8]">{row.guarantee}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="lg:col-span-5">
            <h2 className="text-lg font-semibold text-[#F8FAFC] mb-4">FAQ</h2>
            <div className="divide-y divide-slate-800/80 border-y border-slate-800/80">
              {FAQS.map((item, idx) => {
                const isOpen = openFaq === idx;
                return (
                  <div key={item.q}>
                    <button
                      type="button"
                      onClick={() => setOpenFaq(isOpen ? null : idx)}
                      className="w-full py-3.5 flex items-center justify-between gap-3 text-left"
                    >
                      <span className="text-xs sm:text-sm font-medium text-[#F8FAFC]">{item.q}</span>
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
                          <p className="pb-3.5 text-xs text-[#94A3B8] leading-relaxed">{item.a}</p>
                        </motion.div>
                      )}
                    </AnimatePresence>
                  </div>
                );
              })}
            </div>
          </div>
        </section>
      </main>

      <footer className="border-t border-slate-800/80 py-7 text-xs text-[#94A3B8]">
        <div className="max-w-6xl mx-auto px-6 flex flex-col sm:flex-row items-center justify-between gap-3 font-mono">
          <span>KROVEX Security • Owner-Only Control Plane</span>
          <div className="flex items-center gap-5">
            <Link href="/owner" className="hover:text-[#F8FAFC]">/owner</Link>
            <Link href="/features" className="hover:text-[#F8FAFC]">/features</Link>
            <Link href="/docs" className="hover:text-[#F8FAFC]">/docs</Link>
            <Link href="/dashboard" className="hover:text-[#22D3EE]">/dashboard</Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
