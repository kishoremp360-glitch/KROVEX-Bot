"use client";

import { useCallback, useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { motion, AnimatePresence } from "framer-motion";
import {
  Layers,
  Ticket,
  TrendingUp,
  Coins,
  ShoppingBag,
  Gamepad2,
  RefreshCw,
  Music,
  Gift,
  UserPlus,
  Tags,
  ScrollText,
  Star,
  Mic,
  Heart,
  Search,
  X,
  ChevronDown,
} from "lucide-react";
import { apiFetch } from "@/lib/api";
import { DashboardShell } from "@/components/DashboardShell";
import { DashboardSkeleton } from "@/components/DashboardSkeleton";
import { SpotlightCard } from "@/components/SpotlightCard";

type ModuleCategory = "All" | "Community" | "Engagement" | "Audio & Voice" | "Utilities";

const MODULE_DEFS = [
  { key: "tickets", label: "Tickets", category: "Community" as const, icon: Ticket, desc: "Support panel & open ticket telemetry" },
  { key: "giveaways", label: "Giveaways", category: "Community" as const, icon: Gift, desc: "Automated giveaway scheduler & persistent views" },
  { key: "welcome", label: "Welcome & Onboarding", category: "Community" as const, icon: UserPlus, desc: "Member welcome embeds & onboarding flows" },
  { key: "reactionroles", label: "Reaction Roles", category: "Community" as const, icon: Tags, desc: "Self-assignable role panels" },
  { key: "leveling", label: "Leveling", category: "Engagement" as const, icon: TrendingUp, desc: "Member XP & rank card progression" },
  { key: "economy", label: "Economy", category: "Engagement" as const, icon: Coins, desc: "Server currency & ledger summary" },
  { key: "shop", label: "Shop", category: "Engagement" as const, icon: ShoppingBag, desc: "Configured store items & prices" },
  { key: "minigames", label: "Minigames", category: "Engagement" as const, icon: Gamepad2, desc: "Interactive minigame activity" },
  { key: "starboard", label: "Starboard", category: "Engagement" as const, icon: Star, desc: "Community-starred message highlights" },
  { key: "social", label: "Social & Interactions", category: "Engagement" as const, icon: Heart, desc: "49 anime & social interaction commands" },
  { key: "music", label: "Music V2 (Lavalink)", category: "Audio & Voice" as const, icon: Music, desc: "Lag-free Lavalink v4 + FFmpeg audio playback" },
  { key: "ownervc", label: "Voice & OwnerVC", category: "Audio & Voice" as const, icon: Mic, desc: "Temporary & owner-managed voice channels" },
  { key: "logging", label: "Logging Ecosystem", category: "Utilities" as const, icon: ScrollText, desc: "Message edits/deletes, joins/leaves & audit trail" },
];

const CATEGORIES: ModuleCategory[] = ["All", "Community", "Engagement", "Audio & Voice", "Utilities"];

export default function AllInOneModulesPage() {
  const { guildId } = useParams<{ guildId: string }>();
  const [data, setData] = useState<Record<string, any> | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [category, setCategory] = useState<ModuleCategory>("All");
  const [search, setSearch] = useState("");
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});

  const load = useCallback(async () => {
    setIsRefreshing(true);
    try {
      const r = await apiFetch<Record<string, any>>(`/api/guilds/${guildId}/modules`);
      if (r.ok && r.data) {
        setData(r.data);
        setErr(null);
      } else {
        setErr(r.error || "Unable to load module summaries.");
      }
    } finally {
      setIsRefreshing(false);
    }
  }, [guildId]);

  useEffect(() => {
    load();
  }, [load]);

  const query = search.trim().toLowerCase();
  const visibleModules = MODULE_DEFS.filter((m) => {
    const matchesCategory = category === "All" || m.category === category;
    const matchesSearch =
      !query ||
      m.label.toLowerCase().includes(query) ||
      m.desc.toLowerCase().includes(query) ||
      m.category.toLowerCase().includes(query);
    return matchesCategory && matchesSearch;
  });

  return (
    <DashboardShell guildId={guildId}>
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 pb-5 mb-6">
        <div className="flex items-center gap-3">
          <Layers className="w-6 h-6 text-[#22D3EE]" />
          <div>
            <h1 className="text-xl font-bold text-[#F8FAFC]">All-in-One Server Modules</h1>
            <p className="text-xs text-[#94A3B8]">
              13 isolated multipurpose subsystems running alongside KROVEX Security
            </p>
          </div>
        </div>
        <motion.button
          whileTap={{ scale: 0.96 }}
          onClick={load}
          disabled={isRefreshing}
          className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-[#171D2E] border border-slate-700 text-xs text-[#F8FAFC] hover:border-[#22D3EE] cursor-pointer transition disabled:opacity-60"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${isRefreshing ? "animate-spin text-[#22D3EE]" : ""}`} />
          {isRefreshing ? "Refreshing..." : "Refresh"}
        </motion.button>
      </div>

      {/* Animated Category Filter Pills + Search */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-6">
        <div className="flex flex-wrap gap-1.5">
          {CATEGORIES.map((cat) => {
            const active = category === cat;
            const count =
              cat === "All"
                ? MODULE_DEFS.length
                : MODULE_DEFS.filter((m) => m.category === cat).length;
            return (
              <button
                key={cat}
                type="button"
                onClick={() => setCategory(cat)}
                className={`relative inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-medium transition z-10 cursor-pointer ${
                  active
                    ? "text-white"
                    : "bg-[#101421] border border-slate-800 text-[#94A3B8] hover:text-[#F8FAFC]"
                }`}
              >
                {active && (
                  <motion.span
                    layoutId="modules-filter-pill"
                    transition={{ type: "spring", stiffness: 380, damping: 30 }}
                    className="absolute inset-0 rounded-lg bg-[#8B5CF6] -z-10"
                  />
                )}
                <span>{cat}</span>
                <span
                  className={`text-[10px] font-mono px-1.5 py-0.2 rounded ${
                    active ? "bg-white/20 text-white" : "bg-[#171D2E] text-[#94A3B8]"
                  }`}
                >
                  {count}
                </span>
              </button>
            );
          })}
        </div>

        <div className="relative w-full sm:w-64">
          <Search className="w-3.5 h-3.5 text-[#94A3B8] absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search modules..."
            className="w-full pl-8 pr-8 py-1.5 rounded-lg bg-[#101421] border border-slate-800 text-xs text-[#F8FAFC] placeholder:text-[#64748B] focus:outline-none focus:border-[#22D3EE] transition"
          />
          <AnimatePresence>
            {search && (
              <motion.button
                type="button"
                initial={{ opacity: 0, scale: 0.8 }}
                animate={{ opacity: 1, scale: 1 }}
                exit={{ opacity: 0, scale: 0.8 }}
                onClick={() => setSearch("")}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 text-[#94A3B8] hover:text-[#F8FAFC] cursor-pointer"
                aria-label="Clear search"
              >
                <X className="w-3.5 h-3.5" />
              </motion.button>
            )}
          </AnimatePresence>
        </div>
      </div>

      {err && (
        <div className="mb-4 rounded-xl bg-[#EF4444]/10 border border-[#EF4444]/40 px-4 py-3 text-sm text-[#EF4444]">
          {err}
        </div>
      )}

      {!data ? (
        <DashboardSkeleton rows={4} />
      ) : visibleModules.length === 0 ? (
        <motion.div
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          className="rounded-xl bg-[#171D2E] border border-slate-800 p-8 text-center space-y-2"
        >
          <p className="text-sm font-semibold text-[#F8FAFC]">No modules match your filter</p>
          <p className="text-xs text-[#94A3B8]">
            Try clearing your search or switching back to &quot;All&quot; categories.
          </p>
          <button
            type="button"
            onClick={() => {
              setCategory("All");
              setSearch("");
            }}
            className="mt-2 inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#8B5CF6] text-xs font-medium text-white hover:bg-[#7C3AED] transition cursor-pointer"
          >
            Reset filters
          </button>
        </motion.div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          <AnimatePresence mode="popLayout">
            {visibleModules.map((c, idx) => {
              const mod = data[c.key] || {};
              const entries = Object.entries(mod);
              const isExpanded = !!expanded[c.key];
              const displayedEntries = isExpanded ? entries : entries.slice(0, 6);
              return (
                <motion.div
                  key={c.key}
                  layout
                  initial={{ opacity: 0, y: 12 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, scale: 0.96 }}
                  transition={{ duration: 0.22, delay: idx * 0.025 }}
                  whileHover={{ y: -3 }}
                >
                  <SpotlightCard className="rounded-xl bg-[#171D2E] border border-slate-800 p-5 space-y-4 h-full">
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2.5">
                        <motion.div
                          whileHover={{ rotate: 6, scale: 1.08 }}
                          transition={{ type: "spring", stiffness: 400, damping: 20 }}
                          className="w-9 h-9 rounded-lg bg-[#101421] border border-slate-800 flex items-center justify-center text-[#8B5CF6]"
                        >
                          <c.icon className="w-4 h-4" />
                        </motion.div>
                        <div>
                          <h2 className="text-base font-bold text-[#F8FAFC]">{c.label}</h2>
                          <p className="text-[11px] text-[#94A3B8]">{c.desc}</p>
                        </div>
                      </div>
                      <span className="inline-flex items-center gap-1.5 text-[11px] font-mono px-2 py-0.5 rounded bg-[#101421] text-[#22D3EE]">
                        <span className="w-1.5 h-1.5 rounded-full bg-[#22D3EE] animate-pulse" />
                        {entries.length > 0 ? `${entries.length} fields` : c.category}
                      </span>
                    </div>

                    {entries.length === 0 ? (
                      <div className="rounded-lg bg-[#101421] border border-slate-800/80 p-3 text-xs text-[#94A3B8]">
                        Active in bot — run its Discord commands to populate server telemetry.
                      </div>
                    ) : (
                      <div className="space-y-2.5">
                        <div className="grid grid-cols-2 gap-2.5">
                          {displayedEntries.map(([k, v]) => (
                            <motion.div
                              key={k}
                              initial={{ opacity: 0, scale: 0.97 }}
                              animate={{ opacity: 1, scale: 1 }}
                              transition={{ duration: 0.15 }}
                              className="rounded-lg bg-[#101421] border border-slate-800/80 px-3 py-2"
                            >
                              <div className="text-[10px] font-mono uppercase text-[#94A3B8] truncate">
                                {k.replace(/_/g, " ")}
                              </div>
                              <div className="text-xs font-semibold text-[#F8FAFC] mt-0.5 truncate">
                                {typeof v === "object" ? JSON.stringify(v) : String(v)}
                              </div>
                            </motion.div>
                          ))}
                        </div>
                        {entries.length > 6 && (
                          <button
                            type="button"
                            onClick={() =>
                              setExpanded((prev) => ({ ...prev, [c.key]: !prev[c.key] }))
                            }
                            className="inline-flex items-center gap-1 text-[11px] font-medium text-[#22D3EE] hover:text-[#67E8F9] transition cursor-pointer"
                          >
                            <ChevronDown
                              className={`w-3.5 h-3.5 transition-transform duration-200 ${
                                isExpanded ? "rotate-180" : ""
                              }`}
                            />
                            {isExpanded ? "Show less" : `Show ${entries.length - 6} more fields`}
                          </button>
                        )}
                      </div>
                    )}
                  </SpotlightCard>
                </motion.div>
              );
            })}
          </AnimatePresence>
        </div>
      )}
    </DashboardShell>
  );
}
