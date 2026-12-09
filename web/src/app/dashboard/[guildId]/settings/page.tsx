"use client";

import { useCallback, useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { Settings, Plus, Trash2 } from "lucide-react";
import { AuthUser, apiFetch } from "@/lib/api";
import { DashboardShell } from "@/components/DashboardShell";

interface WhitelistData {
  whitelist_users: string[];
  whitelist_roles: string[];
  log_channel_id: string;
  roles: Array<{ id: string; name: string }>;
  channels: Array<{ id: string; name: string }>;
}

export default function SecuritySettingsPage() {
  const { guildId } = useParams<{ guildId: string }>();
  const [data, setData] = useState<WhitelistData | null>(null);
  const [csrfToken, setCsrfToken] = useState("");
  const [userInput, setUserInput] = useState("");
  const [roleInput, setRoleInput] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  const load = useCallback(async () => {
    const r = await apiFetch<WhitelistData>(`/api/guilds/${guildId}/security/whitelist`);
    if (r.ok && r.data) {
      setData(r.data);
      setErr(null);
    } else {
      setErr(r.error || "Unable to load exemptions.");
    }
  }, [guildId]);

  useEffect(() => {
    apiFetch<AuthUser>("/api/auth/me").then((r) => {
      if (r.ok && r.data?.csrf_token) setCsrfToken(r.data.csrf_token);
    });
    load();
  }, [load]);

  async function mutate(body: Record<string, any>) {
    setMsg(null);
    const res = await apiFetch(`/api/guilds/${guildId}/security/whitelist`, {
      method: "POST",
      headers: csrfToken ? { "X-CSRF-Token": csrfToken } : {},
      body: JSON.stringify(body),
    });
    if (res.ok) {
      setUserInput("");
      setRoleInput("");
      setMsg("Security exemptions updated.");
      await load();
    } else {
      setErr(res.error || "Update failed.");
    }
  }

  return (
    <DashboardShell guildId={guildId}>
      <div className="flex items-center gap-3 border-b border-slate-200 pb-5 mb-6">
        <Settings className="w-6 h-6 text-[#6D5CE7]" />
        <h1 className="text-xl font-bold text-[#172033]">Settings &amp; Exemptions</h1>
      </div>

      {err && <div className="mb-4 rounded-xl bg-[#EF4444]/10 border border-[#EF4444]/40 px-4 py-3 text-sm text-[#EF4444]">{err}</div>}
      {msg && <div className="mb-4 rounded-xl bg-[#22C55E]/10 border border-[#22C55E]/40 px-4 py-3 text-sm text-[#15803D]">{msg}</div>}

      {data && (
        <div className="space-y-6">
          <div className="rounded-xl bg-[#EEF1F7] border border-slate-200 p-6">
            <h2 className="text-sm font-semibold text-[#4F46E5] mb-3">Security Log Channel</h2>
            <select
              value={data.log_channel_id}
              onChange={(e) => mutate({ action: "set_log_channel", channel_id: e.target.value || null })}
              className="w-full sm:w-80 px-3 py-2 rounded-lg bg-[#FFFFFF] border border-slate-300 text-sm text-[#172033]"
            >
              <option value="">Disabled (No Alert Channel)</option>
              {data.channels.map((c) => (
                <option key={c.id} value={c.id}>
                  #{c.name} ({c.id})
                </option>
              ))}
            </select>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="rounded-xl bg-[#EEF1F7] border border-slate-200 p-6">
              <h2 className="text-sm font-semibold text-[#4F46E5] mb-4">Trusted Users (Whitelist)</h2>
              <div className="flex gap-2 mb-4">
                <input
                  value={userInput}
                  onChange={(e) => setUserInput(e.target.value)}
                  placeholder="Discord User ID"
                  className="flex-1 px-3 py-2 rounded-lg bg-[#FFFFFF] border border-slate-300 text-sm text-[#172033]"
                />
                <button
                  onClick={() => userInput && mutate({ action: "add_user", user_id: userInput.trim() })}
                  className="inline-flex items-center gap-1 px-4 py-2 rounded-lg bg-[#6D5CE7] text-xs font-semibold text-white cursor-pointer"
                >
                  <Plus className="w-4 h-4" /> Add
                </button>
              </div>
              <div className="space-y-2 text-xs">
                {data.whitelist_users.map((uid) => (
                  <div key={uid} className="flex items-center justify-between px-3 py-2 rounded-lg bg-[#FFFFFF] border border-slate-200">
                    <span className="font-mono text-[#172033]">{uid}</span>
                    <button onClick={() => mutate({ action: "remove_user", user_id: uid })} className="text-[#EF4444] cursor-pointer">
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                ))}
                {data.whitelist_users.length === 0 && <p className="text-[#5B6475]">No trusted users configured.</p>}
              </div>
            </div>

            <div className="rounded-xl bg-[#EEF1F7] border border-slate-200 p-6">
              <h2 className="text-sm font-semibold text-[#4F46E5] mb-4">Whitelisted Roles</h2>
              <div className="flex gap-2 mb-4">
                <select
                  value={roleInput}
                  onChange={(e) => setRoleInput(e.target.value)}
                  className="flex-1 px-3 py-2 rounded-lg bg-[#FFFFFF] border border-slate-300 text-sm text-[#172033]"
                >
                  <option value="">Select a Role...</option>
                  {data.roles.map((r) => (
                    <option key={r.id} value={r.id}>
                      @{r.name}
                    </option>
                  ))}
                </select>
                <button
                  onClick={() => roleInput && mutate({ action: "add_role", role_id: roleInput })}
                  className="inline-flex items-center gap-1 px-4 py-2 rounded-lg bg-[#6D5CE7] text-xs font-semibold text-white cursor-pointer"
                >
                  <Plus className="w-4 h-4" /> Add
                </button>
              </div>
              <div className="space-y-2 text-xs">
                {data.whitelist_roles.map((rid) => {
                  const roleObj = data.roles.find((r) => r.id === rid);
                  return (
                    <div key={rid} className="flex items-center justify-between px-3 py-2 rounded-lg bg-[#FFFFFF] border border-slate-200">
                      <span className="text-[#172033]">{roleObj ? `@${roleObj.name}` : rid}</span>
                      <button onClick={() => mutate({ action: "remove_role", role_id: rid })} className="text-[#EF4444] cursor-pointer">
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </div>
                  );
                })}
                {data.whitelist_roles.length === 0 && <p className="text-[#5B6475]">No whitelisted roles configured.</p>}
              </div>
            </div>
          </div>
        </div>
      )}
    </DashboardShell>
  );
}
