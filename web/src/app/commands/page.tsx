"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import { motion, AnimatePresence } from "framer-motion";
import { Check, Copy, Search, Terminal, ArrowRight, Lock } from "lucide-react";
import { PublicNavbar } from "@/components/PublicNavbar";
import { LiquidTabs } from "@/components/LiquidTabs";

import { ALL_COMMANDS, COMMAND_CATEGORIES, type CommandDef } from "@/lib/commandsData";

export default function CommandsPage() {
  const [selectedCat, setSelectedCat] = useState<(typeof COMMAND_CATEGORIES)[number]>("All");
  const [query, setQuery] = useState("");
  const [copiedCmd, setCopiedCmd] = useState<string | null>(null);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return ALL_COMMANDS.filter((item) => {
      if (selectedCat !== "All" && item.category !== selectedCat) return false;
      if (!q) return true;
      return (
        item.cmd.toLowerCase().includes(q) ||
        item.desc.toLowerCase().includes(q) ||
        item.category.toLowerCase().includes(q)
      );
    });
  }, [selectedCat, query]);

  const copyCommand = (cmd: string) => {
    navigator.clipboard?.writeText(cmd);
    setCopiedCmd(cmd);
    window.setTimeout(() => setCopiedCmd(null), 1400);
  };

  return (
    <div className="min-h-screen flex flex-col bg-[#F5F7FB] text-[#172033] cyber-grid">
      <PublicNavbar />

      <main className="flex-1 max-w-6xl w-full mx-auto px-6 py-12 space-y-8">
        <div className="flex flex-col md:flex-row md:items-end justify-between gap-4 border-b border-slate-200/80 pb-6">
          <div>
            <div className="inline-flex items-center gap-1.5 text-xs font-mono text-[#4F46E5] uppercase mb-2">
              <Terminal className="w-3.5 h-3.5" /> Commands Directory
            </div>
            <h1 className="text-3xl sm:text-4xl font-bold text-[#172033]">
              All KROVEX Discord Commands
            </h1>
            <p className="text-sm text-[#5B6475] mt-2">
              Search by command or category, then copy and run directly inside your Discord server.
            </p>
            <p className="text-[11px] text-[#64748B] mt-2">Command catalog is maintained in <code className="font-mono">web/src/lib/commandsData.ts</code> (keep in sync with bot commands).</p>
          </div>
          <Link
            href="/features"
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-[#6D5CE7] hover:bg-[#5B4BD8] text-white text-xs font-semibold transition shrink-0"
          >
            <Lock className="w-3.5 h-3.5" /> Activate &amp; Set Permissions <ArrowRight className="w-3.5 h-3.5" />
          </Link>
        </div>

        {/* Search & Category Filters */}
        <div className="flex flex-col lg:flex-row gap-4 lg:items-center justify-between">
          <LiquidTabs
            items={COMMAND_CATEGORIES.map((cat) => ({ id: cat, label: cat }))}
            value={selectedCat}
            onChange={setSelectedCat}
            layoutId="commands-cat-pill"
            size="sm"
            className="max-w-full"
          />

          <div className="relative w-full lg:w-72">
            <Search className="w-4 h-4 text-[#5B6475] absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search commands..."
              className="w-full pl-9 pr-3 py-2 rounded-lg bg-[#FFFFFF] border border-slate-200 text-xs text-[#172033] placeholder:text-slate-500 focus:outline-none focus:border-[#4F46E5]"
            />
          </div>
        </div>

        {/* Commands List */}
        <div className="rounded-xl border border-slate-200 bg-[#FFFFFF] divide-y divide-slate-200/80 overflow-hidden">
          <AnimatePresence initial={false}>
            {filtered.map((item) => (
              <motion.div
                key={item.cmd}
                layout
                initial={{ opacity: 0, y: 4 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -4 }}
                transition={{ duration: 0.16 }}
                className="px-5 py-3.5 flex flex-wrap items-center justify-between gap-3 hover:bg-[#FFFFFF]/60 transition-colors"
              >
              <div className="min-w-0 space-y-0.5">
                <div className="flex flex-wrap items-center gap-2">
                  <code className="text-xs sm:text-sm font-mono text-[#4F46E5]">{item.cmd}</code>
                  <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-[#EEF1F7] text-[#5B6475]">
                    {item.category}
                  </span>
                </div>
                <p className="text-xs text-[#5B6475]">{item.desc}</p>
                <div className="text-[11px] font-mono text-slate-500">Requires: {item.perm}</div>
              </div>
              <button
                type="button"
                onClick={() => copyCommand(item.cmd)}
                className="shrink-0 inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#EEF1F7] border border-slate-300 text-xs text-[#172033] hover:border-[#4F46E5] transition"
              >
                {copiedCmd === item.cmd ? (
                  <>
                    <Check className="w-3.5 h-3.5 text-[#15803D]" /> Copied
                  </>
                ) : (
                  <>
                    <Copy className="w-3.5 h-3.5" /> Copy
                  </>
                )}
              </button>
            </motion.div>
            ))}
          </AnimatePresence>
          {filtered.length === 0 && (
            <div className="p-8 text-center text-sm text-[#5B6475]">
              No commands match &quot;{query}&quot;.
            </div>
          )}
        </div>
      </main>
    </div>
  );
}
