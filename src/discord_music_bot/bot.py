from __future__ import annotations

import asyncio
from collections import defaultdict, deque
from dataclasses import dataclass
import functools
import logging
import os
from typing import Any

import discord
from discord.ext import commands
import yt_dlp

from .formatting import format_duration, normalize_query

LOGGER = logging.getLogger(__name__)

YTDL_OPTIONS: dict[str, Any] = {
    "format": "bestaudio/best",
    "noplaylist": False,
    "quiet": True,
    "skip_download": True,
    "no_warnings": True,
}

FFMPEG_BEFORE_OPTIONS = "-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5"


@dataclass(frozen=True, slots=True)
class Track:
    title: str
    stream_url: str
    webpage_url: str
    duration: int | float | None = None
    thumbnail: str | None = None
    uploader: str | None = None


def _track_from_entry(entry: dict[str, Any]) -> Track | None:
    stream_url = entry.get("url")
    if not stream_url:
        formats = entry.get("formats") or []
        audio_formats = [
            item
            for item in formats
            if item.get("url")
            and item.get("acodec") != "none"
            and item.get("vcodec") == "none"
        ]
        selected = audio_formats[-1] if audio_formats else (formats[-1] if formats else None)
        stream_url = selected.get("url") if selected else None

    if not stream_url:
        return None

    webpage_url = (
        entry.get("webpage_url")
        or entry.get("original_url")
        or entry.get("url")
        or ""
    )
    return Track(
        title=entry.get("title") or "Unknown title",
        stream_url=stream_url,
        webpage_url=webpage_url,
        duration=entry.get("duration"),
        thumbnail=entry.get("thumbnail"),
        uploader=entry.get("uploader"),
    )


async def extract_tracks(query: str) -> list[Track]:
    """Resolve a URL or search term without blocking Discord's event loop."""
    loop = asyncio.get_running_loop()
    extractor = yt_dlp.YoutubeDL(YTDL_OPTIONS)
    request = functools.partial(
        extractor.extract_info,
        normalize_query(query),
        download=False,
    )
    data = await loop.run_in_executor(None, request)

    entries = data.get("entries") if isinstance(data, dict) else None
    raw_entries = [item for item in entries if item] if entries is not None else [data]
    tracks = [track for item in raw_entries if (track := _track_from_entry(item))]
    if not tracks:
        raise ValueError("No playable audio was found.")
    return tracks


class MusicCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.queues: dict[int, deque[Track]] = defaultdict(deque)

    async def _ensure_voice(self, ctx: commands.Context[commands.Bot]) -> discord.VoiceClient:
        if ctx.guild is None:
            raise commands.CommandError("Music commands can only be used in a server.")

        voice = ctx.guild.voice_client
        if voice is None:
            author_voice = getattr(ctx.author, "voice", None)
            if author_voice is None or author_voice.channel is None:
                raise commands.CommandError("Join a voice channel first.")
            voice = await author_voice.channel.connect()
        return voice

    def _audio_source(self, track: Track) -> discord.PCMVolumeTransformer:
        executable = os.getenv("FFMPEG_EXECUTABLE", "ffmpeg")
        source = discord.FFmpegPCMAudio(
            track.stream_url,
            executable=executable,
            before_options=FFMPEG_BEFORE_OPTIONS,
            options="-vn",
        )
        return discord.PCMVolumeTransformer(source, volume=0.5)

    async def _play_next(
        self,
        guild: discord.Guild,
        channel: discord.abc.Messageable,
    ) -> None:
        voice = guild.voice_client
        queue = self.queues[guild.id]
        if voice is None or not voice.is_connected():
            queue.clear()
            return
        if not queue:
            await channel.send("The queue is now empty.")
            return

        track = queue.popleft()
        event_loop = asyncio.get_running_loop()

        def after_playback(error: Exception | None) -> None:
            if error:
                LOGGER.error("Playback failed", exc_info=error)
            future = asyncio.run_coroutine_threadsafe(
                self._play_next(guild, channel),
                event_loop,
            )
            future.add_done_callback(self._log_future_error)

        voice.play(self._audio_source(track), after=after_playback)

        embed = discord.Embed(title="Now playing", color=discord.Color.blue())
        embed.add_field(name="Title", value=track.title, inline=False)
        embed.add_field(name="Duration", value=format_duration(track.duration), inline=True)
        embed.add_field(name="Uploader", value=track.uploader or "Unknown", inline=True)
        if track.webpage_url:
            embed.add_field(
                name="Source",
                value=f"[Open link]({track.webpage_url})",
                inline=False,
            )
        if track.thumbnail:
            embed.set_thumbnail(url=track.thumbnail)
        await channel.send(embed=embed)

    @staticmethod
    def _log_future_error(future: asyncio.Future[None]) -> None:
        try:
            future.result()
        except Exception:
            LOGGER.exception("Could not advance the queue")

    @commands.command(name="join")
    async def join(self, ctx: commands.Context[commands.Bot]) -> None:
        """Join the command author's voice channel."""
        await self._ensure_voice(ctx)
        await ctx.send("Connected to your voice channel.")

    @commands.command(name="leave")
    async def leave(self, ctx: commands.Context[commands.Bot]) -> None:
        """Disconnect and clear the server queue."""
        if ctx.guild is None or ctx.guild.voice_client is None:
            await ctx.send("I'm not connected to a voice channel.")
            return
        self.queues.pop(ctx.guild.id, None)
        await ctx.guild.voice_client.disconnect()
        await ctx.send("Disconnected and cleared the queue.")

    @commands.command(name="play", aliases=["p"])
    async def play(self, ctx: commands.Context[commands.Bot], *, query: str) -> None:
        """Queue a URL, playlist, or search result."""
        voice = await self._ensure_voice(ctx)
        async with ctx.typing():
            try:
                tracks = await extract_tracks(query)
            except (ValueError, yt_dlp.utils.DownloadError) as error:
                await ctx.send(f"Could not add that track: {error}")
                return

        assert ctx.guild is not None
        self.queues[ctx.guild.id].extend(tracks)
        if len(tracks) == 1:
            await ctx.send(
                f"Queued **{tracks[0].title}** "
                f"[{format_duration(tracks[0].duration)}]"
            )
        else:
            await ctx.send(f"Queued **{len(tracks)}** tracks.")

        if not voice.is_playing() and not voice.is_paused():
            await self._play_next(ctx.guild, ctx.channel)

    @commands.command(name="skip", aliases=["s"])
    async def skip(self, ctx: commands.Context[commands.Bot]) -> None:
        """Stop the current track and advance the queue."""
        voice = ctx.guild.voice_client if ctx.guild else None
        if voice and (voice.is_playing() or voice.is_paused()):
            voice.stop()
            await ctx.send("Skipped.")
            return
        await ctx.send("Nothing is playing.")

    @commands.command(name="pause")
    async def pause(self, ctx: commands.Context[commands.Bot]) -> None:
        voice = ctx.guild.voice_client if ctx.guild else None
        if voice and voice.is_playing():
            voice.pause()
            await ctx.send("Paused.")
            return
        await ctx.send("Nothing is playing.")

    @commands.command(name="resume")
    async def resume(self, ctx: commands.Context[commands.Bot]) -> None:
        voice = ctx.guild.voice_client if ctx.guild else None
        if voice and voice.is_paused():
            voice.resume()
            await ctx.send("Resumed.")
            return
        await ctx.send("Playback is not paused.")

    @commands.command(name="queue")
    async def show_queue(self, ctx: commands.Context[commands.Bot]) -> None:
        if ctx.guild is None or not self.queues[ctx.guild.id]:
            await ctx.send("The queue is empty.")
            return
        lines = [
            f"{index}. **{track.title}** [{format_duration(track.duration)}]"
            for index, track in enumerate(self.queues[ctx.guild.id], start=1)
        ]
        await ctx.send("Current queue:\n" + "\n".join(lines[:20]))


class DiscordMusicBot(commands.Bot):
    async def setup_hook(self) -> None:
        await self.add_cog(MusicCog(self))


def create_bot() -> DiscordMusicBot:
    intents = discord.Intents.default()
    intents.message_content = True
    intents.voice_states = True
    return DiscordMusicBot(
        command_prefix=os.getenv("BOT_PREFIX", "!"),
        intents=intents,
        case_insensitive=True,
    )


def main() -> None:
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    token = os.getenv("DISCORD_BOT_TOKEN")
    if not token:
        raise SystemExit("Set DISCORD_BOT_TOKEN before starting the bot.")
    create_bot().run(token, log_handler=None)
