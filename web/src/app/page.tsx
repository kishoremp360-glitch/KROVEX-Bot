"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { motion, AnimatePresence } from "framer-motion";
import {
  ArrowRight,
  CheckCircle2,
  AlertCircle,
  Activity,
  ChevronDown,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import { API_BASE, INVITE_URL, apiFetch } from "@/lib/api";
import { PublicNavbar } from "@/components/PublicNavbar";
import { CyberCanvas } from "@/components/CyberCanvas";
import { ScrambleText } from "@/components/ScrambleText";
import { ShieldCoreCanvas } from "@/components/ShieldCoreCanvas";
import { ThreatHudSimulator } from "@/components/ThreatHudSimulator";
import { SecurityTopology } from "@/components/SecurityTopology";
import { LockdownVisualizer } from "@/components/LockdownVisualizer";
import { MagneticButton } from "@/components/MagneticButton";

const TICKER_ITEMS = [
  "ANTI-NUKE LEVELS 0–4",
  "AUDIT-LOG CORRELATION",
  "FERNET AES-128-CBC",
  "SHA-256 VAULT INTEGRITY",
  "LEAST-PRIVILEGE (NO ADMIN BIT)",
  "JOINGATE 0–100 RISK SCORE",
  "HOMOGLYPH & PUNYCODE SCAN",
  "OWNER-ONLY OAUTH2",
];

const FAQS = [
  {
    q: "Why does KROVEX restrict the web dashboard to Server Owners only?",
    a: "If a moderator or administrator account is compromised, an attacker must not be able to disable anti-nuke or whitelist themselves via the web dashboard. KROVEX verifies guild.owner === true via Discord OAuth2.",
  },
  {
    q: "Does KROVEX require Discord Administrator permission?",
    a: "No. KROVEX invites with least-privilege permissions (bitmask 1374690864374, Administrator = false). Just place KROVEX's role above member and moderator roles.",
  },
  {
    q: "Will /security unlockdown break my read-only #rules or #announcements channels?",
    a: "No. Before locking any channel, KROVEX backs up each channel's existing @everyone send_messages overwrite in SQLite and restores the exact prior state on unlockdown.",
  },
  {
    q: "How are backups and structure snapshots protected?",
    a: "Vault database backups use Fernet AES-128-CBC + HMAC-SHA256 encryption with SHA-256 verification and fail-closed startup recovery. Structure snapshots run delta checks every 6 hours.",
  },
];

export default function HomePage() {
  const [apiOnline, setApiOnline] = useState<boolean | null>(null);
  const [threatMode, setThreatMode] = useState(false);
  const [openFaq, setOpenFaq] = useState<number | null>(0);

  useEffect(() => {
    apiFetch<{ status: string }>("/health").then((res) => {
      setApiOnline(res.ok);
    });
  }, []);

  return (
    <div className="min-h-screen flex flex-col relative cyber-grid bg-[#080A12]">
      <CyberCanvas />
      <div className="pointer-events-none fixed inset-0 overflow-hidden -z-10">
        <div className="animate-float-slow absolute -top-32 left-1/4 w-96 h-96 rounded-full bg-[#8B5CF6]/16 blur-[130px]" />
        <div className="animate-float-slow absolute top-1/3 right-1/6 w-80 h-80 rounded-full bg-[#22D3EE]/12 blur-[130px]" />
      </div>

      <PublicNavbar />

      <main className="flex-1">
        {/* Open Asymmetric Hero with Interactive 3D Shield Core */}
        <section className="max-w-6xl mx-auto px-6 pt-12 pb-12 lg:pt-16 lg:pb-16">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-center">
            <div className="lg:col-span-7 text-left">
              <motion.div
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.35 }}
                className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-[#101421]/80 border border-slate-800 text-xs mb-6"
              >
                {apiOnline === null ? (
                  <span className="text-[#94A3B8] inline-flex items-center gap-1.5">
                    <Activity className="w-3.5 h-3.5 animate-pulse text-[#22D3EE]" /> Checking Render API...
                  </span>
                ) : apiOnline ? (
                  <span className="inline-flex items-center gap-1.5 text-[#22C55E]">
                    <CheckCircle2 className="w-3.5 h-3.5" /> API Online • krovex-bot.onrender.com
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1.5 text-[#F59E0B]">
                    <AlertCircle className="w-3.5 h-3.5" /> API Waking ({API_BASE})
                  </span>
                )}
              </motion.div>

              <div className="text-xs font-mono tracking-[0.22em] uppercase text-[#22D3EE] mb-3">
                <ScrambleText text="SECURITY V3 // OWNER-ONLY CONTROL PLANE" />
              </div>

              <h1 className="text-4xl sm:text-5xl lg:text-6xl font-bold tracking-tight text-[#F8FAFC] leading-[1.05]">
                Autonomous Discord{" "}
                <span className="bg-gradient-to-r from-[#8B5CF6] via-[#A78BFA] to-[#22D3EE] bg-clip-text text-transparent">
                  Cyber Defense
                </span>
              </h1>

              <p className="mt-5 text-[#94A3B8] text-base sm:text-lg leading-relaxed max-w-xl">
                Audit-log Anti-Nuke, 0–100 Anti-Raid scoring, and Fernet Vault recovery—controlled strictly by the
                verified Discord Server Owner.
              </p>

              <div className="mt-8 flex flex-wrap items-center gap-3.5">
                <MagneticButton>
                  <a
                    href={INVITE_URL}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-2 px-5 py-3 rounded-xl bg-[#8B5CF6] hover:bg-[#7C3AED] hover:-translate-y-0.5 text-white font-semibold transition shadow-[0_0_28px_rgba(139,92,246,0.4)]"
                  >
                    Add to Discord <ArrowRight className="w-4 h-4" />
                  </a>
                </MagneticButton>
                <MagneticButton>
                  <Link
                    href="/dashboard"
                    className="inline-flex items-center gap-2 px-5 py-3 rounded-xl bg-[#101421] border border-slate-700 hover:border-[#22D3EE] hover:-translate-y-0.5 text-[#F8FAFC] font-semibold transition"
                  >
                    Owner Dashboard
                  </Link>
                </MagneticButton>
                <Link
                  href="/features"
                  className="inline-flex items-center gap-1.5 px-3 py-3 text-sm text-[#94A3B8] hover:text-[#22D3EE] transition"
                >
                  All Features <ArrowRight className="w-3.5 h-3.5" />
                </Link>
              </div>
            </div>

            {/* Borderless Floating 3D Shield Core */}
            <div className="lg:col-span-5 flex flex-col items-center">
              <ShieldCoreCanvas
                accent={threatMode ? "#EF4444" : "#22D3EE"}
                threatMode={threatMode}
              />
              <div className="mt-2 flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => setThreatMode(false)}
                  className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-mono border transition ${
                    !threatMode
                      ? "bg-[#171D2E] border-[#22D3EE] text-[#22D3EE]"
                      : "bg-transparent border-slate-800 text-[#94A3B8] hover:text-[#F8FAFC]"
                  }`}
                >
                  <ShieldCheck className="w-3.5 h-3.5" /> Patrol Core
                </button>
                <button
                  type="button"
                  onClick={() => setThreatMode(true)}
                  className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-mono border transition ${
                    threatMode
                      ? "bg-[#EF4444]/15 border-[#EF4444] text-[#EF4444]"
                      : "bg-transparent border-slate-800 text-[#94A3B8] hover:text-[#F8FAFC]"
                  }`}
                >
                  <ShieldAlert className="w-3.5 h-3.5" /> Threat Alert
                </button>
              </div>
            </div>
          </div>
        </section>

        {/* Kinetic Subsystem Marquee */}
        <section className="border-y border-slate-800/70 bg-[#0B0F1A]/70 py-3.5 overflow-hidden">
          <div className="animate-marquee flex items-center gap-8 whitespace-nowrap text-xs font-mono tracking-widest text-[#94A3B8]">
            {[...TICKER_ITEMS, ...TICKER_ITEMS].map((item, idx) => (
              <span key={idx} className="inline-flex items-center gap-8">
                <span className={idx % 2 === 0 ? "text-[#22D3EE]" : "text-[#A78BFA]"}>{item}</span>
                <span className="text-slate-700">◆</span>
              </span>
            ))}
          </div>
        </section>

        {/* Interactive Signal Flow Topology (Borderless Visual Diagram) */}
        <section className="max-w-6xl mx-auto px-6 pt-16 pb-12">
          <div className="text-center mb-6">
            <span className="text-xs font-mono uppercase tracking-widest text-[#8B5CF6]">
              LIVE ARCHITECTURE FLOW
            </span>
            <h2 className="text-2xl sm:text-3xl font-bold text-[#F8FAFC] mt-1">
              Click Any Node to Inspect Signal Routing
            </h2>
          </div>
          <SecurityTopology />
        </section>

        {/* Interactive Radar + Audit Trace Sandbox */}
        <section className="max-w-5xl mx-auto px-6 py-12">
          <div className="text-center mb-7">
            <span className="text-xs font-mono uppercase tracking-widest text-[#22D3EE]">
              INTERACTIVE SANDBOX
            </span>
            <h2 className="text-2xl sm:text-3xl font-bold text-[#F8FAFC] mt-1">
              Test KROVEX Against Real Attack Vectors
            </h2>
          </div>
          <ThreatHudSimulator />
        </section>

        {/* Interactive Channel Overwrite Lockdown Visualizer */}
        <section className="max-w-6xl mx-auto px-6 py-14 border-t border-slate-800/60">
          <LockdownVisualizer />
        </section>

        {/* Compact Interactive FAQ */}
        <section className="max-w-4xl mx-auto px-6 py-14">
          <h2 className="text-2xl font-bold text-[#F8FAFC] text-center mb-7">Frequently Asked Questions</h2>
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
                    <span className="text-sm font-semibold text-[#F8FAFC]">{item.q}</span>
                    <ChevronDown
                      className={`w-4 h-4 text-[#22D3EE] shrink-0 transition-transform duration-200 ${
                        isOpen ? "rotate-180" : ""
                      }`}
                    />
                  </button>
                  <AnimatePresence initial={false}>
                    {isOpen && (
                      <motion.div
                        initial={{ height: 0, opacity: 0 }}
                        animate={{ height: "auto", opacity: 1 }}
                        exit={{ height: 0, opacity: 0 }}
                        transition={{ duration: 0.22 }}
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

      <footer className="border-t border-slate-800/80 py-8 text-center text-xs text-[#94A3B8]">
        <div className="max-w-6xl mx-auto px-6 flex flex-col sm:flex-row items-center justify-between gap-3">
          <span>KROVEX Security • Cyber Void Operations</span>
          <div className="flex items-center gap-5">
            <Link href="/features" className="hover:text-[#F8FAFC]">Features</Link>
            <Link href="/docs" className="hover:text-[#F8FAFC]">Documentation</Link>
            <Link href="/support" className="hover:text-[#F8FAFC]">Support</Link>
            <Link href="/dashboard" className="hover:text-[#22D3EE]">Owner Dashboard</Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
