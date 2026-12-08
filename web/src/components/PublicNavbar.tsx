"use client";

import { useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { motion, AnimatePresence, useScroll, useSpring } from "framer-motion";
import { Menu, X } from "lucide-react";
import { INVITE_URL } from "@/lib/api";
import { KrovexEmblemReveal } from "@/components/KrovexEmblemReveal";

const LINKS = [
  { href: "/", label: "Home" },
  { href: "/features", label: "Features" },
  { href: "/docs", label: "Docs" },
  { href: "/support", label: "Support" },
];

export function PublicNavbar() {
  const pathname = usePathname();
  const [mobileOpen, setMobileOpen] = useState(false);
  const { scrollYProgress } = useScroll();
  const scaleX = useSpring(scrollYProgress, { stiffness: 220, damping: 32, restDelta: 0.001 });

  return (
    <header className="border-b border-slate-800/80 bg-[#080A12]/85 backdrop-blur-md sticky top-0 z-30">
      <motion.div
        style={{ scaleX }}
        className="h-[2px] origin-left bg-gradient-to-r from-[#8B5CF6] via-[#22D3EE] to-[#22C55E]"
      />
      <div className="max-w-6xl mx-auto px-6 h-16 flex items-center justify-between gap-4">
        <Link href="/" className="flex items-center gap-2.5 group">
          <div className="relative flex items-center justify-center">
            <KrovexEmblemReveal size={24} />
          </div>
          <span className="font-bold tracking-wider text-base text-[#F8FAFC]">KROVEX</span>
          <span className="text-[11px] px-2 py-0.5 rounded bg-[#171D2E] border border-slate-700/60 text-[#22D3EE] font-medium">
            SECURITY
          </span>
        </Link>

        <nav className="hidden md:flex items-center gap-1.5 text-sm bg-[#101421]/80 border border-slate-800/80 rounded-xl p-1">
          {LINKS.map((l) => {
            const active = pathname === l.href;
            return (
              <Link
                key={l.href}
                href={l.href}
                className={`relative px-3.5 py-1.5 rounded-lg transition-colors ${
                  active ? "text-[#F8FAFC] font-semibold" : "text-[#94A3B8] hover:text-[#F8FAFC]"
                }`}
              >
                {active && (
                  <motion.span
                    layoutId="nav-active-pill"
                    transition={{ type: "spring", stiffness: 380, damping: 30 }}
                    className="absolute inset-0 rounded-lg bg-[#171D2E] border border-[#8B5CF6]/45 -z-10"
                  />
                )}
                {l.label}
              </Link>
            );
          })}
        </nav>

        <div className="flex items-center gap-2.5 text-sm">
          <a
            href={INVITE_URL}
            target="_blank"
            rel="noreferrer"
            className="hidden sm:inline-flex px-3.5 py-1.5 rounded-lg border border-slate-700 text-[#F8FAFC] hover:border-[#22D3EE] transition"
          >
            Add to Discord
          </a>
          <Link
            href="/dashboard"
            className="px-4 py-1.5 rounded-lg bg-[#8B5CF6] hover:bg-[#7C3AED] text-white font-medium transition shadow-[0_0_18px_rgba(139,92,246,0.3)]"
          >
            Dashboard
          </Link>
          <button
            type="button"
            aria-label="Toggle navigation menu"
            onClick={() => setMobileOpen((prev) => !prev)}
            className="md:hidden p-2 rounded-lg border border-slate-800 text-[#94A3B8] hover:text-[#F8FAFC]"
          >
            {mobileOpen ? <X className="w-4 h-4" /> : <Menu className="w-4 h-4" />}
          </button>
        </div>
      </div>

      <AnimatePresence>
        {mobileOpen && (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: "auto", opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.2 }}
            className="md:hidden overflow-hidden border-t border-slate-800/80 bg-[#0B0F1A]"
          >
            <div className="px-6 py-4 flex flex-col gap-2 text-sm">
              {LINKS.map((l) => {
                const active = pathname === l.href;
                return (
                  <Link
                    key={l.href}
                    href={l.href}
                    onClick={() => setMobileOpen(false)}
                    className={`px-3 py-2 rounded-lg ${
                      active ? "bg-[#171D2E] text-[#22D3EE] font-semibold" : "text-[#94A3B8] hover:text-[#F8FAFC]"
                    }`}
                  >
                    {l.label}
                  </Link>
                );
              })}
              <a
                href={INVITE_URL}
                target="_blank"
                rel="noreferrer"
                className="mt-1 px-3 py-2 rounded-lg border border-slate-700 text-[#F8FAFC] text-center"
              >
                Add to Discord
              </a>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </header>
  );
}
