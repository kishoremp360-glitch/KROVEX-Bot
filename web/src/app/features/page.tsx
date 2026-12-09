import Link from "next/link";
import { PublicNavbar } from "@/components/PublicNavbar";
import { SpotlightCard } from "@/components/SpotlightCard";
import { ScrollReveal } from "@/components/ScrollReveal";
import {
  Shield,
  Radar,
  Lock,
  Database,
  AlertOctagon,
  UserCheck,
  Music,
  ScrollText,
  Ticket,
  Trophy,
  Mic,
  ArrowRight,
} from "lucide-react";

const VERIFIED_MODULES = [
  {
    icon: Shield,
    name: "Unbypassable Anti-Nuke (Verified)",
    items: [
      "Audit-log correlated actor & target verification (15s recency window)",
      "Channel & role deletion/creation thresholds + role/member permission escalation",
      "Unauthorized webhook auto-deletion + bot-addition monitoring",
      "Configurable Response Levels 0–4 with owner/bot/whitelist immunity",
    ],
  },
  {
    icon: Radar,
    name: "Composite Anti-Raid & Safe Lockdown (Verified)",
    items: [
      "Composite 0–100 join risk score (account age + avatar + username + burst)",
      "Safe lockdown backs up @everyone send_messages overwrites before locking",
      "Automatic 15-minute raid lockdown expiry & full overwrite restoration",
      "Voice channel-hopping disruption detection",
    ],
  },
  {
    icon: Lock,
    name: "Automod & Anti-Phishing (Verified)",
    items: [
      "Message flood, duplicate content, mention flood, emoji, sticker, and Zalgo filters",
      "Scans both on_message and on_message_edit to block edit bypasses",
      "Unicode homoglyph & punycode spoofing detection + 6h auto-refreshing phishing feed",
      "Dangerous attachment blocking (.exe, .scr, .bat, .ps1, .vbs) + per-guild allowlist",
    ],
  },
  {
    icon: UserCheck,
    name: "Quarantine & Anti-Impersonation (Verified)",
    items: [
      "Quarantine anti-bypass guard re-applies role if removed by non-whitelisted actor",
      "Enforces quarantine denials automatically on newly created channels",
      "Detects lookalike usernames mimicking the server owner or bot identity",
    ],
  },
  {
    icon: AlertOctagon,
    name: "Moderation & Incident Center (Verified)",
    items: [
      "Incident lifecycle (open, acknowledged, closed) with severity & resolution notes",
      "Moderation suite: /ban, /tempban (persistent auto-unban), /softban, /kick, /timeout, /warn, /case, /appeal",
      "30-day automatic evidence retention pruning",
    ],
  },
  {
    icon: Database,
    name: "Server Integrity & Vault Recovery (Verified)",
    items: [
      "Fernet AES-128-CBC + SHA-256 encrypted database backups & fail-closed startup DR",
      "6-hour delta guild structure snapshots (roles & channels, saved only on SHA-256 change)",
      "Live snapshot diff preview (!vault diff & Web Integrity Console)",
    ],
  },
  {
    icon: ScrollText,
    name: "Detailed Logging Ecosystem (Verified)",
    items: [
      "Tracks message edits/deletions, member joins/leaves, and role/channel updates",
      "Dedicated security alert channels and staff audit trails",
    ],
  },
  {
    icon: Music,
    name: "High Quality Music (Verified)",
    items: [
      "Lag-free Lavalink + FFmpeg audio playback with queues, playlists, and filters",
      "Runs completely isolated from Security & Vault modules",
    ],
  },
  {
    icon: Ticket,
    name: "Tickets, Giveaways & Welcome (Verified)",
    items: [
      "Customizable ticket support panels, automated giveaways, reaction roles, and starboard",
      "Welcome onboarding flows and booster perks",
    ],
  },
  {
    icon: Trophy,
    name: "Economy, Leveling & Minigames (Verified)",
    items: [
      "Server XP leveling, economy balances & shop, social profiles, and minigames",
    ],
  },
  {
    icon: Mic,
    name: "Voice & OwnerVC Controls (Verified)",
    items: [
      "Temporary and owner-managed voice channel controls with zero security overlap",
    ],
  },
];

export default function FeaturesPage() {
  return (
    <div className="min-h-screen bg-[#080A12] cyber-grid">
      <PublicNavbar />
      <main className="max-w-6xl mx-auto px-6 py-14">
        <div className="flex flex-col md:flex-row md:items-end justify-between gap-4 mb-10">
          <div>
            <span className="text-xs font-semibold uppercase tracking-wider text-[#22D3EE]">
              Verified Capabilities
            </span>
            <h1 className="text-3xl sm:text-4xl font-extrabold text-[#F8FAFC] mt-2">
              KROVEX Security &amp; Multipurpose Architecture
            </h1>
            <p className="text-[#94A3B8] mt-3 max-w-2xl">
              Every module listed below is implemented in KROVEX—combining Security V3 with full community utilities.
            </p>
          </div>
          <div className="flex flex-wrap gap-2.5 shrink-0">
            <Link
              href="/commands"
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-[#101421] border border-slate-700 text-xs font-semibold text-[#F8FAFC] hover:border-[#22D3EE] transition"
            >
              Browse Commands <ArrowRight className="w-3.5 h-3.5" />
            </Link>
            <Link
              href="/owner"
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-[#8B5CF6] hover:bg-[#7C3AED] text-xs font-semibold text-white transition"
            >
              Owner Portal <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          {VERIFIED_MODULES.map((m, idx) => (
            <ScrollReveal key={m.name} delay={idx * 0.03}>
              <SpotlightCard className="p-6 h-full rounded-xl border border-slate-800/90 bg-[#0D111C]">
                <div className="flex items-center gap-3 mb-4">
                  <div className="w-9 h-9 rounded-lg bg-[#101421] border border-slate-800 flex items-center justify-center text-[#8B5CF6]">
                    <m.icon className="w-4 h-4" />
                  </div>
                  <h2 className="text-lg font-bold text-[#F8FAFC]">{m.name}</h2>
                </div>
                <ul className="space-y-2 text-sm text-[#94A3B8]">
                  {m.items.map((item) => (
                    <li key={item} className="flex items-start gap-2">
                      <span className="text-[#22C55E] mt-0.5">•</span>
                      <span>{item}</span>
                    </li>
                  ))}
                </ul>
              </SpotlightCard>
            </ScrollReveal>
          ))}
        </div>
      </main>
    </div>
  );
}
