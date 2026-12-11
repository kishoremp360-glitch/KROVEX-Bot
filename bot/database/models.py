"""Data models and schemas for MongoDB collections in Death Bot.

Ensures strict typing, standard field names (guild_id, user_id), and defaults.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import json
from typing import Any, Dict, List, Optional


def utc_now() -> datetime:
    """Return current UTC datetime."""
    return datetime.now(timezone.utc)


@dataclass
class GuildSettings:
    """Settings schema for guild_settings collection."""
    guild_id: int
    prefix: str = "!"
    dj_role_ids: List[int] = field(default_factory=list)
    disabled_commands: List[str] = field(default_factory=list)
    created_at: datetime = field(default_factory=utc_now)
    updated_at: datetime = field(default_factory=utc_now)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> GuildSettings:
        return cls(
            guild_id=int(data["guild_id"]),
            prefix=str(data.get("prefix", "!")),
            dj_role_ids=[int(r) for r in data.get("dj_role_ids", [])],
            disabled_commands=list(data.get("disabled_commands", [])),
            created_at=data.get("created_at", utc_now()),
            updated_at=data.get("updated_at", utc_now()),
        )


@dataclass
class UserProfile:
    """User profile schema for user_profiles collection."""
    user_id: int
    xp: int = 0
    level: int = 1
    balance: int = 0
    reputation: int = 0
    bio: str = "A mysterious user."
    badges: List[str] = field(default_factory=list)
    created_at: datetime = field(default_factory=utc_now)
    updated_at: datetime = field(default_factory=utc_now)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> UserProfile:
        return cls(
            user_id=int(data["user_id"]),
            xp=int(data.get("xp", 0)),
            level=int(data.get("level", 1)),
            balance=int(data.get("balance", 0)),
            reputation=int(data.get("reputation", 0)),
            bio=str(data.get("bio", "A mysterious user.")),
            badges=list(data.get("badges", [])),
            created_at=data.get("created_at", utc_now()),
            updated_at=data.get("updated_at", utc_now()),
        )


@dataclass
class MusicSettings:
    """Music system settings schema for music_settings collection."""
    guild_id: int
    default_volume: int = 100
    max_queue_size: int = 500
    autoplay: bool = False
    loop_mode: str = "off"  # 'off', 'track', 'queue'
    dj_role_id: Optional[int] = None
    dj_only: bool = False
    twenty_four_seven: bool = False
    vote_skip_ratio: float = 0.5
    created_at: datetime = field(default_factory=utc_now)
    updated_at: datetime = field(default_factory=utc_now)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> MusicSettings:
        return cls(
            guild_id=int(data["guild_id"]),
            default_volume=int(data.get("default_volume", 100)),
            max_queue_size=int(data.get("max_queue_size", 500)),
            autoplay=bool(data.get("autoplay", False)),
            loop_mode=str(data.get("loop_mode", "off")),
            dj_role_id=int(data["dj_role_id"]) if data.get("dj_role_id") else None,
            dj_only=bool(data.get("dj_only", False)),
            twenty_four_seven=bool(data.get("twenty_four_seven", False)),
            vote_skip_ratio=float(data.get("vote_skip_ratio", 0.5)),
            created_at=data.get("created_at", utc_now()),
            updated_at=data.get("updated_at", utc_now()),
        )


@dataclass
class VoiceSettings:
    """Voice channel activity tracking settings schema for voice_settings collection."""
    guild_id: int
    enabled: bool = False
    status_channel_id: Optional[int] = None
    status_message_id: Optional[int] = None
    update_interval: int = 60
    track_active_time: bool = True
    notify_channel_id: Optional[int] = None
    created_at: datetime = field(default_factory=utc_now)
    updated_at: datetime = field(default_factory=utc_now)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> VoiceSettings:
        return cls(
            guild_id=int(data["guild_id"]),
            enabled=bool(data.get("enabled", False)),
            status_channel_id=int(data["status_channel_id"]) if data.get("status_channel_id") else None,
            status_message_id=int(data["status_message_id"]) if data.get("status_message_id") else None,
            update_interval=int(data.get("update_interval", 60)),
            track_active_time=bool(data.get("track_active_time", True)),
            notify_channel_id=int(data["notify_channel_id"]) if data.get("notify_channel_id") else None,
            created_at=data.get("created_at", utc_now()),
            updated_at=data.get("updated_at", utc_now()),
        )


@dataclass
class VoiceSession:
    """Active or historical voice session schema for voice_sessions collection."""
    guild_id: int
    user_id: int
    channel_id: int
    joined_at: datetime = field(default_factory=utc_now)
    left_at: Optional[datetime] = None
    duration_seconds: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> VoiceSession:
        return cls(
            guild_id=int(data["guild_id"]),
            user_id=int(data["user_id"]),
            channel_id=int(data["channel_id"]),
            joined_at=data.get("joined_at", utc_now()),
            left_at=data.get("left_at"),
            duration_seconds=int(data.get("duration_seconds", 0)),
        )


@dataclass
class WelcomeSettings:
    """Welcome and goodbye system settings schema for welcome_settings collection."""
    guild_id: int
    enabled: bool = False
    channel_id: Optional[int] = None
    message_template: str = "Welcome {user} to **{server}**! You are member #{member_count}."
    embed_enabled: bool = True
    custom_image_enabled: bool = False
    auto_role_ids: List[int] = field(default_factory=list)
    dm_enabled: bool = False
    dm_template: str = "Welcome to {server}, {user}! Enjoy your stay."
    send_goodbye: bool = False
    goodbye_channel_id: Optional[int] = None
    goodbye_template: str = "Goodbye {user}, we'll miss you!"
    created_at: datetime = field(default_factory=utc_now)
    updated_at: datetime = field(default_factory=utc_now)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> WelcomeSettings:
        return cls(
            guild_id=int(data["guild_id"]),
            enabled=bool(data.get("enabled", False)),
            channel_id=int(data["channel_id"]) if data.get("channel_id") else None,
            message_template=str(data.get("message_template", "Welcome {user} to **{server}**! You are member #{member_count}.")),
            embed_enabled=bool(data.get("embed_enabled", True)),
            custom_image_enabled=bool(data.get("custom_image_enabled", False)),
            auto_role_ids=[int(r) for r in data.get("auto_role_ids", [])],
            dm_enabled=bool(data.get("dm_enabled", False)),
            dm_template=str(data.get("dm_template", "Welcome to {server}, {user}! Enjoy your stay.")),
            send_goodbye=bool(data.get("send_goodbye", False)),
            goodbye_channel_id=int(data["goodbye_channel_id"]) if data.get("goodbye_channel_id") else None,
            goodbye_template=str(data.get("goodbye_template", "Goodbye {user}, we'll miss you!")),
            created_at=data.get("created_at", utc_now()),
            updated_at=data.get("updated_at", utc_now()),
        )


@dataclass
class CommandUsage:
    """Command telemetry and analytics schema for command_usage collection."""
    command_name: str
    command_type: str  # 'slash' or 'prefix'
    guild_id: Optional[int]
    user_id: int
    channel_id: int
    success: bool
    execution_time_ms: float
    error_message: Optional[str] = None
    timestamp: datetime = field(default_factory=utc_now)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ModerationLog:
    """Audit and moderation action schema for moderation_logs collection."""
    guild_id: int
    case_id: int
    user_id: int
    moderator_id: int
    action: str  # 'warn', 'kick', 'ban', 'unban', 'timeout'
    reason: str = "No reason provided"
    duration_seconds: Optional[int] = None
    timestamp: datetime = field(default_factory=utc_now)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class CustomCommandModel:
    """Schema for custom_commands table."""
    guild_id: int
    name: str
    response_type: str = "text"  # 'text' or 'embed'
    content: Optional[str] = None
    embed_data: Optional[Dict[str, Any]] = None
    permission_level: str = "everyone"  # 'everyone', 'moderator', 'administrator'
    required_role_ids: List[int] = field(default_factory=list)
    cooldown_seconds: int = 0
    is_enabled: bool = True
    creator_id: int = 0
    uses: int = 0
    last_used_at: Optional[datetime] = None
    created_at: datetime = field(default_factory=utc_now)
    updated_at: datetime = field(default_factory=utc_now)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_row(cls, row: Dict[str, Any]) -> CustomCommandModel:
        """Construct model from SQLite row dictionary."""
        embed_raw = row.get("embed_data")
        embed_dict = None
        if embed_raw:
            try:
                embed_dict = json.loads(embed_raw) if isinstance(embed_raw, str) else embed_raw
            except (json.JSONDecodeError, TypeError):
                embed_dict = None

        roles_raw = row.get("required_role_ids")
        role_ids = []
        if roles_raw:
            try:
                role_ids = json.loads(roles_raw) if isinstance(roles_raw, str) else roles_raw
            except (json.JSONDecodeError, TypeError):
                role_ids = []

        return cls(
            guild_id=int(row["guild_id"]),
            name=str(row["name"]),
            response_type=str(row.get("response_type", "text")),
            content=row.get("content"),
            embed_data=embed_dict,
            permission_level=str(row.get("permission_level", "everyone")),
            required_role_ids=[int(r) for r in role_ids if str(r).isdigit()],
            cooldown_seconds=int(row.get("cooldown_seconds", 0)),
            is_enabled=bool(row.get("is_enabled", 1)),
            creator_id=int(row.get("creator_id", 0)),
            uses=int(row.get("uses", 0)),
            last_used_at=row.get("last_used_at"),
            created_at=row.get("created_at", utc_now()),
            updated_at=row.get("updated_at", utc_now()),
        )


@dataclass
class CustomCommandAliasModel:
    """Schema for custom_command_aliases table."""
    guild_id: int
    alias: str
    target_command: str
    created_at: datetime = field(default_factory=utc_now)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_row(cls, row: Dict[str, Any]) -> CustomCommandAliasModel:
        return cls(
            guild_id=int(row["guild_id"]),
            alias=str(row["alias"]),
            target_command=str(row["target_command"]),
            created_at=row.get("created_at", utc_now()),
        )


@dataclass
class SoulSessionModel:
    """Schema for soul_sessions table."""
    session_id: str
    guild_id: int
    channel_id: int
    user_id: int
    last_activity_at: Any = field(default_factory=utc_now)
    created_at: Any = field(default_factory=utc_now)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_row(cls, row: Dict[str, Any]) -> SoulSessionModel:
        return cls(
            session_id=str(row["session_id"]),
            guild_id=int(row["guild_id"]),
            channel_id=int(row["channel_id"]),
            user_id=int(row["user_id"]),
            last_activity_at=row.get("last_activity_at", utc_now()),
            created_at=row.get("created_at", utc_now()),
        )


@dataclass
class SoulMessageModel:
    """Schema for soul_messages table."""
    session_id: str
    role: str  # 'user', 'model', or 'system'
    content: str
    id: Optional[int] = None
    created_at: Any = field(default_factory=utc_now)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_row(cls, row: Dict[str, Any]) -> SoulMessageModel:
        return cls(
            id=int(row["id"]) if row.get("id") is not None else None,
            session_id=str(row["session_id"]),
            role=str(row["role"]),
            content=str(row["content"]),
            created_at=row.get("created_at", utc_now()),
        )


@dataclass
class SoulGuildSettingsModel:
    """Schema for soul_guild_settings table."""
    guild_id: int
    enabled: bool = True
    allowed_channels: List[int] = field(default_factory=list)
    personality_style: str = "tanglish_bro"
    cooldown_seconds: float = 3.0
    max_history_turns: int = 10
    daily_quota_limit: int = 500
    updated_at: Any = field(default_factory=utc_now)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_row(cls, row: Dict[str, Any]) -> SoulGuildSettingsModel:
        channels_raw = row.get("allowed_channels")
        channels = []
        if channels_raw:
            try:
                channels = json.loads(channels_raw) if isinstance(channels_raw, str) else channels_raw
            except (json.JSONDecodeError, TypeError):
                channels = []

        return cls(
            guild_id=int(row["guild_id"]),
            enabled=bool(row.get("enabled", 1)),
            allowed_channels=[int(c) for c in channels if str(c).isdigit()],
            personality_style=str(row.get("personality_style", "tanglish_bro")),
            cooldown_seconds=float(row.get("cooldown_seconds", 3.0)),
            max_history_turns=int(row.get("max_history_turns", 10)),
            daily_quota_limit=int(row.get("daily_quota_limit", 500)),
            updated_at=row.get("updated_at", utc_now()),
        )


@dataclass
class MimicProfile:
    """Schema for guild_mimic_profiles table."""
    guild_id: int
    custom_name: Optional[str] = None
    custom_avatar: Optional[str] = None
    custom_banner: Optional[str] = None
    embed_color: Optional[str] = None
    identity_description: Optional[str] = None
    footer_text: Optional[str] = None
    footer_icon: Optional[str] = None
    author_prefix: Optional[str] = None
    locked: bool = False
    updated_by: Optional[int] = None
    updated_at: Any = field(default_factory=utc_now)
    original_name: Optional[str] = None
    auto_sync: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @property
    def nickname(self) -> Optional[str]:
        """Backward-compatibility alias for custom_name."""
        return self.custom_name

    @property
    def avatar_url(self) -> Optional[str]:
        """Backward-compatibility alias for custom_avatar."""
        return self.custom_avatar

    @classmethod
    def from_row(cls, row: Dict[str, Any]) -> MimicProfile:
        # Gracefully handle both legacy and new column names
        custom_name = row.get("custom_name") or row.get("nickname")
        custom_avatar = row.get("custom_avatar") or row.get("avatar_url")
        return cls(
            guild_id=int(row["guild_id"]),
            custom_name=str(custom_name) if custom_name else None,
            custom_avatar=str(custom_avatar) if custom_avatar else None,
            custom_banner=str(row["custom_banner"]) if row.get("custom_banner") else None,
            embed_color=str(row["embed_color"]) if row.get("embed_color") else None,
            identity_description=str(row["identity_description"]) if row.get("identity_description") else None,
            footer_text=str(row["footer_text"]) if row.get("footer_text") else None,
            footer_icon=str(row["footer_icon"]) if row.get("footer_icon") else None,
            author_prefix=str(row["author_prefix"]) if row.get("author_prefix") else None,
            locked=bool(row.get("locked", 0)),
            updated_by=int(row["updated_by"]) if row.get("updated_by") is not None else None,
            updated_at=row.get("updated_at", utc_now()),
            original_name=str(row["original_name"]) if row.get("original_name") else None,
            auto_sync=bool(row.get("auto_sync", 0)),
        )


@dataclass
class MimicTemplate:
    """Schema for mimic_templates table."""
    guild_id: int
    name: str
    content: str
    description: Optional[str] = None
    tags: List[str] = field(default_factory=list)
    author_id: Optional[int] = None
    usage_count: int = 0
    is_active: bool = True
    hidden: bool = False
    cooldown_seconds: Optional[int] = None
    required_role_id: Optional[int] = None
    source_url: Optional[str] = None
    created_at: Any = field(default_factory=utc_now)
    updated_at: Any = field(default_factory=utc_now)
    id: Optional[int] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_row(cls, row: Dict[str, Any]) -> MimicTemplate:
        raw_tags = row.get("tags")
        parsed_tags: List[str] = []
        if isinstance(raw_tags, list):
            parsed_tags = [str(t).strip() for t in raw_tags if str(t).strip()]
        elif isinstance(raw_tags, str) and raw_tags.strip():
            try:
                loaded = json.loads(raw_tags)
                if isinstance(loaded, list):
                    parsed_tags = [str(t).strip() for t in loaded if str(t).strip()]
                else:
                    parsed_tags = [t.strip() for t in raw_tags.split(",") if t.strip()]
            except Exception:
                parsed_tags = [t.strip() for t in raw_tags.split(",") if t.strip()]

        return cls(
            id=int(row["id"]) if row.get("id") is not None else None,
            guild_id=int(row["guild_id"]),
            name=str(row["name"]),
            content=str(row["content"]),
            description=str(row["description"]) if row.get("description") else None,
            tags=parsed_tags,
            author_id=int(row["author_id"]) if row.get("author_id") is not None else None,
            usage_count=int(row.get("usage_count") or 0),
            is_active=bool(row.get("is_active", 1)),
            hidden=bool(row.get("hidden", 0)),
            cooldown_seconds=int(row["cooldown_seconds"]) if row.get("cooldown_seconds") is not None else None,
            required_role_id=int(row["required_role_id"]) if row.get("required_role_id") is not None else None,
            source_url=str(row["source_url"]) if row.get("source_url") else None,
            created_at=row.get("created_at", utc_now()),
            updated_at=row.get("updated_at", utc_now()),
        )


@dataclass
class JoingateSettings:
    """Schema for security_joingate table."""
    guild_id: int
    enabled: bool = False
    channel_id: Optional[int] = None
    verified_role_id: Optional[int] = None
    unverified_role_id: Optional[int] = None
    verification_type: str = "button"  # 'button' or 'captcha'
    message_id: Optional[int] = None
    custom_title: str = "Server Verification Gate"
    custom_description: Optional[str] = None
    updated_at: Any = field(default_factory=utc_now)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_row(cls, row: Dict[str, Any]) -> JoingateSettings:
        return cls(
            guild_id=int(row["guild_id"]),
            enabled=bool(row.get("enabled", 0)),
            channel_id=int(row["channel_id"]) if row.get("channel_id") else None,
            verified_role_id=int(row["verified_role_id"]) if row.get("verified_role_id") else None,
            unverified_role_id=int(row["unverified_role_id"]) if row.get("unverified_role_id") else None,
            verification_type=str(row.get("verification_type", "button")),
            message_id=int(row["message_id"]) if row.get("message_id") else None,
            custom_title=str(row.get("custom_title", "Server Verification Gate")),
            custom_description=str(row["custom_description"]) if row.get("custom_description") else None,
            updated_at=row.get("updated_at", utc_now()),
        )


@dataclass
class StarboardSettings:
    """Schema for starboard_settings table."""
    guild_id: int
    enabled: bool = True
    channel_id: int = 0
    threshold: int = 3
    emoji: str = "⭐"
    self_star: bool = False
    color: int = 16766720  # 0xFFD700 (Gold)
    updated_at: Any = field(default_factory=utc_now)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_row(cls, row: Dict[str, Any]) -> StarboardSettings:
        return cls(
            guild_id=int(row["guild_id"]),
            enabled=bool(row.get("enabled", 1)),
            channel_id=int(row.get("channel_id", 0)),
            threshold=int(row.get("threshold", 3)),
            emoji=str(row.get("emoji", "⭐")),
            self_star=bool(row.get("self_star", 0)),
            color=int(row.get("color", 16766720)),
            updated_at=row.get("updated_at", utc_now()),
        )


@dataclass
class StarboardEntry:
    """Schema for starboard_entries table."""
    guild_id: int
    orig_channel_id: int
    orig_message_id: int
    starboard_message_id: int
    star_count: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_row(cls, row: Dict[str, Any]) -> StarboardEntry:
        return cls(
            guild_id=int(row["guild_id"]),
            orig_channel_id=int(row["orig_channel_id"]),
            orig_message_id=int(row["orig_message_id"]),
            starboard_message_id=int(row["starboard_message_id"]),
            star_count=int(row.get("star_count", 0)),
        )


@dataclass
class AppealSettings:
    """Schema for moderation_appeal_settings table."""
    guild_id: int
    enabled: bool = True
    review_channel_id: int = 0
    allow_banned: bool = True
    appeal_cooldown_days: int = 14
    updated_at: Any = field(default_factory=utc_now)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_row(cls, row: Dict[str, Any]) -> AppealSettings:
        return cls(
            guild_id=int(row["guild_id"]),
            enabled=bool(row.get("enabled", 1)),
            review_channel_id=int(row.get("review_channel_id", 0)),
            allow_banned=bool(row.get("allow_banned", 1)),
            appeal_cooldown_days=int(row.get("appeal_cooldown_days", 14)),
            updated_at=row.get("updated_at", utc_now()),
        )


@dataclass
class AppealRecord:
    """Schema for moderation_appeals table."""
    guild_id: int
    user_id: int
    appeal_reason: str
    appeal_id: int = 0
    action_type: str = "BAN"
    status: str = "pending"  # 'pending', 'approved', 'rejected'
    staff_id: Optional[int] = None
    staff_comment: Optional[str] = None
    review_message_id: Optional[int] = None
    created_at: Any = field(default_factory=utc_now)
    resolved_at: Optional[Any] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_row(cls, row: Dict[str, Any]) -> AppealRecord:
        return cls(
            appeal_id=int(row.get("appeal_id", 0)),
            guild_id=int(row["guild_id"]),
            user_id=int(row["user_id"]),
            action_type=str(row.get("action_type", "BAN")),
            appeal_reason=str(row.get("appeal_reason", "")),
            status=str(row.get("status", "pending")),
            staff_id=int(row["staff_id"]) if row.get("staff_id") is not None else None,
            staff_comment=str(row["staff_comment"]) if row.get("staff_comment") else None,
            review_message_id=int(row["review_message_id"]) if row.get("review_message_id") is not None else None,
            created_at=row.get("created_at", utc_now()),
            resolved_at=row.get("resolved_at"),
        )


@dataclass
class GiveawayRecord:
    """Schema for giveaways table."""
    guild_id: int
    channel_id: int
    message_id: int
    prize: str
    winners_count: int
    ends_at: Any
    host_id: int
    giveaway_id: int = 0
    ended: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_row(cls, row: Dict[str, Any]) -> GiveawayRecord:
        return cls(
            giveaway_id=int(row.get("giveaway_id", 0)),
            guild_id=int(row["guild_id"]),
            channel_id=int(row["channel_id"]),
            message_id=int(row["message_id"]),
            prize=str(row.get("prize", "")),
            winners_count=int(row.get("winners_count", 1)),
            ends_at=row["ends_at"],
            host_id=int(row["host_id"]),
            ended=bool(row.get("ended", 0)),
        )


@dataclass
class BoosterRoleRecord:
    guild_id: int
    user_id: int
    role_id: int
    created_at: Any = field(default_factory=utc_now)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_row(cls, row: Dict[str, Any]) -> BoosterRoleRecord:
        return cls(
            guild_id=int(row["guild_id"]),
            user_id=int(row["user_id"]),
            role_id=int(row["role_id"]),
            created_at=row.get("created_at", utc_now()),
        )


@dataclass
class BoosterSettingsRecord:
    guild_id: int
    enabled: bool = True
    anchor_role_id: Optional[int] = None
    log_channel_id: Optional[int] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_row(cls, row: Dict[str, Any]) -> BoosterSettingsRecord:
        return cls(
            guild_id=int(row["guild_id"]),
            enabled=bool(row.get("enabled", 1)),
            anchor_role_id=int(row["anchor_role_id"]) if row.get("anchor_role_id") else None,
            log_channel_id=int(row["log_channel_id"]) if row.get("log_channel_id") else None,
        )


@dataclass
class UserMarriageRecord:
    guild_id: int
    user_id: int
    partner_id: int
    created_at: Any = field(default_factory=utc_now)
    love_level: int = 1

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_row(cls, row: Dict[str, Any]) -> UserMarriageRecord:
        return cls(
            guild_id=int(row["guild_id"]),
            user_id=int(row["user_id"]),
            partner_id=int(row["partner_id"]),
            created_at=row.get("created_at", utc_now()),
            love_level=int(row.get("love_level", 1)),
        )


@dataclass
class EmbedTemplateRecord:
    guild_id: int
    name: str
    author_id: int
    title: Optional[str] = None
    description: Optional[str] = None
    color: Optional[int] = None
    thumbnail_url: Optional[str] = None
    image_url: Optional[str] = None
    footer_text: Optional[str] = None
    template_id: int = 0
    created_at: Any = field(default_factory=utc_now)
    updated_at: Any = field(default_factory=utc_now)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_row(cls, row: Dict[str, Any]) -> EmbedTemplateRecord:
        return cls(
            template_id=int(row.get("template_id", 0)),
            guild_id=int(row["guild_id"]),
            name=str(row["name"]),
            author_id=int(row["author_id"]),
            title=row.get("title"),
            description=row.get("description"),
            color=int(row["color"]) if row.get("color") is not None else None,
            thumbnail_url=row.get("thumbnail_url"),
            image_url=row.get("image_url"),
            footer_text=row.get("footer_text"),
            created_at=row.get("created_at", utc_now()),
            updated_at=row.get("updated_at", utc_now()),
        )


@dataclass
class StickyMessageRecord:
    guild_id: int
    channel_id: int
    message_content: Optional[str] = None
    embed_json: Optional[str] = None
    last_message_id: Optional[int] = None
    created_at: Any = field(default_factory=utc_now)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_row(cls, row: Dict[str, Any]) -> StickyMessageRecord:
        return cls(
            guild_id=int(row["guild_id"]),
            channel_id=int(row["channel_id"]),
            message_content=row.get("message_content"),
            embed_json=row.get("embed_json"),
            last_message_id=int(row["last_message_id"]) if row.get("last_message_id") else None,
            created_at=row.get("created_at", utc_now()),
        )

@dataclass
class OwnerDashboardAuditRecord:
    id: int
    actor_discord_id: int
    action: str
    target_type: Optional[str]
    target_id: Optional[str]
    outcome: str
    metadata_json: str
    created_at: Any = field(default_factory=utc_now)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_row(cls, row: Dict[str, Any]) -> OwnerDashboardAuditRecord:
        return cls(
            id=int(row["id"]),
            actor_discord_id=int(row["actor_discord_id"]),
            action=str(row["action"]),
            target_type=row.get("target_type"),
            target_id=row.get("target_id"),
            outcome=str(row["outcome"]),
            metadata_json=str(row.get("metadata_json", "{}")),
            created_at=row.get("created_at", utc_now()),
        )


