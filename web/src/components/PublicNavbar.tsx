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
  { href: "/commands", label: "Commands" },
  { href: "/owner", label: "Owner Portal" },
  { href: "/docs", label: "Docs" },
  { href: "/support", label: "Support" },
];

export function PublicNavbar() {
  const pathname = usePathname();
  const [mobileOpen, setMobileOpen] = useState(false);
  const { scrollYProgress } = useScroll();
  const scaleX = useSpring(scrollYProgress, { stiffness: 240, damping: 32, restDelta: 0.001 });

  return (
    <header className="border-b border-slate-800/80 bg-[#080A12]/90 backdrop-blur-md sticky top-0 z-30">
      <motion.div
        style={{ scaleX }}
        className="h-[1.5px] origin-left bg-gradient-to-r from-[#8B5CF6] to-[#22D3EE]"
      />
      <div className="max-w-6xl mx-auto px-6 h-14 flex items-center justify-between gap-4">
        <div className="flex items-center gap-8">
          <Link href="/" className="flex items-center gap-2 text-[#F8FAFC] hover:opacity-90 transition">
            <KrovexEmblemReveal size={20} />
            <span className="font-semibold tracking-tight text-sm">KROVEX</span>
          </Link>

          <nav className="hidden md:flex items-center gap-1 text-[13px]">
            {LINKS.map((l) => {
              const active = pathname === l.href;
              return (
                <Link
                  key={l.href}
                  href={l.href}
                  className={`relative px-3 py-1.5 rounded-md transition-colors z-10 ${
                    active
                      ? "text-[#F8FAFC] font-medium"
                      : "text-[#94A3B8] hover:text-[#F8FAFC]"
                  }`}
                >
                  {active && (
                    <motion.span
                      layoutId="nav-active-pill"
                      transition={{ type: "spring", stiffness: 380, damping: 30 }}
                      className="absolute inset-0 rounded-md bg-slate-800/80 border border-slate-700/60 -z-10"
                    />
                  )}
                  {l.label}
                </Link>
              );
            })}
          </nav>
        </div>

        <div className="flex items-center gap-2.5 text-[13px]">
          <a
            href={INVITE_URL}
            target="_blank"
            rel="noreferrer"
            className="hidden sm:inline-flex px-3 py-1.5 rounded-md text-[#94A3B8] hover:text-[#F8FAFC] transition"
          >
            Add to Discord
          </a>
          <Link
            href="/dashboard"
            className="px-3.5 py-1.5 rounded-md bg-[#F8FAFC] hover:bg-slate-200 text-[#080A12] font-medium transition"
          >
            Owner Dashboard
          </Link>
          <button
            type="button"
            aria-label="Toggle navigation menu"
            onClick={() => setMobileOpen((prev) => !prev)}
            className="md:hidden p-1.5 rounded-md border border-slate-800 text-[#94A3B8] hover:text-[#F8FAFC]"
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
            transition={{ duration: 0.18 }}
            className="md:hidden overflow-hidden border-t border-slate-800/80 bg-[#0B0E17]"
          >
            <div className="px-6 py-3 flex flex-col gap-1 text-sm">
              {LINKS.map((l) => {
                const active = pathname === l.href;
                return (
                  <Link
                    key={l.href}
                    href={l.href}
                    onClick={() => setMobileOpen(false)}
                    className={`px-3 py-2 rounded-md ${
                      active ? "bg-slate-800/80 text-[#F8FAFC] font-medium" : "text-[#94A3B8] hover:text-[#F8FAFC]"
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
                className="mt-1 px-3 py-2 rounded-md border border-slate-800 text-[#F8FAFC] text-center"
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
