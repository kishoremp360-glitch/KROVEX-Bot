import Link from "next/link";
import { PublicNavbar } from "@/components/PublicNavbar";
import { SpotlightCard } from "@/components/SpotlightCard";
import { ScrollReveal } from "@/components/ScrollReveal";
import { FEATURES_DATA } from "@/lib/featuresData";
import { ArrowRight, Lock, CheckCircle2 } from "lucide-react";

export default function FeaturesPage() {
  return (
    <div className="min-h-screen bg-[#080A12] cyber-grid">
      <PublicNavbar />
      <main className="max-w-6xl mx-auto px-6 py-14">
        <div className="flex flex-col md:flex-row md:items-end justify-between gap-4 mb-10">
          <div>
            <span className="text-xs font-semibold uppercase tracking-wider text-[#22D3EE]">
              Separate Feature Pages • Server Owner Control
            </span>
            <h1 className="text-3xl sm:text-4xl font-extrabold text-[#F8FAFC] mt-2">
              Choose a Feature to Activate &amp; Set Permissions
            </h1>
            <p className="text-[#94A3B8] mt-3 max-w-2xl">
              Open any feature below to activate it for your Discord server, customize exact Discord permissions,
              and copy its commands. Only verified Server Owners (<code className="text-[#22D3EE]">guild.owner === true</code>) can modify server settings.
            </p>
          </div>
          <div className="flex flex-wrap gap-2.5 shrink-0">
            <Link
              href="/commands"
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-[#101421] border border-slate-700 text-xs font-semibold text-[#F8FAFC] hover:border-[#22D3EE] transition"
            >
              All Commands <ArrowRight className="w-3.5 h-3.5" />
            </Link>
            <Link
              href="/dashboard"
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-[#8B5CF6] hover:bg-[#7C3AED] text-xs font-semibold text-white transition"
            >
              <Lock className="w-3.5 h-3.5" /> Server Dashboard
            </Link>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
          {FEATURES_DATA.map((f, idx) => (
            <ScrollReveal key={f.slug} delay={idx * 0.03}>
              <Link href={`/features/${f.slug}`} className="block group h-full">
                <SpotlightCard className="p-6 h-full rounded-xl border border-slate-800/90 bg-[#0D111C] group-hover:border-[#8B5CF6]/60 transition flex flex-col justify-between">
                  <div>
                    <div className="flex items-center justify-between gap-2 mb-3">
                      <span className="text-[11px] font-mono px-2.5 py-0.5 rounded-full bg-[#101421] border border-slate-800 text-[#22D3EE]">
                        {f.badge}
                      </span>
                      <span className="text-[11px] font-mono text-[#94A3B8]">
                        {f.permissions.length} perms
                      </span>
                    </div>
                    <h2 className="text-lg font-bold text-[#F8FAFC] mb-2">{f.name}</h2>
                    <p className="text-xs sm:text-sm text-[#94A3B8] leading-relaxed mb-4">
                      {f.shortDesc}
                    </p>
                    <ul className="space-y-1.5 text-xs text-[#94A3B8] mb-5">
                      {f.highlights.slice(0, 2).map((h) => (
                        <li key={h} className="flex items-start gap-1.5">
                          <CheckCircle2 className="w-3.5 h-3.5 text-[#22C55E] shrink-0 mt-0.5" />
                          <span>{h}</span>
                        </li>
                      ))}
                    </ul>
                  </div>

                  <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#22D3EE] group-hover:translate-x-1 transition-transform">
                    Configure Settings &amp; Punishments <ArrowRight className="w-3.5 h-3.5" />
                  </span>
                </SpotlightCard>
              </Link>
            </ScrollReveal>
          ))}
        </div>
      </main>
    </div>
  );
}
