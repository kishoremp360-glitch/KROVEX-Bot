import Link from "next/link";
import { PublicNavbar } from "@/components/PublicNavbar";

export default function NotFound() {
  return (
    <div className="min-h-screen bg-[#F5F7FB] cyber-grid flex flex-col">
      <PublicNavbar />
      <main className="flex-1 flex items-center justify-center px-6 py-16">
        <div className="max-w-md w-full text-center rounded-3xl border border-slate-200 bg-white/90 backdrop-blur p-10 shadow-sm">
          <p className="text-xs font-bold uppercase tracking-[0.18em] text-violet-700">404</p>
          <h1 className="mt-3 text-3xl font-bold text-[#172033]">Page not found</h1>
          <p className="mt-3 text-sm leading-6 text-[#5B6475]">The page you’re looking for doesn’t exist or was moved.</p>
          <div className="mt-6 flex flex-wrap items-center justify-center gap-3">
            <Link href="/" className="inline-flex items-center rounded-xl bg-[#5B4BD8] px-4 py-2.5 text-sm font-semibold text-white hover:bg-[#4F3FC6] transition">Go home</Link>
            <Link href="/features" className="inline-flex items-center rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold text-[#172033] hover:border-violet-300 transition">View features</Link>
          </div>
        </div>
      </main>
    </div>
  );
}
