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
      <div className="flex items-center gap-3 border-b border-slate-200 pb-5 mb-6">
        <Filter className="w-6 h-6 text-[#4F46E5]" />
        <h1 className="text-xl font-bold text-[#172033]">Anti-Spam &amp; Phishing Allowlist</h1>
      </div>

      {err && <div className="mb-4 rounded-xl bg-[#EF4444]/10 border border-[#EF4444]/40 px-4 py-3 text-sm text-[#EF4444]">{err}</div>}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="rounded-xl bg-[#EEF1F7] border border-slate-200 p-6">
          <h2 className="text-sm font-semibold text-[#4F46E5] mb-4">Per-Guild Domain Allowlist</h2>
          <div className="flex gap-2 mb-4">
            <input
              value={domainInput}
              onChange={(e) => setDomainInput(e.target.value)}
              placeholder="e.g. partner-site.org"
              className="flex-1 px-3 py-2 rounded-lg bg-[#FFFFFF] border border-slate-300 text-sm text-[#172033]"
            />
            <button
              onClick={() => mutateAllowlist("add", domainInput)}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-[#6D5CE7] hover:bg-[#5B4BD8] text-xs font-semibold text-white cursor-pointer"
            >
              <Plus className="w-4 h-4" /> Add
            </button>
          </div>
          <div className="space-y-2">
            {allowlist.map((d) => (
              <div key={d} className="flex items-center justify-between px-3 py-2 rounded-lg bg-[#FFFFFF] border border-slate-200 text-xs">
                <span className="font-mono text-[#172033]">{d}</span>
                <button
                  onClick={() => mutateAllowlist("remove", d)}
                  className="text-[#EF4444] hover:text-red-700 cursor-pointer"
                  aria-label={`Remove ${d}`}
                >
                  <Trash2 className="w-4 h-4" />
                </button>
              </div>
            ))}
            {allowlist.length === 0 && <p className="text-xs text-[#5B6475]">No custom allowlisted domains.</p>}
          </div>
        </div>

        <div className="rounded-xl bg-[#EEF1F7] border border-slate-200 p-6">
          <h2 className="text-sm font-semibold text-[#4F46E5] mb-4">Recent AutoMod Violations</h2>
          <div className="space-y-2 max-h-80 overflow-auto text-xs">
            {violations.slice(0, 12).map((v, idx) => (
              <div key={idx} className="p-3 rounded-lg bg-[#FFFFFF] border border-slate-200">
                <div className="font-semibold text-[#172033]">{v.rule_type}</div>
                <div className="text-[#5B6475] mt-0.5">{v.action_taken}</div>
              </div>
            ))}
            {violations.length === 0 && <p className="text-[#5B6475]">No recent AutoMod violations.</p>}
          </div>
        </div>
      </div>
    </DashboardShell>
  );
}
