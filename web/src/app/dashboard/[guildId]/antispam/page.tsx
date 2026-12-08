"use client";

import { useCallback, useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { Filter, Plus, Trash2 } from "lucide-react";
import { AuthUser, SecurityDashboardData, apiFetch } from "@/lib/api";
import { DashboardShell } from "@/components/DashboardShell";

export default function AntiSpamPhishingPage() {
  const { guildId } = useParams<{ guildId: string }>();
  const [allowlist, setAllowlist] = useState<string[]>([]);
  const [violations, setViolations] = useState<Array<Record<string, any>>>([]);
  const [domainInput, setDomainInput] = useState("");
  const [csrfToken, setCsrfToken] = useState("");
  const [err, setErr] = useState<string | null>(null);

  const load = useCallback(async () => {
    const [sec, al] = await Promise.all([
      apiFetch<SecurityDashboardData>(`/api/guilds/${guildId}/security`),
      apiFetch<{ allowlist: string[] }>(`/api/guilds/${guildId}/security/allowlist`),
    ]);
    if (sec.ok && sec.data) setViolations(sec.data.automod_violations || []);
    if (al.ok && al.data) {
      setAllowlist(al.data.allowlist || []);
      setErr(null);
    } else if (!sec.ok) {
      setErr(sec.error || "Access denied.");
    }
  }, [guildId]);

  useEffect(() => {
    apiFetch<AuthUser>("/api/auth/me").then((r) => {
      if (r.ok && r.data?.csrf_token) setCsrfToken(r.data.csrf_token);
    });
    load();
  }, [load]);

  async function mutateAllowlist(action: "add" | "remove", domain: string) {
    const res = await apiFetch<{ allowlist: string[] }>(`/api/guilds/${guildId}/security/allowlist`, {
      method: "POST",
      headers: csrfToken ? { "X-CSRF-Token": csrfToken } : {},
      body: JSON.stringify({ action, domain }),
    });
    if (res.ok && res.data) {
      setAllowlist(res.data.allowlist || []);
      setDomainInput("");
      setErr(null);
    } else {
      setErr(res.error || "Could not update domain allowlist.");
    }
  }

  return (
    <DashboardShell guildId={guildId}>
      <div className="flex items-center gap-3 border-b border-slate-800 pb-5 mb-6">
        <Filter className="w-6 h-6 text-[#22D3EE]" />
        <h1 className="text-xl font-bold text-[#F8FAFC]">Anti-Spam &amp; Phishing Allowlist</h1>
      </div>

      {err && <div className="mb-4 rounded-xl bg-[#EF4444]/10 border border-[#EF4444]/40 px-4 py-3 text-sm text-[#EF4444]">{err}</div>}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="rounded-xl bg-[#171D2E] border border-slate-800 p-6">
          <h2 className="text-sm font-semibold text-[#22D3EE] mb-4">Per-Guild Domain Allowlist</h2>
          <div className="flex gap-2 mb-4">
            <input
              value={domainInput}
              onChange={(e) => setDomainInput(e.target.value)}
              placeholder="e.g. partner-site.org"
              className="flex-1 px-3 py-2 rounded-lg bg-[#101421] border border-slate-700 text-sm text-[#F8FAFC]"
            />
            <button
              onClick={() => mutateAllowlist("add", domainInput)}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-[#8B5CF6] hover:bg-[#7C3AED] text-xs font-semibold text-white cursor-pointer"
            >
              <Plus className="w-4 h-4" /> Add
            </button>
          </div>
          <div className="space-y-2">
            {allowlist.map((d) => (
              <div key={d} className="flex items-center justify-between px-3 py-2 rounded-lg bg-[#101421] border border-slate-800 text-xs">
                <span className="font-mono text-[#F8FAFC]">{d}</span>
                <button
                  onClick={() => mutateAllowlist("remove", d)}
                  className="text-[#EF4444] hover:text-red-300 cursor-pointer"
                  aria-label={`Remove ${d}`}
                >
                  <Trash2 className="w-4 h-4" />
                </button>
              </div>
            ))}
            {allowlist.length === 0 && <p className="text-xs text-[#94A3B8]">No custom allowlisted domains.</p>}
          </div>
        </div>

        <div className="rounded-xl bg-[#171D2E] border border-slate-800 p-6">
          <h2 className="text-sm font-semibold text-[#22D3EE] mb-4">Recent AutoMod Violations</h2>
          <div className="space-y-2 max-h-80 overflow-auto text-xs">
            {violations.slice(0, 12).map((v, idx) => (
              <div key={idx} className="p-3 rounded-lg bg-[#101421] border border-slate-800">
                <div className="font-semibold text-[#F8FAFC]">{v.rule_type}</div>
                <div className="text-[#94A3B8] mt-0.5">{v.action_taken}</div>
              </div>
            ))}
            {violations.length === 0 && <p className="text-[#94A3B8]">No recent AutoMod violations.</p>}
          </div>
        </div>
      </div>
    </DashboardShell>
  );
}
