"use client";

import { useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { motion, AnimatePresence } from "framer-motion";
import { AuthUser, apiFetch } from "@/lib/api";
import {
  ShieldCheck,
  ShieldAlert,
  Radar,
  Filter,
  AlertOctagon,
  Database,
  Activity,
  Settings,
  Layers,
  ArrowLeft,
  LogOut,
  Menu,
  X,
  Lock,
} from "lucide-react";

export function DashboardShell({
  guildId,
  children,
}: {
  guildId: string;
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const [drawerOpen, setDrawerOpen] = useState(false);

  async function handleLogout() {
    const me = await apiFetch<AuthUser>("/api/auth/me");
    const csrf = me.data?.csrf_token;
    await apiFetch("/logout", {
      method: "POST",
      headers: csrf ? { "X-CSRF-Token": csrf } : {},
    });
    router.push("/");
  }

  const navItems = [
    { href: `/dashboard/${guildId}`, label: "Overview", icon: ShieldCheck },
    { href: `/dashboard/${guildId}/antinuke`, label: "Anti-Nuke", icon: ShieldAlert },
    { href: `/dashboard/${guildId}/antiraid`, label: "Anti-Raid", icon: Radar },
    { href: `/dashboard/${guildId}/antispam`, label: "Anti-Spam & Phishing", icon: Filter },
    { href: `/dashboard/${guildId}/incidents`, label: "Incident Center", icon: AlertOctagon },
    { href: `/dashboard/${guildId}/integrity`, label: "Server Integrity", icon: Database },
    { href: `/dashboard/${guildId}/activity`, label: "Staff Activity", icon: Activity },
    { href: `/dashboard/${guildId}/settings`, label: "Settings & Exemptions", icon: Settings },
    { href: `/dashboard/${guildId}/modules`, label: "All-in-One Modules", icon: Layers },
  ];

  const navContent = (
    <div className="flex flex-col h-full bg-[#101421] border-r border-slate-800/80 w-60 p-4">
      <div className="flex items-center justify-between mb-6 px-2">
        <span className="font-bold tracking-wider text-sm text-[#F8FAFC]">KROVEX SOC</span>
        <span className="text-[10px] px-2 py-0.5 rounded bg-[#8B5CF6]/20 text-[#8B5CF6] font-semibold inline-flex items-center gap-1">
          <Lock className="w-2.5 h-2.5" /> OWNER
        </span>
      </div>

      <nav className="space-y-1 flex-1">
        {navItems.map((item) => {
          const active = pathname === item.href;
          return (
            <Link
              key={item.href}
              href={item.href}
              onClick={() => setDrawerOpen(false)}
              className={`relative flex items-center gap-2.5 px-3 py-2.5 rounded-lg text-sm font-medium transition ${
                active
                  ? "text-[#F8FAFC]"
                  : "text-[#94A3B8] hover:text-[#F8FAFC] hover:bg-[#171D2E]/50"
              }`}
            >
              {active && (
                <motion.span
                  layoutId="soc-nav-active"
                  transition={{ type: "spring", stiffness: 380, damping: 30 }}
                  className="absolute inset-0 rounded-lg bg-[#171D2E] border-l-2 border-[#8B5CF6] -z-10"
                />
              )}
              <item.icon className={`w-4 h-4 shrink-0 ${active ? "text-[#22D3EE]" : ""}`} />
              <span className="truncate">{item.label}</span>
            </Link>
          );
        })}
      </nav>

      <div className="mt-4 space-y-2">
        <Link
          href="/dashboard"
          className="flex items-center gap-2 px-3 py-2 rounded-lg text-xs text-[#94A3B8] hover:text-[#F8FAFC] border border-slate-800 hover:border-slate-700"
        >
          <ArrowLeft className="w-3.5 h-3.5" /> Switch Server
        </Link>
        <button
          onClick={handleLogout}
          className="w-full flex items-center gap-2 px-3 py-2 rounded-lg text-xs text-[#EF4444] hover:bg-[#EF4444]/10 border border-slate-800 cursor-pointer"
        >
          <LogOut className="w-3.5 h-3.5" /> Logout
        </button>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex bg-[#080A12] cyber-grid">
      <aside className="hidden lg:block shrink-0">{navContent}</aside>

      <AnimatePresence>
        {drawerOpen && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.18 }}
            className="fixed inset-0 z-40 lg:hidden flex"
          >
            <motion.div
              initial={{ x: -240 }}
              animate={{ x: 0 }}
              exit={{ x: -240 }}
              transition={{ duration: 0.22, ease: [0.16, 1, 0.3, 1] }}
              className="relative z-10 h-full"
            >
              {navContent}
            </motion.div>
            <div
              className="flex-1 bg-black/60 backdrop-blur-sm"
              onClick={() => setDrawerOpen(false)}
            />
            <button
              onClick={() => setDrawerOpen(false)}
              className="absolute top-4 right-4 z-20 p-2 rounded-lg bg-[#171D2E] text-[#F8FAFC]"
              aria-label="Close navigation"
            >
              <X className="w-5 h-5" />
            </button>
          </motion.div>
        )}
      </AnimatePresence>

      <div className="flex-1 min-w-0 flex flex-col">
        <div className="lg:hidden h-14 px-4 border-b border-slate-800 bg-[#101421] flex items-center justify-between">
          <button
            onClick={() => setDrawerOpen(true)}
            className="p-2 rounded-lg text-[#F8FAFC] hover:bg-[#171D2E]"
            aria-label="Open navigation"
          >
            <Menu className="w-5 h-5" />
          </button>
          <span className="text-xs font-mono text-[#22D3EE]">Guild {guildId}</span>
        </div>
        <main className="flex-1 p-5 sm:p-8 max-w-6xl w-full mx-auto">{children}</main>
      </div>
    </div>
  );
}
