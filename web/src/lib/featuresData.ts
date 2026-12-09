export interface FeaturePermission {
  key: string;
  label: string;
  bit: number;
  note: string;
}

export interface FeatureCommand {
  cmd: string;
  desc: string;
}

export interface FeatureSpec {
  slug: string;
  name: string;
  badge: string;
  shortDesc: string;
  longDesc: string;
  settingKey?: string;
  dashboardSubpath: string;
  highlights: string[];
  permissions: FeaturePermission[];
  commands: FeatureCommand[];
}

export const ALL_DISCORD_PERMISSIONS: FeaturePermission[] = [
  { key: "kick_members", label: "Kick Members", bit: 1, note: "Remove raiding or rogue accounts" },
  { key: "ban_members", label: "Ban Members", bit: 2, note: "Enforce Level 3–4 bans & /tempban" },
  { key: "manage_channels", label: "Manage Channels", bit: 4, note: "Lock/unlock channels & restore overwrites" },
  { key: "view_audit_log", label: "View Audit Log", bit: 7, note: "Correlate actors & targets within 15s" },
  { key: "send_messages", label: "Send Messages", bit: 11, note: "Send command responses & alerts" },
  { key: "manage_messages", label: "Manage Messages", bit: 13, note: "Delete phishing links & spam" },
  { key: "embed_links", label: "Embed Links", bit: 14, note: "Send structured security & info embeds" },
  { key: "attach_files", label: "Attach Files", bit: 15, note: "Export logs & snapshot diffs" },
  { key: "read_message_history", label: "Read Message History", bit: 16, note: "Inspect edited messages & context" },
  { key: "connect", label: "Connect (Voice)", bit: 20, note: "Join voice channels for Music V2" },
  { key: "speak", label: "Speak (Voice)", bit: 21, note: "Stream audio in voice channels" },
  { key: "manage_roles", label: "Manage Roles", bit: 28, note: "Apply quarantine & strip rogue roles" },
  { key: "manage_webhooks", label: "Manage Webhooks", bit: 29, note: "Auto-delete unauthorized webhooks" },
  { key: "moderate_members", label: "Timeout Members", bit: 40, note: "Non-destructive Level 2 containment" },
  { key: "administrator", label: "Administrator (Optional)", bit: 3, note: "Not required — off by default" },
];

export const FEATURES_DATA: FeatureSpec[] = [
  {
    slug: "antinuke",
    name: "Unbypassable Anti-Nuke",
    badge: "Levels 0–4",
    shortDesc: "Stops mass channel/role deletions, permission escalations, and rogue webhooks.",
    longDesc:
      "Correlates destructive guild actions against Discord audit logs within a 15-second recency window and enforces per-guild async containment locks across Response Levels 0–4.",
    settingKey: "anti_nuke",
    dashboardSubpath: "/antinuke",
    highlights: [
      "15s audit-log actor & target correlation",
      "Channel & role deletion/creation thresholds",
      "Role/member privilege escalation guard",
      "Unauthorized webhook auto-deletion & quarantine anti-bypass",
    ],
    permissions: ALL_DISCORD_PERMISSIONS.filter((p) =>
      ["view_audit_log", "manage_roles", "manage_channels", "manage_webhooks", "kick_members", "ban_members", "moderate_members", "send_messages"].includes(p.key)
    ),
    commands: [
      { cmd: "/security status", desc: "Inspect active protection modules and role hierarchy" },
      { cmd: "!securitylevel 3", desc: "Set containment level (0=Monitor to 4=Lockdown)" },
      { cmd: "/security audit", desc: "Verify KROVEX least-privilege permissions & role position" },
      { cmd: "!securityincident view 1", desc: "View incident evidence & containment timeline" },
    ],
  },
  {
    slug: "antiraid",
    name: "Composite Anti-Raid & Lockdown",
    badge: "0–100 Risk Score",
    shortDesc: "Scores join waves and locks channels safely without breaking #rules.",
    longDesc:
      "Evaluates incoming joins across account age, default avatar, username patterns, and burst velocity, backing up @everyone send_messages overwrites in SQLite before locking.",
    settingKey: "anti_raid",
    dashboardSubpath: "/antiraid",
    highlights: [
      "Composite 0–100 join risk scoring",
      "SQLite @everyone overwrite backup before lock",
      "Automatic 15-minute raid lockdown expiry",
      "Zero-breakage /security unlockdown restoration",
    ],
    permissions: ALL_DISCORD_PERMISSIONS.filter((p) =>
      ["manage_channels", "manage_roles", "moderate_members", "kick_members", "send_messages"].includes(p.key)
    ),
    commands: [
      { cmd: "/security lockdown", desc: "Snapshot @everyone overwrites and lock text channels" },
      { cmd: "/security unlockdown", desc: "Restore prior overwrites (keeps #rules read-only)" },
      { cmd: "/security status", desc: "Check active raid lockdown & join gate status" },
    ],
  },
  {
    slug: "automod",
    name: "Automod & Anti-Phishing",
    badge: "Zero-Day Guard",
    shortDesc: "Blocks homoglyphs, punycode scams, spam floods, and edit bypasses.",
    longDesc:
      "Inspects both new messages and message edits to neutralize Unicode homoglyphs, punycode lookalikes, dangerous attachments (.exe, .ps1, .bat), mention floods, and Zalgo spam.",
    settingKey: "anti_phishing",
    dashboardSubpath: "/antispam",
    highlights: [
      "on_message + on_message_edit bypass protection",
      "Unicode homoglyph & punycode URL normalization",
      "6-hour auto-refreshing phishing domain feed",
      "Per-guild domain allowlist & sensitivity controls",
    ],
    permissions: ALL_DISCORD_PERMISSIONS.filter((p) =>
      ["manage_messages", "moderate_members", "read_message_history", "send_messages", "embed_links"].includes(p.key)
    ),
    commands: [
      { cmd: "!antiphishing enable", desc: "Enable zero-day phishing & homoglyph scanning" },
      { cmd: "/security status", desc: "Check AutoMod & Anti-Spam filter status" },
    ],
  },
  {
    slug: "moderation",
    name: "Powerful Moderation",
    badge: "Case Logging",
    shortDesc: "Full moderation suite (/ban, /tempban, /kick, /timeout, /case, /appeal).",
    longDesc:
      "Execute tracked moderation actions with persistent SQLite case IDs, automatic tempban expiration, moderator history, and member appeal workflows.",
    dashboardSubpath: "/activity",
    highlights: [
      "/ban, /tempban, /softban, /kick, /timeout, /warn",
      "Persistent auto-unban scheduler for temporary bans",
      "/case, /modhistory, /modstats, and /appeal commands",
      "30-day automatic evidence retention pruning",
    ],
    permissions: ALL_DISCORD_PERMISSIONS.filter((p) =>
      ["kick_members", "ban_members", "moderate_members", "manage_messages", "send_messages", "embed_links"].includes(p.key)
    ),
    commands: [
      { cmd: "/ban @user [reason]", desc: "Ban a user and record a SQLite case" },
      { cmd: "/tempban @user 7d [reason]", desc: "Temporary ban with automatic unban" },
      { cmd: "/timeout @user 10m [reason]", desc: "Timeout a member with case ID" },
      { cmd: "/case 1", desc: "Inspect moderation case details" },
    ],
  },
  {
    slug: "vault",
    name: "Vault & Structure Snapshots",
    badge: "AES-128-CBC",
    shortDesc: "Fernet-encrypted database backups and 6h role/channel structure snapshots.",
    longDesc:
      "Protects your guild architecture with SHA-256 verified backups, 6-hour delta structure snapshots, live diff previews, and Owner-confirmed safe restoration.",
    dashboardSubpath: "/integrity",
    highlights: [
      "Fernet AES-128-CBC + HMAC-SHA256 encryption",
      "6-hour delta role & channel snapshots",
      "Live diff preview before restoring missing items",
      "Dangerous permissions stripped automatically on restore",
    ],
    permissions: ALL_DISCORD_PERMISSIONS.filter((p) =>
      ["view_audit_log", "manage_channels", "manage_roles", "send_messages", "attach_files"].includes(p.key)
    ),
    commands: [
      { cmd: "!vault snapshot", desc: "Capture a new SHA-256 guild structure snapshot" },
      { cmd: "!vault diff", desc: "Compare live server structure against latest snapshot" },
    ],
  },
  {
    slug: "logging",
    name: "Detailed Logging Ecosystem",
    badge: "Audit Trail",
    shortDesc: "Tracks message edits/deletions, joins/leaves, and admin updates.",
    longDesc:
      "Routes structured security alerts, moderation cases, message edits/deletes, and member join/leave telemetry to dedicated server log channels.",
    dashboardSubpath: "/settings",
    highlights: [
      "Message edit & deletion audit embeds",
      "Member join/leave & role mutation logs",
      "Security incident alerts & owner DM notifications",
    ],
    permissions: ALL_DISCORD_PERMISSIONS.filter((p) =>
      ["view_audit_log", "send_messages", "embed_links", "read_message_history"].includes(p.key)
    ),
    commands: [
      { cmd: "/logs setup", desc: "Configure logging channels for server events" },
      { cmd: "/security status", desc: "Verify configured security log channel" },
    ],
  },
  {
    slug: "music",
    name: "High Quality Music",
    badge: "Lavalink V2",
    shortDesc: "Lag-free audio playback with queues, playlists, and filters.",
    longDesc:
      "Powered by Lavalink + FFmpeg and isolated from KROVEX's security modules so high-throughput music streaming never impacts Anti-Nuke latency.",
    dashboardSubpath: "/modules",
    highlights: [
      "Lavalink V2 + FFmpeg audio pipeline",
      "Server queue, skip, stop, and playlist support",
      "Isolated from Security & Vault execution",
    ],
    permissions: ALL_DISCORD_PERMISSIONS.filter((p) =>
      ["connect", "speak", "send_messages", "embed_links"].includes(p.key)
    ),
    commands: [
      { cmd: "/play <query|url>", desc: "Play a track or playlist in your voice channel" },
      { cmd: "/queue", desc: "View upcoming tracks in the queue" },
      { cmd: "/skip", desc: "Skip the current track" },
      { cmd: "/stop", desc: "Stop playback and clear the queue" },
    ],
  },
  {
    slug: "community",
    name: "Tickets, Giveaways & Welcome",
    badge: "Community Suite",
    shortDesc: "Support ticket panels, automated giveaways, reaction roles, and welcome.",
    longDesc:
      "Complete community utilities including ticket support workflows, automated giveaways, self-assignable reaction roles, starboard highlights, and member onboarding.",
    dashboardSubpath: "/modules",
    highlights: [
      "Interactive ticket support panels",
      "Automated server giveaways",
      "Reaction roles, welcome messages & starboard",
    ],
    permissions: ALL_DISCORD_PERMISSIONS.filter((p) =>
      ["manage_channels", "manage_roles", "send_messages", "embed_links", "manage_messages"].includes(p.key)
    ),
    commands: [
      { cmd: "/ticket setup", desc: "Configure ticket support panels" },
      { cmd: "/giveaway start", desc: "Start an automated giveaway" },
      { cmd: "/reactionrole", desc: "Create self-assignable reaction roles" },
      { cmd: "/welcome", desc: "Configure member welcome onboarding" },
    ],
  },
  {
    slug: "economy",
    name: "Economy, Leveling & Voice",
    badge: "Engagement",
    shortDesc: "XP leveling, server economy & shop, minigames, and OwnerVC controls.",
    longDesc:
      "Boost member engagement with XP rank cards, virtual economy balances & shop items, interactive minigames, and custom OwnerVC voice channels.",
    dashboardSubpath: "/modules",
    highlights: [
      "XP leveling & leaderboard ranks",
      "Server economy balances & customizable shop",
      "Minigames & OwnerVC voice channel controls",
    ],
    permissions: ALL_DISCORD_PERMISSIONS.filter((p) =>
      ["send_messages", "embed_links", "manage_channels", "connect"].includes(p.key)
    ),
    commands: [
      { cmd: "/balance", desc: "Check your server economy balance" },
      { cmd: "/shop", desc: "Browse and buy server shop items" },
      { cmd: "/rank", desc: "View your XP level and rank" },
      { cmd: "/ownervc", desc: "Configure custom voice channel controls" },
    ],
  },
];

export function getFeatureBySlug(slug: string): FeatureSpec | undefined {
  return FEATURES_DATA.find((f) => f.slug === slug);
}
