import Link from "next/link";
import { PublicNavbar } from "@/components/PublicNavbar";
import { SpotlightCard } from "@/components/SpotlightCard";
import { ScrollReveal } from "@/components/ScrollReveal";
import { FEATURES_DATA } from "@/lib/featuresData";
import { ArrowRight, Lock, CheckCircle2 } from "lucide-react";

export default function FeaturesPage() {
  return (
    <div className="min-h-screen bg-[#F5F7FB] cyber-grid">
      <PublicNavbar />
      <main className="max-w-6xl mx-auto px-6 py-14">
        <div className="flex flex-col md:flex-row md:items-end justify-between gap-4 mb-10">
          <div>
            <span className="text-xs font-semibold uppercase tracking-wider text-[#4F46E5]">
              Separate Feature Pages • Server Owner Control
            </span>
            <h1 className="text-3xl sm:text-4xl font-extrabold text-[#172033] mt-2">
              Choose a Feature to Activate &amp; Set Permissions
            </h1>
            <p className="text-[#5B6475] mt-3 max-w-2xl">
              Open any feature below to activate it for your Discord server, customize exact Discord permissions,
              and copy its commands. Only verified Server Owners (<code className="text-[#4F46E5]">guild.owner === true</code>) can modify server settings.
            </p>
          </div>
          <div className="flex flex-wrap gap-2.5 shrink-0">
            <Link
              href="/commands"
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-[#FFFFFF] border border-slate-300 text-xs font-semibold text-[#172033] hover:border-[#4F46E5] transition"
            >
              All Commands <ArrowRight className="w-3.5 h-3.5" />
            </Link>
            <Link
              href="/dashboard"
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-[#6D5CE7] hover:bg-[#5B4BD8] text-xs font-semibold text-white transition"
            >
              <Lock className="w-3.5 h-3.5" /> Server Dashboard
            </Link>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
          {FEATURES_DATA.map((f, idx) => (
            <ScrollReveal key={f.slug} delay={idx * 0.03}>
              <Link href={`/features/${f.slug}`} className="block group h-full">
                <SpotlightCard className="p-6 h-full rounded-xl border border-slate-200/90 bg-[#FFFFFF] group-hover:border-[#6D5CE7]/60 transition flex flex-col justify-between">
                  <div>
                    <div className="flex items-center justify-between gap-2 mb-3">
                      <span className="text-[11px] font-mono px-2.5 py-0.5 rounded-full bg-[#FFFFFF] border border-slate-200 text-[#4F46E5]">
                        {f.badge}
                      </span>
                      <span className="text-[11px] font-mono text-[#5B6475]">
                        {f.permissions.length} perms
                      </span>
                    </div>
                    <h2 className="text-lg font-bold text-[#172033] mb-2">{f.name}</h2>
                    <p className="text-xs sm:text-sm text-[#5B6475] leading-relaxed mb-4">
                      {f.shortDesc}
                    </p>
                    <ul className="space-y-1.5 text-xs text-[#5B6475] mb-5">
                      {f.highlights.slice(0, 2).map((h) => (
                        <li key={h} className="flex items-start gap-1.5">
                          <CheckCircle2 className="w-3.5 h-3.5 text-[#15803D] shrink-0 mt-0.5" />
                          <span>{h}</span>
                        </li>
                      ))}
                    </ul>
                  </div>

                  <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#4F46E5] group-hover:translate-x-1 transition-transform">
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
