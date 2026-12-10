import { PublicNavbar } from "@/components/PublicNavbar";
import { ScrollReveal } from "@/components/ScrollReveal";
import { SpotlightCard } from "@/components/SpotlightCard";
import { LiquidButton } from "@/components/LiquidButton";

export default function DocsPage() {
  return (
    <div className="min-h-screen bg-[#F5F7FB] cyber-grid">
      <PublicNavbar />
      <main className="max-w-4xl mx-auto px-6 py-14 space-y-8">
        <div>
          <span className="text-xs font-semibold uppercase tracking-wider text-[#4F46E5]">
            Documentation
          </span>
          <h1 className="text-3xl font-extrabold text-[#172033] mt-2">
            Setup & Security Operations Guide
          </h1>
        </div>

        <ScrollReveal>
          <SpotlightCard className="p-6 space-y-3">
            <h2 className="text-lg font-bold text-[#172033]">1. Least-Privilege Permissions</h2>
            <p className="text-sm text-[#5B6475]">
              KROVEX invites without Administrator (bitmask <code className="text-[#4F46E5]">1374690864374</code>).
              After inviting, drag KROVEX&apos;s highest role above moderator/member roles in{" "}
              <strong className="text-[#172033]">Server Settings → Roles</strong> so quarantine, timeout, and
              role-protection actions can enforce hierarchy properly.
            </p>
          </SpotlightCard>
        </ScrollReveal>

        <ScrollReveal delay={0.05}>
          <SpotlightCard className="p-6 space-y-3">
            <h2 className="text-lg font-bold text-[#172033]">2. Essential Security Commands</h2>
            <ul className="text-sm text-[#5B6475] space-y-2 font-mono">
              <li><span className="text-[#4F46E5]">/security status</span> — View active protection modules</li>
              <li><span className="text-[#4F46E5]">!securitylevel &lt;0-4&gt;</span> — Configure containment level</li>
              <li><span className="text-[#4F46E5]">/security lockdown</span> / <span className="text-[#4F46E5]">/security unlockdown</span> — Safe overwrite-restoring lock</li>
              <li><span className="text-[#4F46E5]">!securityincident &lt;view|ack|close&gt; &lt;id&gt;</span> — Manage incident lifecycle</li>
              <li><span className="text-[#4F46E5]">!vault snapshot</span> / <span className="text-[#4F46E5]">!vault diff</span> — Capture &amp; preview structure changes</li>
            </ul>
          </SpotlightCard>
        </ScrollReveal>

        <ScrollReveal delay={0.1}>
          <SpotlightCard className="p-6 space-y-3">
            <h2 className="text-lg font-bold text-[#172033]">3. Owner-Only Dashboard Access</h2>
            <p className="text-sm text-[#5B6475]">
              To prevent compromised moderator or admin accounts from disabling protections, the KROVEX Web
              Dashboard enforces strict <strong className="text-[#172033]">Discord Server Owner</strong>{" "}
              verification (<code className="text-[#4F46E5]">guild.owner == true</code>).
            </p>
          </SpotlightCard>
        </ScrollReveal>

        <ScrollReveal delay={0.15}>
          <SpotlightCard className="p-6 space-y-4">
            <h2 className="text-lg font-bold text-[#172033]">4. Dashboard Login / “No servers” Troubleshooting</h2>
            <ul className="text-sm text-[#5B6475] space-y-2 list-disc pl-5">
              <li><strong className="text-[#172033]">Login loops back:</strong> retry in a fresh tab/hard refresh. KROVEX uses a secure session fallback for browsers that block cross-site cookies.</li>
              <li><strong className="text-[#172033]">No servers shown:</strong> the dashboard only lists servers where you are the verified Discord <strong className="text-[#172033]">Server Owner</strong> (admin/mod is not enough).</li>
              <li><strong className="text-[#172033]">Bot not added:</strong> invite KROVEX to the server you own, then click “Check again”.</li>
              <li><strong className="text-[#172033]">Wrong account:</strong> sign out and log in with the Discord account that owns the server.</li>
            </ul>
            <div className="flex flex-wrap gap-3 pt-1">
              <LiquidButton href="/dashboard" size="sm">Open Dashboard</LiquidButton>
              <LiquidButton href="/support" variant="secondary" size="sm">Get Support</LiquidButton>
            </div>
          </SpotlightCard>
        </ScrollReveal>
      </main>
    </div>
  );
}
