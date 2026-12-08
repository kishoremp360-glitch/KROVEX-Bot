import { PublicNavbar } from "@/components/PublicNavbar";
import { ScrollReveal } from "@/components/ScrollReveal";
import { SpotlightCard } from "@/components/SpotlightCard";
import { INVITE_URL } from "@/lib/api";

export default function SupportPage() {
  return (
    <div className="min-h-screen bg-[#080A12] cyber-grid">
      <PublicNavbar />
      <main className="max-w-4xl mx-auto px-6 py-14 space-y-6">
        <div>
          <span className="text-xs font-semibold uppercase tracking-wider text-[#22D3EE]">
            Support & Reporting
          </span>
          <h1 className="text-3xl font-extrabold text-[#F8FAFC] mt-2">
            Need Help with KROVEX Security?
          </h1>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          <ScrollReveal>
            <SpotlightCard className="p-6 h-full">
              <h2 className="text-base font-bold text-[#F8FAFC] mb-2">Bug Reports & Security Issues</h2>
              <p className="text-sm text-[#94A3B8] mb-4">
                Report bugs or security findings via GitHub Issues on the official repository. Never post
                Discord tokens, client secrets, or Vault encryption keys in public reports.
              </p>
              <a
                href="https://github.com/kishorerai390/krovex/issues"
                target="_blank"
                rel="noreferrer"
                className="text-sm font-semibold text-[#22D3EE] hover:underline"
              >
                Open GitHub Issues →
              </a>
            </SpotlightCard>
          </ScrollReveal>

          <ScrollReveal delay={0.06}>
            <SpotlightCard className="p-6 h-full">
              <h2 className="text-base font-bold text-[#F8FAFC] mb-2">Bot Permissions & Setup</h2>
              <p className="text-sm text-[#94A3B8] mb-4">
                If KROVEX cannot quarantine or lock channels, run <code className="text-[#22D3EE]">/security audit</code>{" "}
                in Discord or re-invite using the least-privilege OAuth2 link.
              </p>
              <a
                href={INVITE_URL}
                target="_blank"
                rel="noreferrer"
                className="text-sm font-semibold text-[#8B5CF6] hover:underline"
              >
                Invite with Least-Privilege →
              </a>
            </SpotlightCard>
          </ScrollReveal>
        </div>
      </main>
    </div>
  );
}
