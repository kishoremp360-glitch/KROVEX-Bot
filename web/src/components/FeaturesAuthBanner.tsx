"use client";

import { useEffect, useState } from "react";
import { CheckCircle2, Lock, LogIn } from "lucide-react";
import { API_BASE, AuthUser, GuildSummary, apiFetch } from "@/lib/api";

export function FeaturesAuthBanner() {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [ownedCount, setOwnedCount] = useState<number>(0);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function load() {
      const me = await apiFetch<AuthUser>("/api/auth/me");
      if (me.ok && me.data) {
        setUser(me.data);
        const gRes = await apiFetch<{ guilds: GuildSummary[] }>("/api/auth/guilds");
        if (gRes.ok && gRes.data) {
          setOwnedCount((gRes.data.guilds || []).filter((g) => Boolean(g.owner)).length);
        }
      }
      setLoading(false);
    }
    load();
  }, []);

  if (loading) {
    return (
      <div className="mb-8 rounded-xl border border-slate-800/70 bg-[#101421]/60 px-5 py-3.5 text-xs text-[#94A3B8]">
        Checking Discord Server Owner session...
      </div>
    );
  }

  if (!user) {
    return (
      <div className="mb-8 rounded-xl border border-[#8B5CF6]/40 bg-[#101421]/90 px-5 py-4 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-lg bg-[#8B5CF6]/15 border border-[#8B5CF6]/40 flex items-center justify-center text-[#C4B5FD] shrink-0">
            <Lock className="w-4 h-4" />
          </div>
          <div>
            <div className="text-sm font-semibold text-[#F8FAFC]">
              Sign in with Discord to activate &amp; change feature settings
            </div>
            <div className="text-xs text-[#94A3B8]">
              Only verified Discord Server Owners (<code className="text-[#22D3EE]">guild.owner === true</code>) can modify server features.
            </div>
          </div>
        </div>
        <a
          href={`${API_BASE}/login?redirect=/features`}
          className="inline-flex items-center gap-2 px-4 py-2.5 rounded-lg bg-[#8B5CF6] hover:bg-[#7C3AED] text-white text-xs font-semibold transition shrink-0"
        >
          <LogIn className="w-3.5 h-3.5" /> Login with Discord
        </a>
      </div>
    );
  }

  return (
    <div className="mb-8 rounded-xl border border-[#22C55E]/35 bg-[#101421]/85 px-5 py-3.5 flex flex-wrap items-center justify-between gap-3">
      <div className="flex items-center gap-2.5 text-xs text-[#F8FAFC]">
        <CheckCircle2 className="w-4 h-4 text-[#22C55E] shrink-0" />
        <span>
          Signed in as <strong>{user.username}</strong> •{" "}
          <span className="text-[#22D3EE]">{ownedCount} owned server(s)</span> ready — open any feature below to change its settings &amp; punishments.
        </span>
      </div>
    </div>
  );
}
