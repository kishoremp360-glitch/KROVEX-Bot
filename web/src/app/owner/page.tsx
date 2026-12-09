"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { motion } from "framer-motion";
import {
  Lock,
  LogIn,
  Server,
  Shield,
  CheckCircle2,
  ArrowRight,
  AlertCircle,
} from "lucide-react";
import { API_BASE, AuthUser, GuildSummary, apiFetch } from "@/lib/api";
import { PublicNavbar } from "@/components/PublicNavbar";
import { InviteCommandBuilder } from "@/components/InviteCommandBuilder";
import { ScrollReveal } from "@/components/ScrollReveal";

const OWNER_CHECKLIST = [
  {
    step: "01",
    title: "Verify Server Ownership",
    desc: "Sign in with Discord OAuth2. KROVEX grants web access strictly when guild.owner === true.",
  },
  {
    step: "02",
    title: "Select Functions & Permissions",
    desc: "Use the builder below to choose modules and compute a least-privilege OAuth2 bitmask (no Administrator).",
  },
  {
    step: "03",
    title: "Set Bot Role Position",
    desc: "Drag KROVEX above member and moderator roles in Server Settings → Roles, then run /security audit.",
  },
  {
    step: "04",
    title: "Configure Level & Vault",
    desc: "Set !securitylevel 3 (or 2 for non-destructive containment) and verify 6h Vault structure snapshots.",
  },
];

export default function OwnerPortalPage() {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [ownedGuilds, setOwnedGuilds] = useState<GuildSummary[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function loadOwnerSession() {
      setLoading(true);
      const me = await apiFetch<AuthUser>("/api/auth/me");
      if (me.ok && me.data) {
        setUser(me.data);
        const gRes = await apiFetch<{ guilds: GuildSummary[] }>("/api/auth/guilds");
        if (gRes.ok && gRes.data) {
          setOwnedGuilds((gRes.data.guilds || []).filter((g) => Boolean(g.owner)));
        }
      }
      setLoading(false);
    }
    loadOwnerSession();
  }, []);

  return (
    <div className="min-h-screen flex flex-col bg-[#080A12] text-[#F8FAFC]">
      <PublicNavbar />

      <main className="flex-1 max-w-6xl w-full mx-auto px-6 py-12 space-y-12">
        {/* Owner Header & Session Status */}
        <motion.div
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.3, ease: [0.16, 1, 0.3, 1] }}
          className="rounded-xl border border-slate-800/90 bg-[#0D111C] p-6 sm:p-8 flex flex-col lg:flex-row lg:items-center justify-between gap-6"
        >
          <div className="space-y-2 max-w-2xl">
            <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-[#8B5CF6]/15 border border-[#8B5CF6]/40 text-xs font-mono text-[#C4B5FD]">
              <Lock className="w-3.5 h-3.5" /> SERVER OWNER CONTROL CENTER
            </div>
            <h1 className="text-3xl font-semibold tracking-tight text-[#F8FAFC]">
              KROVEX Owner Portal
            </h1>
            <p className="text-sm text-[#94A3B8] leading-relaxed">
              Only verified Discord Server Owners (<code className="text-[#22D3EE]">guild.owner === true</code>)
              can authorize KROVEX, configure permissions, and manage server security consoles. Administrators and
              moderators are blocked from web access.
            </p>
          </div>

          <div className="shrink-0">
            {loading ? (
              <div className="px-4 py-2.5 rounded-lg bg-[#101421] border border-slate-800 text-xs text-[#94A3B8]">
                Checking Discord session...
              </div>
            ) : user ? (
              <div className="rounded-lg bg-[#101421] border border-slate-800 p-4 space-y-2 min-w-[240px]">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs text-[#94A3B8]">Signed in as</span>
                  <span className="inline-flex items-center gap-1 text-xs font-medium text-[#22C55E]">
                    <CheckCircle2 className="w-3.5 h-3.5" /> Verified
                  </span>
                </div>
                <div className="text-sm font-semibold text-[#F8FAFC]">{user.username}</div>
                <Link
                  href="/dashboard"
                  className="inline-flex items-center gap-1.5 text-xs text-[#22D3EE] hover:underline"
                >
                  Open Full Dashboard ({ownedGuilds.length} owned) <ArrowRight className="w-3.5 h-3.5" />
                </Link>
              </div>
            ) : (
              <a
                href={`${API_BASE}/login`}
                className="inline-flex items-center gap-2 px-5 py-3 rounded-lg bg-[#8B5CF6] hover:bg-[#7C3AED] text-white text-sm font-medium transition"
              >
                <LogIn className="w-4 h-4" /> Sign in as Server Owner
              </a>
            )}
          </div>
        </motion.div>

        {/* Owned Servers Quick Access (when signed in) */}
        {user && (
          <section className="space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-semibold text-[#F8FAFC] flex items-center gap-2">
                <Shield className="w-4 h-4 text-[#8B5CF6]" /> Your Owned Discord Servers
              </h2>
              <Link href="/dashboard" className="text-xs text-[#22D3EE] hover:underline">
                View All →
              </Link>
            </div>
            {ownedGuilds.length === 0 ? (
              <div className="rounded-xl border border-slate-800 bg-[#101421] p-5 text-sm text-[#94A3B8] flex items-center gap-2.5">
                <AlertCircle className="w-4 h-4 text-[#F59E0B] shrink-0" />
                No Discord servers found where you are the actual Server Owner.
              </div>
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
                {ownedGuilds.map((g) => (
                  <Link
                    key={g.id}
                    href={`/dashboard/${g.id}`}
                    className="rounded-xl bg-[#101421] border border-slate-800 hover:border-[#8B5CF6] p-4 transition flex items-center justify-between gap-3"
                  >
                    <div className="min-w-0">
                      <div className="font-medium text-sm text-[#F8FAFC] truncate">{g.name}</div>
                      <div className="text-[11px] font-mono text-[#94A3B8] mt-0.5">ID: {g.id}</div>
                    </div>
                    <Server className="w-4 h-4 text-[#22D3EE] shrink-0" />
                  </Link>
                ))}
              </div>
            )}
          </section>
        )}

        {/* Interactive Function, Permission & Command Builder */}
        <section>
          <InviteCommandBuilder />
        </section>

        {/* Owner Setup Checklist */}
        <section className="space-y-5">
          <h2 className="text-xl font-semibold text-[#F8FAFC]">Owner Deployment Checklist</h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 border-t border-l border-slate-800/80">
            {OWNER_CHECKLIST.map((item, idx) => (
              <ScrollReveal
                key={item.step}
                delay={idx * 0.05}
                className="p-5 border-r border-b border-slate-800/80 bg-[#0D111C]"
              >
                <div className="text-xs font-mono text-[#22D3EE] mb-2">{item.step}</div>
                <h3 className="text-sm font-semibold text-[#F8FAFC] mb-1.5">{item.title}</h3>
                <p className="text-xs text-[#94A3B8] leading-relaxed">{item.desc}</p>
              </ScrollReveal>
            ))}
          </div>
        </section>
      </main>
    </div>
  );
}
