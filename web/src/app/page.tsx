"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { Shield, Lock, Radar, Database, Music, ArrowRight, CheckCircle2, AlertCircle } from "lucide-react";
import { API_BASE, INVITE_URL, apiFetch } from "@/lib/api";

export default function HomePage() {
  const [apiOnline, setApiOnline] = useState<boolean | null>(null);

  useEffect(() => {
    apiFetch<{ status: string }>("/health").then((res) => {
      setApiOnline(res.ok);
    });
  }, []);

  const features = [
    {
      icon: Shield,
      title: "Anti-Nuke Engine (Levels 0–4)",
      desc: "Audit-log correlated protection against mass channel/role deletions, dangerous permission escalation, and rogue webhooks.",
    },
    {
      icon: Radar,
      title: "Composite Anti-Raid & Lockdown",
      desc: "Multi-signal join risk scoring with safe channel-overwrite backups and automatic 15-minute lockdown recovery.",
    },
    {
      icon: Lock,
      title: "Zero-Day Phishing & AutoMod",
      desc: "Detects Unicode homoglyphs, punycode lookalikes, shortened scam URLs, dangerous attachments, and message-edit bypasses.",
    },
    {
      icon: Database,
      title: "Vault Disaster Recovery",
      desc: "Fernet AES-128-CBC + SHA-256 encrypted backups with fail-closed startup recovery and guild structure snapshots.",
    },
    {
      icon: Music,
      title: "Isolated All-in-One Architecture",
      desc: "Music V2 (Lavalink + FFmpeg), Moderation, Appeals, Tickets, and Economy run independently from Security.",
    },
  ];

  return (
    <div className="min-h-screen flex flex-col">
      <header className="border-b border-zinc-800/80 bg-[#09090B]/90 backdrop-blur sticky top-0 z-20">
        <div className="max-w-6xl mx-auto px-6 h-16 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <span className="h-3 w-3 rounded-full bg-[#8B5CF6] shadow-[0_0_12px_#8B5CF6]" />
            <span className="font-bold tracking-wider text-lg text-white">KROVEX</span>
            <span className="text-xs px-2 py-0.5 rounded-full bg-zinc-900 border border-zinc-800 text-[#22D3EE]">
              Security V3
            </span>
          </div>
          <nav className="flex items-center gap-4 text-sm">
            <a
              href={INVITE_URL}
              target="_blank"
              rel="noreferrer"
              className="text-zinc-300 hover:text-white transition"
            >
              Invite Bot
            </a>
            <Link
              href="/dashboard"
              className="px-4 py-2 rounded-lg bg-[#8B5CF6] hover:bg-[#7C3AED] text-white font-medium transition"
            >
              Open Dashboard
            </Link>
          </nav>
        </div>
      </header>

      <main className="flex-1">
        <section className="max-w-6xl mx-auto px-6 py-20 text-center">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-zinc-900 border border-zinc-800 text-xs mb-6">
            {apiOnline === null ? (
              <span className="text-zinc-400">Checking Render API status...</span>
            ) : apiOnline ? (
              <span className="inline-flex items-center gap-1.5 text-[#22C55E]">
                <CheckCircle2 className="w-3.5 h-3.5" /> Render API Online ({API_BASE})
              </span>
            ) : (
              <span className="inline-flex items-center gap-1.5 text-[#EF4444]">
                <AlertCircle className="w-3.5 h-3.5" /> API Offline / CORS Check Needed
              </span>
            )}
          </div>

          <h1 className="text-4xl sm:text-6xl font-extrabold tracking-tight text-white mb-6">
            Enterprise Discord{" "}
            <span className="text-transparent bg-clip-text bg-gradient-to-r from-[#8B5CF6] to-[#22D3EE]">
              Security Platform
            </span>
          </h1>
          <p className="max-w-2xl mx-auto text-zinc-400 text-lg mb-10">
            Prevention, Detection, Safe Containment, Encrypted Recovery, and Live Verification —
            built for public communities without sacrificing least-privilege safety.
          </p>

          <div className="flex flex-wrap items-center justify-center gap-4">
            <a
              href={`${API_BASE}/login`}
              className="inline-flex items-center gap-2 px-6 py-3 rounded-xl bg-[#8B5CF6] hover:bg-[#7C3AED] text-white font-semibold transition"
            >
              Login with Discord <ArrowRight className="w-4 h-4" />
            </a>
            <Link
              href="/dashboard"
              className="inline-flex items-center gap-2 px-6 py-3 rounded-xl bg-zinc-900 hover:bg-zinc-800 border border-zinc-700 text-zinc-100 font-semibold transition"
            >
              Manage Servers
            </Link>
          </div>
        </section>

        <section className="max-w-6xl mx-auto px-6 pb-20 grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
          {features.map((f) => (
            <div
              key={f.title}
              className="rounded-2xl bg-[#18181B] border border-zinc-800 p-6 hover:border-[#8B5CF6]/60 transition"
            >
              <f.icon className="w-6 h-6 text-[#22D3EE] mb-4" />
              <h3 className="text-lg font-semibold text-white mb-2">{f.title}</h3>
              <p className="text-sm text-zinc-400 leading-relaxed">{f.desc}</p>
            </div>
          ))}
        </section>
      </main>
    </div>
  );
}
