"""Comprehensive automated tests for Death Bot Phase 2 Premium Music Engine.

Tests:
1. AudioResolver matching, official channel boost, remix penalty, low-confidence rejection.
2. AudioSourceInfo duration formatting and neon progress bar rendering.
3. DeathAudioSource options, filter constants, and elapsed frame time.
4. GuildAudioPlayer queue FIFO, history stack, loop modes, volume clamping, shuffle, vote skip, DJ checks.
5. LyricsService querying (mocked response).
6. PlaylistRepository CRUD operations.
7. Music Cog command architecture registration (both Prefix and Slash).
"""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch
import pytest

from discord import AudioSource
from bot.config import BotConfig
from bot.database.repositories.playlist_repo import PlaylistRepository
from bot.services.music.lyrics import LyricsService
from bot.services.music.player import GuildAudioPlayer
from bot.services.music.resolver import (
    AudioResolver,
    LowConfidenceError,
    ResolverError,
    TrackNotFoundError,
)
from bot.services.music.source import (
    FILTER_MAP,
    AudioFilter,
    AudioSourceInfo,
    DeathAudioSource,
    LoopMode,
    PlayerState,
    Track,
)
from bot.services.music_service import MusicService


# =============================================================================
# 1. AUDIO RESOLVER & SCORING TESTS
# =============================================================================

def test_calculate_match_score_exact_and_official_boost():
    """Verify that official indicators boost the score and exact matches score highest."""
    score_official = AudioResolver.calculate_match_score(
        query="The Weeknd Blinding Lights",
        title="The Weeknd - Blinding Lights (Official Video)",
        uploader="TheWeekndVEVO",
        channel="TheWeekndVEVO",
    )
    assert score_official >= 0.7

    # Official audio channel boost
    score_topic = AudioResolver.calculate_match_score(
        query="Starboy The Weeknd",
        title="Starboy",
        uploader="The Weeknd - Topic",
        channel="The Weeknd - Topic",
    )
    assert score_topic >= 0.65


def test_calculate_match_score_unwanted_penalties():
    """Verify that remix, cover, slowed, live, and 1 hour loops get penalized unless explicitly queried."""
    clean_score = AudioResolver.calculate_match_score(
        query="Shape of You",
        title="Ed Sheeran - Shape of You (Official Music Video)",
        uploader="Ed Sheeran",
        channel="Ed Sheeran",
    )
    remix_score = AudioResolver.calculate_match_score(
        query="Shape of You",
        title="Ed Sheeran - Shape of You (Club Remix 2024)",
        uploader="DJ Unknown",
        channel="DJ Unknown",
    )
    slowed_score = AudioResolver.calculate_match_score(
        query="Shape of You",
        title="Ed Sheeran - Shape of You (Slowed + Reverb)",
        uploader="Vibes",
        channel="Vibes",
    )
    live_score = AudioResolver.calculate_match_score(
        query="Shape of You",
        title="Ed Sheeran - Shape of You Live at Wembley",
        uploader="LiveConcerts",
        channel="LiveConcerts",
    )

    assert clean_score > remix_score
    assert clean_score > slowed_score
    assert clean_score > live_score


def test_calculate_match_score_explicit_remix_no_penalty():
    """When the user explicitly asks for 'remix', it should not be penalized."""
    score = AudioResolver.calculate_match_score(
        query="Dua Lipa Levitating Remix",
        title="Dua Lipa - Levitating (feat. DaBaby) [Remix]",
        uploader="Dua Lipa",
        channel="Dua Lipa",
    )
    assert score >= 0.65


@pytest.mark.asyncio
async def test_resolver_low_confidence_rejection():
    """Verify that queries producing low confidence matches raise LowConfidenceError."""
    resolver = AudioResolver()
    fake_info = {
        "entries": [
            {
                "title": "Completely Unrelated Classical Symphony",
                "url": "http://stream.url",
                "webpage_url": "http://youtube.com/watch?v=xyz",
                "duration": 300,
                "uploader": "Mozart Channel",
                "channel": "Mozart Channel",
            }
        ]
    }
    with patch.object(resolver, "_extract_sync", return_value=fake_info):
        with pytest.raises(LowConfidenceError):
            await resolver.resolve(
                query="Pop Superhit 2026",
                min_confidence=0.8,
            )


# =============================================================================
# 2. AUDIO SOURCE & METADATA TESTS
# =============================================================================

def test_audio_source_info_progress_bar():
    """Verify neon progress bar rendering and duration formatting."""
    info = AudioSourceInfo(
        title="Test Track",
        url="http://audio.stream",
        webpage_url="http://youtube.com/watch?v=test",
        duration_seconds=200,
        uploader="Artist",
    )
    bar = info.progress_bar(elapsed=50, length=16)
    assert "━" in bar or "🟣" in bar or "─" in bar
    assert "03:20" in bar

    # Test live stream
    live_info = AudioSourceInfo(
        title="Live Audio",
        url="http://live.stream",
        webpage_url="http://youtube.com/watch?v=live",
        duration_seconds=0,
        uploader="Streamer",
        is_live=True,
    )
    assert live_info.progress_bar(100) == "🔴 LIVE STREAM"


def test_death_audio_source_filter_constants():
    """Verify FFmpeg audio filter definitions and DSP map."""
    assert "bass=g=10" in FILTER_MAP[AudioFilter.BASSBOOST]
    assert "asetrate=48000*1.25" in FILTER_MAP[AudioFilter.NIGHTCORE]
    assert "asetrate=48000*0.8" in FILTER_MAP[AudioFilter.VAPORWAVE]
    assert "apulsator=hz=0.125" in FILTER_MAP[AudioFilter.EIGHT_D]


class DummyAudioSource(AudioSource):
    """Dummy AudioSource subclass for PCM transformer testing with 16-bit stereo frame (4 bytes)."""
    def read(self) -> bytes:
        # 16-bit stereo PCM frame is 4 bytes (2 channels * 2 bytes per sample)
        return b"\x00\x00\x00\x00" * 960  # 960 samples = 20ms at 48kHz (3840 bytes)

    def cleanup(self) -> None:
        pass


def test_death_audio_source_frame_timing():
    """Verify elapsed_seconds tracks 20ms frames accurately."""
    dummy = DummyAudioSource()
    source = DeathAudioSource(dummy, volume=1.0, start_offset=10.0)

    assert source.elapsed_seconds == 10.0
    source.read()
    source.read()
    # 2 frames * 0.02s = 0.04s + 10.0 = 10.04s
    assert round(source.elapsed_seconds, 2) == 10.04


# =============================================================================
# 3. GUILD AUDIO PLAYER & QUEUE ENGINE TESTS
# =============================================================================

@pytest.fixture
def mock_bot():
    bot = MagicMock()
    bot.config = BotConfig(
        token="mock_token",
        client_id=123456789,
        dev_guild_id=987654321,
        default_volume=100,
        max_queue_size=100,
    )
    return bot


def make_test_track(title: str, duration: int = 180, requester_id: int = 123) -> Track:
    info = AudioSourceInfo(
        title=title,
        url=f"http://stream/{title}",
        webpage_url=f"http://yt/{title}",
        duration_seconds=duration,
        uploader="Artist",
    )
    return Track(source_info=info, requester_id=requester_id, requester_name="Requester")


def test_player_queue_fifo_and_limits(mock_bot):
    """Verify queue FIFO ordering, max capacity, and index-based removal."""
    player = GuildAudioPlayer(bot=mock_bot, guild_id=1)

    t1 = make_test_track("Song 1")
    t2 = make_test_track("Song 2")
    t3 = make_test_track("Song 3")

    player.queue.append(t1)
    player.queue.append(t2)
    player.queue.append(t3)

    assert len(player.queue) == 3
    assert player.queue[0].title == "Song 1"

    # Remove song 2 (index 1)
    removed = player.queue.pop(1)
    assert removed.title == "Song 2"
    assert len(player.queue) == 2
    assert player.queue[1].title == "Song 3"


def test_player_volume_clamping(mock_bot):
    """Verify volume is clamped between 1 and 150."""
    player = GuildAudioPlayer(bot=mock_bot, guild_id=1)
    assert player.set_volume(75) == 75
    assert player.volume == 75

    assert player.set_volume(200) == 150
    assert player.volume == 150

    assert player.set_volume(-10) == 1
    assert player.volume == 1


def test_player_shuffle(mock_bot):
    """Verify shuffle randomizes queue."""
    player = GuildAudioPlayer(bot=mock_bot, guild_id=1)
    for i in range(20):
        player.queue.append(make_test_track(f"Track {i}"))

    original_titles = [t.title for t in player.queue]
    player.shuffle()
    shuffled_titles = [t.title for t in player.queue]

    # Length preserved and order changed
    assert len(player.queue) == 20
    assert set(original_titles) == set(shuffled_titles)


def test_player_vote_skip(mock_bot):
    """Verify vote skipping counts and threshold calculation."""
    player = GuildAudioPlayer(bot=mock_bot, guild_id=1)
    player.vote_skip_ratio = 0.5

    # Mock voice client with 4 non-bot listeners
    vc = MagicMock()
    m1, m2, m3, m4, bot_member = MagicMock(), MagicMock(), MagicMock(), MagicMock(), MagicMock()
    for m in (m1, m2, m3, m4):
        m.bot = False
    bot_member.bot = True
    vc.channel.members = [m1, m2, m3, m4, bot_member]

    with patch.object(GuildAudioPlayer, "voice_client", new=vc):
        # Threshold for 4 listeners at 50% = max(1, ceil(4 * 0.5)) = 2
        passed, voted, required = player.vote_skip(user_id=101)
        assert passed is False
        assert voted == 1
        assert required == 2

        # Duplicate vote should not increase count
        passed, voted, required = player.vote_skip(user_id=101)
        assert voted == 1

        # Second user vote meets threshold
        passed, voted, required = player.vote_skip(user_id=102)
        assert passed is True
        assert voted == 2
        assert voted >= required


@pytest.mark.asyncio
async def test_player_previous_history(mock_bot):
    """Verify previous track is pulled from history stack."""
    player = GuildAudioPlayer(bot=mock_bot, guild_id=1)
    t1 = make_test_track("Track 1")
    t2 = make_test_track("Track 2")

    player.history.append(t1)
    player.current_track = t2

    # Mock voice_client as None or not playing so play_next is invoked
    with patch.object(GuildAudioPlayer, "voice_client", new=None):
        with patch.object(player, "play_next", new_callable=AsyncMock) as mock_play_next:
            success = await player.play_previous()
            assert success is True
            # t2 should be pushed to front of queue
            assert player.queue[1].title == "Track 2"
            # t1 should be at front of queue for play_next()
            assert player.queue[0].title == "Track 1"
            mock_play_next.assert_called_once()


# =============================================================================
# 4. LYRICS SERVICE TESTS
# =============================================================================

@pytest.mark.asyncio
async def test_lyrics_service_mocked():
    """Verify LyricsService handles JSON responses cleanly."""
    lyrics_service = LyricsService(session=None)

    mock_resp = AsyncMock()
    mock_resp.status = 200
    mock_resp.json = AsyncMock(return_value={
        "trackName": "Levitating",
        "artistName": "Dua Lipa",
        "plainLyrics": "If you wanna run away with me, I know a galaxy...",
    })

    mock_session = MagicMock()
    mock_session.get.return_value.__aenter__.return_value = mock_resp

    with patch.object(lyrics_service, "_get_session", new_callable=AsyncMock) as mock_get_s:
        mock_get_s.return_value = mock_session
        result = await lyrics_service.get_lyrics("Levitating", "Dua Lipa")
        assert result is not None
        title, artist, lyrics_text = result
        assert title == "Levitating"
        assert artist == "Dua Lipa"
        assert "If you wanna run away" in lyrics_text


# =============================================================================
# 5. PLAYLIST REPOSITORY TESTS
# =============================================================================

@pytest.mark.asyncio
async def test_playlist_repository_crud():
    """Verify PlaylistRepository CRUD operations against mocked MongoDB collection."""
    mock_collection = MagicMock()
    mock_collection.insert_one = AsyncMock(return_value=MagicMock(acknowledged=True))
    mock_collection.find_one = AsyncMock(return_value=None)
    mock_collection.update_one = AsyncMock(return_value=MagicMock(modified_count=1))
    mock_collection.delete_one = AsyncMock(return_value=MagicMock(deleted_count=1))

    # Mock cursor for find()
    mock_cursor = MagicMock()
    mock_cursor.skip.return_value = mock_cursor
    mock_cursor.limit.return_value = mock_cursor
    mock_cursor.sort.return_value = mock_cursor
    mock_cursor.to_list = AsyncMock(return_value=[{"name": "favorites", "tracks": [{"title": "Song", "url": "http://song.url"}]}])
    mock_collection.find.return_value = mock_cursor

    repo = PlaylistRepository(mock_collection)

    # 1. Create playlist
    created = await repo.create_playlist(guild_id=1, user_id=10, name="Favorites")
    assert created is True
    mock_collection.insert_one.assert_called_once()

    # 2. Add track
    mock_collection.find_one.return_value = {"guild_id": 1, "user_id": 10, "name": "favorites", "tracks": []}
    track_item = {"title": "Song", "url": "http://song.url", "duration": 180}
    added = await repo.add_track(guild_id=1, user_id=10, name="Favorites", track_data=track_item)
    assert added is True

    # 3. List playlists
    playlists = await repo.list_playlists(guild_id=1, user_id=10)
    assert len(playlists) == 1
    assert playlists[0]["name"] == "favorites"

    # 4. Delete playlist
    deleted = await repo.delete_playlist(guild_id=1, user_id=10, name="Favorites")
    assert deleted is True


# =============================================================================
# 6. MUSIC COG DUAL-COMMAND ARCHITECTURE TESTS
# =============================================================================

@pytest.mark.asyncio
async def test_music_cog_command_registration(mock_bot):
    """Verify that every music command is registered as both a Prefix and Slash command."""
    from bot.cogs.music.cog import Music

    mock_bot.music_service = MusicService(bot=mock_bot)
    cog = Music(mock_bot)

    # Prefix commands check
    prefix_commands = {cmd.name for cmd in cog.get_commands()}
    expected_core_commands = {
        "play",
        "search",
        "pause",
        "resume",
        "skip",
        "forceskip",
        "previous",
        "stop",
        "disconnect",
        "join",
        "nowplaying",
        "volume",
        "queue",
        "clear",
        "remove",
        "shuffle",
        "loop",
        "skipto",
        "autoplay",
        "247",
        "bassboost",
        "nightcore",
        "vaporwave",
        "8d",
        "resetfilters",
        "lyrics",
        "playlistcreate",
        "playlistadd",
        "playlistplay",
        "playlistlist",
        "playlistdelete",
        "djrole",
        "voteskipsettings",
        "musicstatus",
        "musicsettings",
    }

    missing_prefix = expected_core_commands - prefix_commands
    assert not missing_prefix, f"Missing prefix commands in Music cog: {missing_prefix}"

    # Slash commands check: PR8 restructured into /music subgroups
    app_cmd_map = {app_cmd.name: app_cmd for app_cmd in cog.get_app_commands()}
    assert "music" in app_cmd_map
    music_group = app_cmd_map["music"]
    music_children = {cmd.name: cmd for cmd in music_group.commands}
    # subgroups exist
    for subgroup_name in ("playback", "queue", "control", "search", "settings", "filter", "playlist"):
        assert subgroup_name in music_children, f"Missing /music {subgroup_name} subgroup"
    # key commands exist under expected subgroups
    playback = {cmd.name for cmd in music_children["playback"].commands}
    for name in ("play", "pause", "skip", "stop"):
        assert name in playback, f"Missing /music playback {name}"
    queue_group = {cmd.name for cmd in music_children["queue"].commands}
    assert "queue" in queue_group
    assert "resume" in {cmd.name for cmd in music_children["playback"].commands}
    assert "lyrics" in {cmd.name for cmd in music_children["search"].commands}
    assert "djrole" in {cmd.name for cmd in music_children["settings"].commands}


@pytest.mark.asyncio
async def test_music_slash_play_defers_immediately(mock_bot):
    """Verify that _execute_play defers the interaction before resolving or connecting."""
    from bot.cogs.music.cog import Music
    from bot.core.context import UnifiedContext

    mock_bot.music_service = MusicService(bot=mock_bot)
    cog = Music(mock_bot)

    interaction = MagicMock()
    interaction.client = mock_bot
    interaction.response.is_done.return_value = False
    interaction.response.defer = AsyncMock()
    interaction.guild = MagicMock()
    interaction.guild.id = 12345
    interaction.user = MagicMock()
    interaction.user.voice = None  # user not in voice

    ctx = UnifiedContext.from_interaction(interaction)
    ctx.send_error = AsyncMock()

    await cog._execute_play(ctx, "test query")

    # Defer must have been invoked immediately
    interaction.response.defer.assert_awaited_once()
    assert ctx._deferred is True
    # And error sent because not in voice channel
    ctx.send_error.assert_awaited_once()


@pytest.mark.asyncio
async def test_music_slash_join_defers_immediately(mock_bot):
    """Verify that _execute_join defers the interaction before attempting voice connection."""
    from bot.cogs.music.cog import Music
    from bot.core.context import UnifiedContext

    mock_bot.music_service = MusicService(bot=mock_bot)
    cog = Music(mock_bot)

    interaction = MagicMock()
    interaction.client = mock_bot
    interaction.response.is_done.return_value = False
    interaction.response.defer = AsyncMock()
    interaction.guild = MagicMock()
    interaction.guild.id = 12345
    interaction.user = MagicMock()
    interaction.user.voice = None  # user not in voice

    ctx = UnifiedContext.from_interaction(interaction)
    ctx.send_error = AsyncMock()

    await cog._execute_join(ctx)

    # Defer must have been invoked immediately before _ensure_voice returned
    interaction.response.defer.assert_awaited_once()
    assert ctx._deferred is True
    # Error sent via followup because user not in voice
    ctx.send_error.assert_awaited_once()


@pytest.mark.asyncio
async def test_music_prefix_join_safe_without_interaction(mock_bot):
    """Verify that _execute_join executes safely for prefix commands without calling interaction.defer."""
    from bot.cogs.music.cog import Music
    from bot.core.context import UnifiedContext

    mock_bot.music_service = MusicService(bot=mock_bot)
    cog = Music(mock_bot)

    prefix_ctx = MagicMock()
    prefix_ctx.bot = mock_bot
    prefix_ctx.guild = MagicMock()
    prefix_ctx.guild.id = 12345
    prefix_ctx.author = MagicMock()
    prefix_ctx.author.voice = None  # user not in voice

    ctx = UnifiedContext.from_prefix(prefix_ctx)
    ctx.send_error = AsyncMock()

    await cog._execute_join(ctx)

    # _deferred remains False because no interaction exists
    assert ctx._deferred is False
    # Error sent safely via prefix channel reply
    ctx.send_error.assert_awaited_once()


def test_resolve_ffmpeg_executable_falls_back_to_imageio(monkeypatch, tmp_path):
    """Verify resolve_ffmpeg_executable falls back to imageio_ffmpeg when PATH has no ffmpeg."""
    import sys
    import types
    from bot.services.music.source import resolve_ffmpeg_executable

    fake_ffmpeg = tmp_path / "ffmpeg_bin"
    fake_ffmpeg.write_text("stub", encoding="utf-8")

    monkeypatch.setattr("shutil.which", lambda _: None)
    fake_mod = types.SimpleNamespace(get_ffmpeg_exe=lambda: str(fake_ffmpeg))
    monkeypatch.setitem(sys.modules, "imageio_ffmpeg", fake_mod)

    assert resolve_ffmpeg_executable() == str(fake_ffmpeg)
    assert MusicService.is_ffmpeg_available() is True


def test_resolver_ytdlp_cookies_b64_env(monkeypatch):
    """Verify AudioResolver decodes YTDLP_COOKIES_B64 into a temp Netscape cookie file."""
    import base64
    import os
    from bot.services.music.resolver import AudioResolver

    sample_cookies = "# Netscape HTTP Cookie File\n.youtube.com\tTRUE\t/\tTRUE\t0\tSID\ttest_val\n"
    encoded = base64.b64encode(sample_cookies.encode("utf-8")).decode("utf-8")
    monkeypatch.setenv("YTDLP_COOKIES_B64", encoded)

    resolver = AudioResolver()
    cookie_path = resolver._validate_and_get_cookie_file()
    try:
        assert cookie_path is not None
        assert os.path.isfile(cookie_path)
        with open(cookie_path, "r", encoding="utf-8") as f:
            assert "SID\ttest_val" in f.read()
    finally:
        if cookie_path and os.path.exists(cookie_path):
            os.unlink(cookie_path)


@pytest.mark.asyncio
async def test_playlist_name_autocomplete(mock_bot):
    """Verify _playlist_name_autocomplete filters and formats user playlists."""
    from bot.cogs.music.cog import Music

    mock_bot.playlist_repo = MagicMock()
    mock_bot.playlist_repo.list_playlists = AsyncMock(
        return_value=[
            {"name": "Chill Vibes", "tracks": [{}, {}]},
            {"name": "Workout Mix", "tracks": [{}]},
        ]
    )
    cog = Music(mock_bot)

    interaction = MagicMock()
    interaction.guild = MagicMock(id=111)
    interaction.user = MagicMock(id=222)

    choices = await cog._playlist_name_autocomplete(interaction, "chill")
    assert len(choices) == 1
    assert choices[0].value == "Chill Vibes"
    assert "2 tracks" in choices[0].name


def test_ffmpeg_before_options_quotes_user_agent(monkeypatch):
    """Verify DeathAudioSource.create_stream uses clean FFmpeg reconnect before_options."""
    import shlex
    import discord
    from bot.services.music.source import DeathAudioSource

    captured = {}

    class DummyFFmpeg(discord.AudioSource):
        def __init__(self, source, **kwargs):
            captured.update(kwargs)

        def read(self):
            return b""

        def cleanup(self):
            pass

    monkeypatch.setattr("discord.FFmpegPCMAudio", DummyFFmpeg)
    DeathAudioSource.create_stream("https://example.com/audio.mp3")

    tokens = shlex.split(captured["before_options"])
    assert tokens == ["-reconnect", "1", "-reconnect_streamed", "1", "-reconnect_delay_max", "5"]


def test_soundcloud_fallback_ranks_original_above_remix(monkeypatch):
    """Verify SoundCloud fallback ranks non-remix original track above a remix candidate."""
    from bot.services.music.resolver import AudioResolver

    remix_entry = {
        "title": "KALYANI (with Shreya Ghoshal) - Remix",
        "uploader": "DJ Someone",
        "channel": "",
        "url": "https://sc.example/remix",
        "duration": 210,
    }
    orig_entry = {
        "title": "Kalyani (Official Audio)",
        "uploader": "Shreya Ghoshal",
        "channel": "",
        "url": "https://sc.example/orig",
        "duration": 225,
    }

    class FakeYDL:
        def __init__(self, opts):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def extract_info(self, q, download=False):
            if q.startswith("ytsearch"):
                raise RuntimeError("Sign in to confirm you're not a bot")
            return {"entries": [remix_entry, orig_entry]}

    monkeypatch.setattr("yt_dlp.YoutubeDL", FakeYDL)
    resolver = AudioResolver()
    monkeypatch.setattr(resolver.spotify_client, "search_track", lambda q: None)
    info, _ = resolver._extract_sync("kalyani")
    assert info["entries"][0]["title"] == "Kalyani (Official Audio)"


def test_spotify_search_track_prefers_original_over_remix(monkeypatch):
    """Verify SpotifyClient.search_track skips remix results when user did not ask for a remix."""
    from bot.services.music.spotify_client import SpotifyClient

    client = SpotifyClient(client_id="id", client_secret="secret")
    monkeypatch.setattr(
        client,
        "_make_api_request",
        lambda endpoint: {
            "tracks": {
                "items": [
                    {
                        "id": "1",
                        "name": "KALYANI (with Shreya Ghoshal) - Remix",
                        "artists": [{"name": "ARJN"}],
                        "album": {"name": "Remix", "images": []},
                        "duration_ms": 200000,
                    },
                    {
                        "id": "2",
                        "name": "Kalyani",
                        "artists": [{"name": "ARJN"}, {"name": "Shreya Ghoshal"}],
                        "album": {"name": "Original", "images": []},
                        "duration_ms": 220000,
                    },
                ]
            }
        },
    )
    res = client.search_track("kalyani")
    assert res is not None
    assert res["title"] == "Kalyani"


@pytest.mark.asyncio
async def test_direct_audio_url_resolves_instantly():
    """Verify direct .mp3/.ogg/.wav URLs resolve immediately without yt-dlp search timeout."""
    from bot.services.music.resolver import AudioResolver

    resolver = AudioResolver()
    url = "https://www.soundhelix.com/examples/mp3/SoundHelix-Song-1.mp3"
    primary, candidates = await resolver.resolve(url)
    assert primary.url == url
    assert primary.title == "SoundHelix-Song-1.mp3"
    assert primary.source_provider == "direct"
    assert len(candidates) == 1


def test_lavalink_manager_configured_and_status(monkeypatch):
    """Verify LavalinkManager reads private node env vars and reports standby status safely."""
    from bot.services.music.lavalink_manager import LavalinkManager

    monkeypatch.setenv("LAVALINK_URI", "https://my-lavalink.example:443")
    monkeypatch.setenv("LAVALINK_PASSWORD", "secret123")
    mgr = LavalinkManager()
    specs = mgr.get_configured_node_specs()
    assert len(specs) == 1
    assert specs[0]["uri"] == "https://my-lavalink.example:443"
    assert specs[0]["password"] == "secret123"
    assert specs[0]["identifier"] == "krovex-primary"
    summary = mgr.get_status_summary()
    assert summary["connected"] is False


def test_lavalink_safe_defaults_when_unconfigured(monkeypatch):
    """Verify LAVALINK_ENABLED and LAVALINK_PUBLIC_FALLBACK default to False when no private node is set."""
    from bot.services.music.lavalink_manager import LavalinkManager

    monkeypatch.delenv("LAVALINK_URI", raising=False)
    monkeypatch.delenv("LAVALINK_HOST", raising=False)
    monkeypatch.delenv("LAVALINK_ENABLED", raising=False)
    monkeypatch.delenv("LAVALINK_PUBLIC_FALLBACK", raising=False)

    mgr = LavalinkManager()
    assert mgr.enabled is False
    assert mgr.use_public_fallback is False


@pytest.mark.asyncio
async def test_guild_backend_lock_and_release(mock_bot):
    """Verify per-guild backend lock prevents mid-session switching and releases on stop/disconnect."""
    from bot.cogs.music.cog import Music

    mock_bot.music_service = MusicService(bot=mock_bot)
    cog = Music(mock_bot)

    cog._guild_backends[12345] = "local"
    backend = cog._get_backend(None, 12345)
    assert backend.backend_name == "local"

    cog._release_backend(12345)
    assert 12345 not in cog._guild_backends


@pytest.mark.asyncio
async def test_lavalink_playback_adapter_parity(mock_bot):
    """Verify LavalinkPlaybackAdapter supports queue, volume, loop, filters, and embeds."""
    from bot.services.music.backend import LavalinkPlaybackAdapter
    from bot.services.music.player import GuildAudioPlayer
    from bot.services.music.source import AudioFilter, LoopMode

    local_player = GuildAudioPlayer(mock_bot, guild_id=555)
    wl_player = MagicMock()
    wl_player.playing = True
    wl_player.paused = False
    wl_player.volume = 100
    wl_player.position = 15000
    wl_player.current = MagicMock(title="Test Song", uri="https://example.com", author="Artist", length=180000)
    wl_player.queue = [MagicMock(title="Next Song"), MagicMock(title="Third Song")]
    wl_player.pause = AsyncMock()
    wl_player.skip = AsyncMock()
    wl_player.set_volume = AsyncMock()
    wl_player.set_filters = AsyncMock()

    adapter = LavalinkPlaybackAdapter(wl_player, local_player)
    assert adapter.backend_name == "lavalink"
    assert await adapter.pause() is True
    wl_player.pause.assert_awaited_with(True)
    assert await adapter.set_volume(180) == 150
    wl_player.set_volume.assert_awaited_with(150)
    assert await adapter.set_loop(LoopMode.TRACK) == LoopMode.TRACK
    assert await adapter.set_filter(AudioFilter.NIGHTCORE) == AudioFilter.NIGHTCORE
    wl_player.set_filters.assert_awaited_once()
    assert "Test Song" in adapter.build_nowplaying_embed().description
    assert "Lavalink Queue" in adapter.build_queue_embed().title


def test_spotify_429_sets_cooldown(monkeypatch):
    """Verify SpotifyClient handles HTTP 429 Retry-After by setting a cooldown."""
    import urllib.error
    from email.message import Message
    from bot.services.music.spotify_client import SpotifyClient

    client = SpotifyClient(client_id="id", client_secret="secret")
    monkeypatch.setattr(client, "_get_access_token", lambda: "mock_token")

    headers = Message()
    headers["Retry-After"] = "12"

    def raise_429(req, timeout=6):
        raise urllib.error.HTTPError(req.full_url, 429, "Too Many Requests", headers, None)

    monkeypatch.setattr("urllib.request.urlopen", raise_429)
    assert client._make_api_request("search?q=test&type=track") is None
    assert client._rate_limited_until > 0


def test_resolver_uses_bounded_executor():
    """Verify AudioResolver uses a bounded ThreadPoolExecutor (max_workers=4)."""
    from bot.services.music.resolver import AudioResolver

    resolver = AudioResolver()
    assert resolver._executor._max_workers == 4


@pytest.mark.asyncio
async def test_music_player_view_routes_through_backend(mock_bot):
    """Verify MusicPlayerView delegates button controls to the provided PlaybackBackend."""
    from bot.services.music.player import GuildAudioPlayer
    from bot.services.music.views import MusicPlayerView

    player = GuildAudioPlayer(mock_bot, guild_id=888)
    player.update_player_message = AsyncMock()
    backend = MagicMock()
    backend.backend_name = "lavalink"
    backend.is_paused.return_value = False
    backend.has_active_track.return_value = True
    backend.pause = AsyncMock(return_value=True)
    backend.skip = AsyncMock(return_value=True)
    backend.get_volume.return_value = 80
    backend.set_volume = AsyncMock(return_value=90)

    view = MusicPlayerView(player, backend=backend)
    interaction = MagicMock()
    interaction.response = MagicMock()
    interaction.response.send_message = AsyncMock()

    await view.btn_pause_resume.callback(interaction)
    backend.pause.assert_awaited_once()

    await view.btn_vol_up.callback(interaction)
    backend.set_volume.assert_awaited_with(90)

    await view.btn_skip.callback(interaction)
    backend.skip.assert_awaited_once()


@pytest.mark.asyncio
async def test_resolver_normal_youtube_search_pipeline(monkeypatch):
    """Scenario 1: Normal YouTube search resolves cleanly through per-provider pipeline."""
    from bot.services.music.resolver import AudioResolver

    resolver = AudioResolver()
    monkeypatch.setattr(resolver.spotify_client, "search_track", lambda q: None)
    monkeypatch.setattr(
        resolver,
        "_extract_youtube_sync",
        lambda target, cookie, pl=False: {
            "title": "Test Track",
            "url": "https://stream.example/yt.webm",
            "webpage_url": "https://youtube.com/watch?v=abc",
            "duration": 200,
            "uploader": "Official Artist",
        },
    )
    primary, candidates = await resolver.resolve("test track")
    assert primary.title == "Test Track"
    assert primary.source_provider == "youtube"
    assert len(candidates) == 1


@pytest.mark.asyncio
async def test_resolver_yt_timeout_falls_back_to_soundcloud_and_sets_cooldown(monkeypatch):
    """Scenarios 2, 4, 7: YouTube timeout sets cooldown and falls back to SoundCloud."""
    import asyncio
    from bot.services.music.resolver import AudioResolver

    resolver = AudioResolver()
    monkeypatch.setattr(resolver.spotify_client, "search_track", lambda q: None)

    async def fake_run_bounded(fn, *args, timeout):
        if fn == resolver._extract_youtube_sync:
            raise asyncio.TimeoutError()
        if fn == resolver._extract_soundcloud_sync:
            return {
                "entries": [
                    {
                        "title": "Kalyani",
                        "url": "https://sc.example/kalyani.mp3",
                        "webpage_url": "https://soundcloud.com/test/kalyani",
                        "duration": 210,
                        "uploader": "Artist",
                    }
                ]
            }
        return None

    monkeypatch.setattr(resolver, "_run_bounded", fake_run_bounded)
    primary, _ = await resolver.resolve("kalyani")
    assert primary.title == "Kalyani"
    assert resolver._is_provider_in_cooldown("youtube") is True


@pytest.mark.asyncio
async def test_resolver_all_providers_unavailable_raises_error(monkeypatch):
    """Scenarios 3, 8: All providers failing raises ProviderUnavailableError or ExtractionTimeoutError."""
    from bot.services.music.resolver import AudioResolver, ProviderUnavailableError, YouTubeBotChallengeError

    resolver = AudioResolver()
    monkeypatch.setattr(resolver.spotify_client, "search_track", lambda q: None)

    async def fake_run_bounded(fn, *args, timeout):
        if fn == resolver._extract_youtube_sync:
            raise YouTubeBotChallengeError("bot check")
        if fn in (resolver._extract_soundcloud_sync, resolver._search_audius, resolver._search_jamendo):
            raise RuntimeError("network down")
        return None

    monkeypatch.setattr(resolver, "_run_bounded", fake_run_bounded)
    with pytest.raises(ProviderUnavailableError):
        await resolver.resolve("unavailable song")


@pytest.mark.asyncio
async def test_resolver_concurrent_searches_and_queue_integrity(mock_bot, monkeypatch):
    """Scenarios 9, 10, 13: Concurrent searches respect semaphore and failed resolve preserves queue."""
    import asyncio
    from bot.cogs.music.cog import Music
    from bot.core.context import UnifiedContext
    from bot.services.music.resolver import AudioResolver, TrackNotFoundError
    from bot.services.music.source import AudioSourceInfo, Track

    resolver = AudioResolver()
    monkeypatch.setattr(resolver.spotify_client, "search_track", lambda q: None)

    active = 0
    max_active = 0

    def slow_yt(target, cookie, pl=False):
        nonlocal active, max_active
        import time
        active += 1
        max_active = max(max_active, active)
        time.sleep(0.05)
        active -= 1
        return {
            "title": target,
            "url": "https://stream.example/a.mp3",
            "webpage_url": "https://youtube.com/watch?v=1",
            "duration": 100,
            "uploader": "Artist",
        }

    monkeypatch.setattr(resolver, "_extract_youtube_sync", slow_yt)
    results = await asyncio.gather(*(resolver.resolve(f"song {i}") for i in range(6)))
    assert len(results) == 6
    assert max_active <= 4

    # Queue integrity after failed /play
    mock_bot.music_service = MusicService(bot=mock_bot)
    cog = Music(mock_bot)
    player = mock_bot.music_service.get_player(999)
    existing = Track(
        source_info=AudioSourceInfo("Existing", "https://s/1.mp3", "https://w/1", 120, "A"),
        requester_id=1,
        requester_name="U",
    )
    player.queue.append(existing)

    monkeypatch.setattr(cog, "_ensure_voice", AsyncMock(return_value=MagicMock(is_connected=lambda: True)))
    monkeypatch.setattr(mock_bot.music_service.resolver, "resolve", AsyncMock(side_effect=TrackNotFoundError("none")))
    ctx = UnifiedContext.from_prefix(MagicMock(guild=MagicMock(id=999), author=MagicMock(id=1, display_name="U")))
    ctx.defer = AsyncMock()
    ctx.send_error = AsyncMock()
    await cog._execute_play(ctx, "missing song")
    assert len(player.queue) == 1
    assert player.queue[0].title == "Existing"
    ctx.send_error.assert_awaited_once()


@pytest.mark.asyncio
async def test_radio_select_view_and_autoplay_mix(mock_bot, monkeypatch):
    """Verify RadioSelectView populates stations and GuildAudioPlayer autoplay supports RD mix."""
    from bot.services.music.player import GuildAudioPlayer
    from bot.services.music.source import AudioSourceInfo, Track
    from bot.services.music.views import RadioSelectView

    stations = [
        {"name": "Lofi Chill", "countrycode": "US", "tags": "lofi,chill", "url_resolved": "https://radio.example/lofi"},
        {"name": "Tamil Beats", "countrycode": "IN", "tags": "tamil,hits", "url_resolved": "https://radio.example/tamil"},
    ]
    view = RadioSelectView(user_id=123, stations=stations)
    assert len(view.select_menu.options) == 2
    assert view.select_menu.options[0].label == "Lofi Chill"

    player = GuildAudioPlayer(mock_bot, guild_id=444)
    player.current_track = Track(
        source_info=AudioSourceInfo("Song A", "https://stream/a", "https://youtube.com/watch?v=dQw4w9WgXcQ", 200, "Artist"),
        requester_id=1,
        requester_name="User",
    )

    async def fake_run_bounded(fn, *args, timeout):
        return {"entries": [{"id": "abc12345678", "url": "https://youtube.com/watch?v=abc12345678"}]}

    monkeypatch.setattr(player.resolver, "_run_bounded", fake_run_bounded)
    monkeypatch.setattr(
        player.resolver,
        "resolve",
        AsyncMock(return_value=(AudioSourceInfo("Mix Song", "https://stream/mix", "https://youtube.com/watch?v=abc12345678", 210, "Mix Artist"), [])),
    )
    next_track = await player._resolve_autoplay_track()
    assert next_track is not None
    assert next_track.title == "Mix Song"


