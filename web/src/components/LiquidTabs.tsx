"use client";

import { motion } from "framer-motion";

export interface LiquidTabItem<T extends string> {
  id: T;
  label: string;
}

export function LiquidTabs<T extends string>({
  items,
  value,
  onChange,
  className = "",
  size = "md",
  layoutId = "liquid-tab-pill",
  tone = "light",
}: {
  items: readonly LiquidTabItem<T>[];
  value: T;
  onChange: (id: T) => void;
  className?: string;
  size?: "sm" | "md";
  layoutId?: string;
  tone?: "light" | "dark";
}) {
  const pad = size === "sm" ? "px-3 py-1.5 text-[11px]" : "px-3.5 py-2 text-xs";
  const shell =
    tone === "dark"
      ? "border-slate-700/80 bg-[#101421]/80"
      : "border-slate-200/80 bg-white/70";
  const idle =
    tone === "dark"
      ? "text-[#94A3B8] hover:text-[#F8FAFC]"
      : "text-[#5B6475] hover:text-[#172033]";
  return (
    <div className={`inline-flex flex-wrap items-center gap-1 rounded-2xl border ${shell} p-1.5 backdrop-blur ${className}`}>
      {items.map((item) => {
        const active = item.id === value;
        return (
          <button
            key={item.id}
            type="button"
            onClick={() => onChange(item.id)}
            aria-pressed={active}
            className={`relative isolate rounded-xl font-semibold transition-colors duration-200 cursor-pointer ${pad} ${
              active ? "text-white" : idle
            }`}
          >
            {active && (
              <motion.span
                layoutId={layoutId}
                transition={{ type: "spring", stiffness: 420, damping: 32, mass: 0.8 }}
                className="absolute inset-0 -z-10 rounded-xl bg-gradient-to-r from-[#6D5CE7] via-[#6D5CE7] to-[#4F8BFF] shadow-[0_8px_20px_rgba(109,92,231,0.35)]"
              >
                <span className="absolute inset-x-2 top-0 h-px bg-white/60 rounded-full" />
                <span className="absolute inset-0 rounded-xl bg-[radial-gradient(circle_at_20%_20%,rgba(255,255,255,0.35),transparent_45%)]" />
              </motion.span>
            )}
            <span className="relative z-10">{item.label}</span>
          </button>
        );
      })}
    </div>
  );
}
