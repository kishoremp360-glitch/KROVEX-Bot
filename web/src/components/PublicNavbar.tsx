"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Shield } from "lucide-react";
import { INVITE_URL } from "@/lib/api";

const LINKS = [
  { href: "/", label: "Home" },
  { href: "/features", label: "Features" },
  { href: "/docs", label: "Docs" },
  { href: "/support", label: "Support" },
];

export function PublicNavbar() {
  const pathname = usePathname();
  return (
    <header className="border-b border-slate-800/80 bg-[#080A12]/85 backdrop-blur-md sticky top-0 z-30">
      <div className="max-w-6xl mx-auto px-6 h-16 flex items-center justify-between gap-4">
        <Link href="/" className="flex items-center gap-2.5">
          <Shield className="w-5 h-5 text-[#8B5CF6]" />
          <span className="font-bold tracking-wider text-base text-[#F8FAFC]">KROVEX</span>
          <span className="text-[11px] px-2 py-0.5 rounded bg-[#171D2E] border border-slate-700/60 text-[#22D3EE] font-medium">
            SECURITY
          </span>
        </Link>

        <nav className="hidden md:flex items-center gap-6 text-sm">
          {LINKS.map((l) => {
            const active = pathname === l.href;
            return (
              <Link
                key={l.href}
                href={l.href}
                className={`transition ${
                  active ? "text-[#22D3EE] font-semibold" : "text-[#94A3B8] hover:text-[#F8FAFC]"
                }`}
              >
                {l.label}
              </Link>
            );
          })}
        </nav>

        <div className="flex items-center gap-3 text-sm">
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
        </div>
      </div>
    </header>
  );
}
