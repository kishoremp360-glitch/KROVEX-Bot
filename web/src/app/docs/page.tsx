import { PublicNavbar } from "@/components/PublicNavbar";
import { ScrollReveal } from "@/components/ScrollReveal";
import { SpotlightCard } from "@/components/SpotlightCard";

export default function DocsPage() {
  return (
    <div className="min-h-screen bg-[#080A12] cyber-grid">
      <PublicNavbar />
      <main className="max-w-4xl mx-auto px-6 py-14 space-y-8">
        <div>
          <span className="text-xs font-semibold uppercase tracking-wider text-[#22D3EE]">
            Documentation
          </span>
          <h1 className="text-3xl font-extrabold text-[#F8FAFC] mt-2">
            Setup & Security Operations Guide
          </h1>
        </div>

        <ScrollReveal>
          <SpotlightCard className="p-6 space-y-3">
            <h2 className="text-lg font-bold text-[#F8FAFC]">1. Least-Privilege Permissions</h2>
            <p className="text-sm text-[#94A3B8]">
              KROVEX invites without Administrator (bitmask <code className="text-[#22D3EE]">1374690864374</code>).
              After inviting, drag KROVEX&apos;s highest role above moderator/member roles in{" "}
              <strong className="text-[#F8FAFC]">Server Settings → Roles</strong> so quarantine, timeout, and
              role-protection actions can enforce hierarchy properly.
            </p>
          </SpotlightCard>
        </ScrollReveal>

        <ScrollReveal delay={0.05}>
          <SpotlightCard className="p-6 space-y-3">
            <h2 className="text-lg font-bold text-[#F8FAFC]">2. Essential Security Commands</h2>
            <ul className="text-sm text-[#94A3B8] space-y-2 font-mono">
              <li><span className="text-[#22D3EE]">/security status</span> — View active protection modules</li>
              <li><span className="text-[#22D3EE]">!securitylevel &lt;0-4&gt;</span> — Configure containment level</li>
              <li><span className="text-[#22D3EE]">/security lockdown</span> / <span className="text-[#22D3EE]">/security unlockdown</span> — Safe overwrite-restoring lock</li>
              <li><span className="text-[#22D3EE]">!securityincident &lt;view|ack|close&gt; &lt;id&gt;</span> — Manage incident lifecycle</li>
              <li><span className="text-[#22D3EE]">!vault snapshot</span> / <span className="text-[#22D3EE]">!vault diff</span> — Capture &amp; preview structure changes</li>
            </ul>
          </SpotlightCard>
        </ScrollReveal>

        <ScrollReveal delay={0.1}>
          <SpotlightCard className="p-6 space-y-3">
            <h2 className="text-lg font-bold text-[#F8FAFC]">3. Owner-Only Dashboard Access</h2>
            <p className="text-sm text-[#94A3B8]">
              To prevent compromised moderator or admin accounts from disabling protections, the KROVEX Web
              Dashboard enforces strict <strong className="text-[#F8FAFC]">Discord Server Owner</strong>{" "}
              verification (<code className="text-[#22D3EE]">guild.owner == true</code>).
            </p>
          </SpotlightCard>
        </ScrollReveal>
      </main>
    </div>
  );
}
