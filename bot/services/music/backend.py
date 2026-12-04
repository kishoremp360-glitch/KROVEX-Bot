"""Unified playback backend adapters for KROVEX Music V2 (Local FFmpeg & Lavalink v4)."""

from __future__ import annotations

import random
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Protocol, Tuple

import discord

from bot.services.music.source import AudioFilter, LoopMode
from bot.utils.embeds import EmbedBuilder

if TYPE_CHECKING:
    from bot.services.music.player import GuildAudioPlayer

try:
    import wavelink
except ImportError:
    wavelink = None  # type: ignore


class PlaybackBackend(Protocol):
    """Shared playback control interface for Local FFmpeg and Lavalink backends."""

    backend_name: str

    def is_playing(self) -> bool: ...
    def is_paused(self) -> bool: ...
    def has_active_track(self) -> bool: ...
    def queue_length(self) -> int: ...
    async def pause(self) -> bool: ...
    async def resume(self) -> bool: ...
    async def skip(self) -> bool: ...
    async def stop(self, clear_queue: bool = True) -> None: ...
    async def disconnect(self) -> None: ...
    async def set_volume(self, volume: int) -> int: ...
    def get_volume(self) -> int: ...
    async def clear_queue(self) -> int: ...
    async def remove_track(self, position: int) -> Optional[str]: ...
    async def shuffle(self) -> int: ...
    async def set_loop(self, mode: LoopMode) -> LoopMode: ...
    async def set_filter(self, audio_filter: AudioFilter) -> AudioFilter: ...
    async def skipto(self, position: int) -> Optional[str]: ...
    def build_nowplaying_embed(self) -> discord.Embed: ...
    def build_queue_embed(self, page: int = 1) -> discord.Embed: ...


class LocalPlaybackAdapter:
    """Adapter wrapping the existing GuildAudioPlayer (FFmpeg + PyNaCl)."""

    backend_name: str = "local"

    def __init__(self, player: GuildAudioPlayer, music_service: Any = None) -> None:
        self.player = player
        self.music_service = music_service

    def is_playing(self) -> bool:
        vc = self.player.voice_client
        return bool(vc and vc.is_playing())

    def is_paused(self) -> bool:
        vc = self.player.voice_client
        return bool(vc and vc.is_paused())

    def has_active_track(self) -> bool:
        return self.player.current_track is not None

    def queue_length(self) -> int:
        return len(self.player.queue)

    async def pause(self) -> bool:
        return await self.player.pause()

    async def resume(self) -> bool:
        return await self.player.resume()

    async def skip(self) -> bool:
        await self.player.skip()
        return True

    async def stop(self, clear_queue: bool = True) -> None:
        await self.player.stop(clear_queue=clear_queue)

    async def disconnect(self) -> None:
        await self.player.disconnect()
        if self.music_service:
            self.music_service.cleanup_guild(self.player.guild_id)

    async def set_volume(self, volume: int) -> int:
        return self.player.set_volume(volume)

    def get_volume(self) -> int:
        return self.player.volume

    async def clear_queue(self) -> int:
        count = len(self.player.queue)
        self.player.queue.clear()
        return count

    async def remove_track(self, position: int) -> Optional[str]:
        idx = position - 1
        if 0 <= idx < len(self.player.queue):
            removed = self.player.queue.pop(idx)
            return removed.title
        return None

    async def shuffle(self) -> int:
        self.player.shuffle()
        return len(self.player.queue)

    async def set_loop(self, mode: LoopMode) -> LoopMode:
        return self.player.set_loop_mode(mode)

    async def set_filter(self, audio_filter: AudioFilter) -> AudioFilter:
        await self.player.set_filter(audio_filter)
        return audio_filter

    async def skipto(self, position: int) -> Optional[str]:
        if position < 1 or position > len(self.player.queue):
            return None
        target = self.player.queue[position - 1]
        del self.player.queue[: position - 1]
        await self.player.skip()
        return target.title

    def build_nowplaying_embed(self) -> discord.Embed:
        return self.player.build_player_embed()

    def build_queue_embed(self, page: int = 1) -> discord.Embed:
        return self.player.build_queue_embed(page=page)


class LavalinkPlaybackAdapter:
    """Adapter wrapping a Wavelink v3 Player connected to a Lavalink v4 node."""

    backend_name: str = "lavalink"

    def __init__(self, wl_player: Any, local_player: GuildAudioPlayer) -> None:
        self.wl_player = wl_player
        self.local_player = local_player

    def is_playing(self) -> bool:
        return bool(getattr(self.wl_player, "playing", False))

    def is_paused(self) -> bool:
        return bool(getattr(self.wl_player, "paused", False))

    def has_active_track(self) -> bool:
        return getattr(self.wl_player, "current", None) is not None

    def queue_length(self) -> int:
        return len(self.wl_player.queue)

    async def pause(self) -> bool:
        if not self.is_playing() or self.is_paused():
            return False
        await self.wl_player.pause(True)
        return True

    async def resume(self) -> bool:
        if not self.is_paused():
            return False
        await self.wl_player.pause(False)
        return True

    async def skip(self) -> bool:
        if not self.has_active_track():
            return False
        await self.wl_player.skip(force=True)
        return True

    async def stop(self, clear_queue: bool = True) -> None:
        if clear_queue:
            self.wl_player.queue.clear()
        await self.wl_player.stop()

    async def disconnect(self) -> None:
        self.wl_player.queue.clear()
        await self.wl_player.disconnect()

    async def set_volume(self, volume: int) -> int:
        clamped = max(1, min(150, int(volume)))
        self.local_player.volume = clamped
        await self.wl_player.set_volume(clamped)
        return clamped

    def get_volume(self) -> int:
        return int(getattr(self.wl_player, "volume", self.local_player.volume))

    async def clear_queue(self) -> int:
        count = len(self.wl_player.queue)
        self.wl_player.queue.clear()
        return count

    async def remove_track(self, position: int) -> Optional[str]:
        idx = position - 1
        if idx < 0 or idx >= len(self.wl_player.queue):
            return None
        track = self.wl_player.queue[idx]
        del self.wl_player.queue[idx]
        return getattr(track, "title", "Track")

    async def shuffle(self) -> int:
        items = list(self.wl_player.queue)
        if len(items) < 2:
            return len(items)
        random.shuffle(items)
        self.wl_player.queue.clear()
        for item in items:
            self.wl_player.queue.put(item)
        return len(items)

    async def set_loop(self, mode: LoopMode) -> LoopMode:
        self.local_player.loop_mode = mode
        if wavelink is not None and hasattr(self.wl_player.queue, "mode"):
            if mode == LoopMode.TRACK:
                self.wl_player.queue.mode = wavelink.QueueMode.loop
            elif mode == LoopMode.QUEUE:
                self.wl_player.queue.mode = wavelink.QueueMode.loop_all
            else:
                self.wl_player.queue.mode = wavelink.QueueMode.normal
        return mode

    async def set_filter(self, audio_filter: AudioFilter) -> AudioFilter:
        self.local_player.active_filter = audio_filter
        if wavelink is None:
            return audio_filter
        filters = wavelink.Filters()
        if audio_filter == AudioFilter.BASSBOOST:
            filters.equalizer.set(bands=[{"band": 0, "gain": 0.25}, {"band": 1, "gain": 0.20}, {"band": 2, "gain": 0.12}])
        elif audio_filter == AudioFilter.NIGHTCORE:
            filters.timescale.set(speed=1.22, pitch=1.18, rate=1.0)
        elif audio_filter == AudioFilter.VAPORWAVE:
            filters.timescale.set(speed=0.85, pitch=0.85, rate=1.0)
        elif audio_filter == AudioFilter.EIGHT_D:
            filters.rotation.set(rotation_hz=0.2)
        await self.wl_player.set_filters(filters)
        return audio_filter

    async def skipto(self, position: int) -> Optional[str]:
        idx = position - 1
        if idx < 0 or idx >= len(self.wl_player.queue):
            return None
        for _ in range(idx):
            self.wl_player.queue.get()
        target = self.wl_player.queue[0]
        await self.wl_player.skip(force=True)
        return getattr(target, "title", "Track")

    def build_nowplaying_embed(self) -> discord.Embed:
        track = getattr(self.wl_player, "current", None)
        if not track:
            return EmbedBuilder.base(title="🎵 Nothing Playing", description="No track is active.", color=0x9D4EDD)
        title = getattr(track, "title", "Unknown")
        uri = getattr(track, "uri", None) or ""
        author = getattr(track, "author", "Unknown")
        length_ms = int(getattr(track, "length", 0) or 0)
        pos_ms = int(getattr(self.wl_player, "position", 0) or 0)
        dur_s = length_ms // 1000
        pos_s = pos_ms // 1000
        embed = EmbedBuilder.base(
            title="🎶 Now Playing (Lavalink)",
            description=f"**[{title}]({uri})**\nby `{author}`" if uri else f"**{title}**\nby `{author}`",
            color=0x9D4EDD,
        )
        embed.add_field(name="Progress", value=f"`{pos_s // 60}:{pos_s % 60:02d} / {dur_s // 60}:{dur_s % 60:02d}`", inline=True)
        embed.add_field(name="Volume", value=f"`{self.get_volume()}%`", inline=True)
        embed.add_field(name="Loop", value=f"`{self.local_player.loop_mode.value.upper()}`", inline=True)
        return embed

    def build_queue_embed(self, page: int = 1) -> discord.Embed:
        items = list(self.wl_player.queue)
        current = getattr(self.wl_player, "current", None)
        lines: List[str] = []
        if current:
            lines.append(f"**Now Playing:** `{getattr(current, 'title', 'Unknown')}`")
        if items:
            start = (max(1, page) - 1) * 10
            for idx, item in enumerate(items[start : start + 10], start=start + 1):
                lines.append(f"`#{idx}` • {getattr(item, 'title', 'Unknown')}")
        else:
            lines.append("*Queue is empty.*")
        return EmbedBuilder.base(
            title=f"📜 Lavalink Queue ({len(items)} tracks)",
            description="\n".join(lines),
            color=0x9D4EDD,
        )
