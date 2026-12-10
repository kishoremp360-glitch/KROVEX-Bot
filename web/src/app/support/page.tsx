import { PublicNavbar } from "@/components/PublicNavbar";
import { ScrollReveal } from "@/components/ScrollReveal";
import { SpotlightCard } from "@/components/SpotlightCard";
import { INVITE_URL } from "@/lib/api";
import { LiquidButton } from "@/components/LiquidButton";

export default function SupportPage() {
  return (
    <div className="min-h-screen bg-[#F5F7FB] cyber-grid">
      <PublicNavbar />
      <main className="max-w-4xl mx-auto px-6 py-14 space-y-6">
        <div>
          <span className="text-xs font-semibold uppercase tracking-wider text-[#4F46E5]">
            Support & Reporting
          </span>
          <h1 className="text-3xl font-extrabold text-[#172033] mt-2">
            Need Help with KROVEX Security?
          </h1>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          <ScrollReveal>
            <SpotlightCard className="p-6 h-full">
              <h2 className="text-base font-bold text-[#172033] mb-2">Bug Reports & Security Issues</h2>
              <p className="text-sm text-[#5B6475] mb-4">
                Report bugs or security findings via GitHub Issues on the official repository. Never post
                Discord tokens, client secrets, or Vault encryption keys in public reports.
              </p>
              <a
                href="https://github.com/kishorerai390/krovex/issues"
                target="_blank"
                rel="noreferrer"
                className="text-sm font-semibold text-[#4F46E5] hover:underline"
              >
                Open GitHub Issues →
              </a>
            </SpotlightCard>
          </ScrollReveal>

          <ScrollReveal delay={0.06}>
            <SpotlightCard className="p-6 h-full">
              <h2 className="text-base font-bold text-[#172033] mb-2">Bot Permissions & Setup</h2>
              <p className="text-sm text-[#5B6475] mb-4">
                If KROVEX cannot quarantine or lock channels, run <code className="text-[#4F46E5]">/security audit</code>{" "}
                in Discord or re-invite using the least-privilege OAuth2 link.
              </p>
              <a
                href={INVITE_URL}
                target="_blank"
                rel="noreferrer"
                className="text-sm font-semibold text-[#6D5CE7] hover:underline"
              >
                Invite with Least-Privilege →
              </a>
            </SpotlightCard>
          </ScrollReveal>
          <ScrollReveal delay={0.12}>
            <SpotlightCard className="p-6 h-full md:col-span-2">
              <h2 className="text-base font-bold text-[#172033] mb-2">Dashboard Login / No Servers</h2>
              <p className="text-sm text-[#5B6475] mb-4">
                If login loops back, retry in a fresh tab/hard refresh. If you see no servers, the dashboard only shows servers where you are the verified Discord <strong className="text-[#172033]">Server Owner</strong>. Make sure KROVEX is invited to that server.
              </p>
              <div className="flex flex-wrap gap-3">
                <LiquidButton href="/dashboard" variant="secondary" size="sm">Open Dashboard</LiquidButton>
                <LiquidButton href="/docs" variant="ghost" size="sm" className="border border-slate-200 bg-white">Read Setup Docs</LiquidButton>
              </div>
            </SpotlightCard>
          </ScrollReveal>
        </div>
      </main>
    </div>
  );
}
