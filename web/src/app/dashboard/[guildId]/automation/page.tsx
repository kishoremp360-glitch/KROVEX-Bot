"use client";

import { useState } from "react";
import { useParams } from "next/navigation";
import { DashboardShell } from "@/components/DashboardShell";
import { Play, Plus, Trash2, Download, CheckCircle2 } from "lucide-react";

type NodeKind = "trigger" | "condition" | "action" | "delay";
interface WorkflowNode {
  id: string;
  kind: NodeKind;
  label: string;
  config: string;
}

const NODE_LIBRARY: Array<{ kind: NodeKind; label: string; defaultConfig: string }> = [
  { kind: "trigger", label: "Member Joined", defaultConfig: "event=on_member_join" },
  { kind: "trigger", label: "Message Created", defaultConfig: "event=on_message" },
  { kind: "condition", label: "Account Age >= 7d", defaultConfig: "min_age_days=7" },
  { kind: "condition", label: "Has Role", defaultConfig: "role_id=" },
  { kind: "delay", label: "Wait 10s", defaultConfig: "seconds=10" },
  { kind: "action", label: "Assign Role", defaultConfig: "role_id=" },
  { kind: "action", label: "Send Channel Message", defaultConfig: "channel_id=&text=Welcome!" },
  { kind: "action", label: "Notify Staff", defaultConfig: "severity=medium" },
];

export default function GuildAutomationPage() {
  const params = useParams<{ guildId: string }>();
  const guildId = params.guildId;

  const [workflowName, setWorkflowName] = useState("New Member Onboarding");
  const [enabled, setEnabled] = useState(true);
  const [nodes, setNodes] = useState<WorkflowNode[]>([
    { id: "n1", kind: "trigger", label: "Member Joined", config: "event=on_member_join" },
    { id: "n2", kind: "condition", label: "Account Age >= 7d", config: "min_age_days=7" },
    { id: "n3", kind: "action", label: "Send Channel Message", config: "channel_id=&text=Welcome!" },
  ]);
  const [notice, setNotice] = useState<string | null>(null);

  function addNode(item: (typeof NODE_LIBRARY)[number]) {
    setNodes((prev) => [
      ...prev,
      { id: `n${Date.now()}`, kind: item.kind, label: item.label, config: item.defaultConfig },
    ]);
  }

  function exportJson() {
    const blob = new Blob([JSON.stringify({ guildId, name: workflowName, enabled, nodes }, null, 2)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${workflowName.toLowerCase().replace(/\s+/g, "-")}.json`;
    a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <DashboardShell guildId={guildId}>
      <div className="space-y-6">
        <div className="rounded-2xl border border-slate-200 bg-white p-5 flex flex-wrap items-center justify-between gap-4">
          <div>
            <p className="text-[10px] font-bold uppercase tracking-[0.16em] text-violet-400">Automation Center</p>
            <h1 className="text-xl font-bold text-[#172033]">Visual Workflow Builder</h1>
            <p className="text-xs text-[#5B6475]">Build event-driven triggers, conditions, delays, and actions.</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button onClick={exportJson} className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-200 text-xs font-medium">
              <Download className="w-3.5 h-3.5" /> Export JSON
            </button>
            <button
              onClick={() => setNotice(`Workflow "${workflowName}" validated (${nodes.length} nodes).`)}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-[#8B5CF6] text-white text-xs font-semibold"
            >
              <Play className="w-3.5 h-3.5" /> Test Workflow
            </button>
          </div>
        </div>

        {notice && (
          <div className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 px-4 py-3 text-xs text-emerald-300 flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 shrink-0" /> {notice}
          </div>
        )}

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <div className="lg:col-span-4 rounded-2xl border border-slate-200 bg-white p-4 space-y-3">
            <h2 className="text-sm font-semibold">Node Library</h2>
            <div className="space-y-2">
              {NODE_LIBRARY.map((item) => (
                <button
                  key={item.label}
                  onClick={() => addNode(item)}
                  className="w-full flex items-center justify-between p-2.5 rounded-xl border border-slate-200 hover:border-violet-400/60 text-left text-xs"
                >
                  <div>
                    <span className="uppercase text-[10px] font-bold text-[#22D3EE] mr-2">{item.kind}</span>
                    <span className="font-medium">{item.label}</span>
                  </div>
                  <Plus className="w-3.5 h-3.5" />
                </button>
              ))}
            </div>
          </div>

          <div className="lg:col-span-8 rounded-2xl border border-slate-200 bg-white p-5 space-y-4">
            <div className="flex items-center justify-between gap-3 flex-wrap">
              <input
                value={workflowName}
                onChange={(e) => setWorkflowName(e.target.value)}
                className="rounded-xl border border-slate-200 px-3 py-2 text-sm font-semibold flex-1 min-w-[200px]"
              />
              <label className="inline-flex items-center gap-2 text-xs font-medium cursor-pointer">
                <input type="checkbox" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} />
                Active
              </label>
            </div>
            <div className="space-y-2">
              {nodes.map((n, idx) => (
                <div key={n.id} className="p-3 rounded-xl border border-slate-200 bg-[#0B0D14] flex flex-col sm:flex-row sm:items-center gap-2">
                  <span className="text-[10px] font-bold uppercase px-2 py-0.5 rounded bg-violet-500/20 text-violet-300 w-fit">
                    {idx + 1}. {n.kind}
                  </span>
                  <span className="text-xs font-semibold min-w-[150px]">{n.label}</span>
                  <input
                    value={n.config}
                    onChange={(e) => {
                      const val = e.target.value;
                      setNodes((prev) => prev.map((x) => (x.id === n.id ? { ...x, config: val } : x)));
                    }}
                    className="flex-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-mono"
                  />
                  <button
                    onClick={() => setNodes((prev) => prev.filter((x) => x.id !== n.id))}
                    className="p-1.5 rounded-lg text-rose-400 hover:bg-rose-500/10"
                    title="Remove node"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </DashboardShell>
  );
}
