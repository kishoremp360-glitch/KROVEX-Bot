export interface CommandDef {
  category: "Security" | "Moderation" | "Vault & Logs" | "Music" | "Community & Utility" | "Economy & Fun";
  cmd: string;
  perm: string;
  desc: string;
}

export const ALL_COMMANDS: CommandDef[] = [
  { category: "Security", cmd: "/security status", perm: "View Audit Log", desc: "View active protection modules and bot role hierarchy" },
  { category: "Security", cmd: "!securitylevel <0-4>", perm: "Server Owner", desc: "Set containment level (0=Monitor, 4=Emergency Lockdown)" },
  { category: "Security", cmd: "/security lockdown", perm: "Manage Channels", desc: "Back up @everyone overwrites and lock text channels" },
  { category: "Security", cmd: "/security unlockdown", perm: "Manage Channels", desc: "Restore prior overwrites without breaking #rules" },
  { category: "Security", cmd: "/security audit", perm: "View Audit Log", desc: "Verify least-privilege permissions and role position" },
  { category: "Security", cmd: "!antiphishing enable", perm: "Manage Messages", desc: "Enable homoglyph, punycode, and edit-bypass scanning" },

  { category: "Moderation", cmd: "/ban @user [reason]", perm: "Ban Members", desc: "Ban a member and record a moderation case" },
  { category: "Moderation", cmd: "/tempban @user 7d [reason]", perm: "Ban Members", desc: "Temporary ban with persistent automatic unban" },
  { category: "Moderation", cmd: "/kick @user [reason]", perm: "Kick Members", desc: "Kick a member with SQLite case tracking" },
  { category: "Moderation", cmd: "/timeout @user 10m [reason]", perm: "Timeout Members", desc: "Timeout a member with case ID tracking" },
  { category: "Moderation", cmd: "/warn @user [reason]", perm: "Moderate Members", desc: "Issue a tracked moderation warning" },
  { category: "Moderation", cmd: "/case <id>", perm: "Moderate Members", desc: "Inspect moderation case evidence and moderator" },
  { category: "Moderation", cmd: "/appeal", perm: "Everyone", desc: "Submit or review a moderation appeal" },

  { category: "Vault & Logs", cmd: "!vault snapshot", perm: "Manage Channels + Roles", desc: "Capture guild roles & channels structure snapshot" },
  { category: "Vault & Logs", cmd: "!vault diff", perm: "View Audit Log", desc: "Preview live differences against the latest 6h snapshot" },
  { category: "Vault & Logs", cmd: "!securityincident view <id>", perm: "Manage Roles", desc: "Inspect incident evidence and timeline" },
  { category: "Vault & Logs", cmd: "!securityincident ack <id>", perm: "Manage Roles", desc: "Acknowledge an active security incident" },
  { category: "Vault & Logs", cmd: "/logs setup", perm: "Manage Channels", desc: "Configure logging channels for server events and audits" },

  { category: "Music", cmd: "/play <query|url>", perm: "Connect + Speak", desc: "Play tracks or playlists via Lavalink V2" },
  { category: "Music", cmd: "/queue", perm: "Send Messages", desc: "View upcoming tracks in the server queue" },
  { category: "Music", cmd: "/skip", perm: "Connect", desc: "Skip the currently playing track" },
  { category: "Music", cmd: "/stop", perm: "Connect", desc: "Stop playback and clear the queue" },

  { category: "Community & Utility", cmd: "/ticket setup", perm: "Manage Channels", desc: "Configure ticket support panels for your server" },
  { category: "Community & Utility", cmd: "/giveaway start", perm: "Manage Messages", desc: "Launch an automated server giveaway" },
  { category: "Community & Utility", cmd: "/reactionrole", perm: "Manage Roles", desc: "Set up self-assignable reaction roles" },
  { category: "Community & Utility", cmd: "/welcome", perm: "Manage Channels", desc: "Customize member welcome messages & onboarding" },
  { category: "Community & Utility", cmd: "/ownervc", perm: "Manage Channels", desc: "Configure temporary/custom voice channel controls" },

  { category: "Economy & Fun", cmd: "/balance", perm: "Everyone", desc: "Check your server economy balance" },
  { category: "Economy & Fun", cmd: "/shop", perm: "Everyone", desc: "Browse and purchase server economy items" },
  { category: "Economy & Fun", cmd: "/rank", perm: "Everyone", desc: "View your XP level and server leaderboard rank" },
  { category: "Economy & Fun", cmd: "/minigames", perm: "Everyone", desc: "Play interactive Discord minigames" },
];

export const COMMAND_CATEGORIES = [
  "All",
  "Security",
  "Moderation",
  "Vault & Logs",
  "Music",
  "Community & Utility",
  "Economy & Fun",
] as const;

