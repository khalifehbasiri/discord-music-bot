import discord
from discord.ext import commands
import asyncio
import yt_dlp
import functools

intents = discord.Intents.default()
intents.message_content = True
intents.voice_states = True

# Set case_insensitive=True to make commands case-insensitive
bot = commands.Bot(command_prefix='!', intents=intents, case_insensitive=True)

# Music queue for each server
queues = {}

# YTDL options
ytdl_format_options = {
    'format': 'bestaudio/best',
    'noplaylist': False,  # Allow playlists
    'quiet': True,
    'skip_download': True,
}

ffmpeg_options = {
    'options': '-vn',
    'before_options': '-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5',
    'executable': r'C:\ffmpeg\bin\ffmpeg.exe'  # Replace with your actual path to ffmpeg.exe
}

ytdl = yt_dlp.YoutubeDL(ytdl_format_options)

def format_duration(duration):
    """Formats duration from seconds to HH:MM:SS or MM:SS"""
    if duration is None:
        return "N/A"
    minutes, seconds = divmod(int(duration), 60)
    hours, minutes = divmod(minutes, 60)
    if hours > 0:
        return f"{hours}:{minutes:02d}:{seconds:02d}"
    else:
        return f"{minutes}:{seconds:02d}"

class YTDLSource(discord.PCMVolumeTransformer):
    """Handles streaming from YouTube"""

    def __init__(self, source, *, data, volume=0.5):
        super().__init__(source, volume)
        self.data = data

        self.title = data.get('title')
        self.url = data.get('url')
        self.webpage_url = data.get('webpage_url') or data.get('original_url') or data.get('url')
        self.duration = data.get('duration')
        self.thumbnail = data.get('thumbnail')
        self.uploader = data.get('uploader')

    @classmethod
    async def create_source(cls, ctx, search: str, *, loop, download=False):
        """Extracts information from YouTube"""
        try:
            loop = loop or asyncio.get_event_loop()
            # Prepend 'ytsearch:' to search term if it's not a URL
            if not ('http://' in search or 'https://' in search):
                search = f"ytsearch:{search}"

            partial = functools.partial(ytdl.extract_info, search, download=download)
            data = await loop.run_in_executor(None, partial)

            # Check if the data is a playlist
            if 'entries' in data:
                entries = data['entries']
                if not entries:
                    raise ValueError("No entries found in the playlist.")

                sources = []
                for entry in entries:
                    # Extract URL and other necessary data
                    url = entry.get('url')
                    if not url:
                        formats = entry.get('formats')
                        if not formats:
                            continue  # Skip if no formats available
                        for f in formats:
                            if f.get('acodec') != 'none' and f.get('vcodec') == 'none':
                                url = f['url']
                                break
                        if not url:
                            url = formats[0].get('url')
                        if not url:
                            continue  # Skip if no URL found

                    source = {
                        'webpage_url': entry.get('webpage_url') or entry.get('original_url') or entry.get('url'),
                        'title': entry.get('title'),
                        'url': url,
                        'duration': entry.get('duration'),
                        'thumbnail': entry.get('thumbnail'),
                        'uploader': entry.get('uploader'),
                    }
                    sources.append(source)

                return sources  # Return a list of sources
            else:
                # Single video
                # Initialize url variable
                url = data.get('url')

                if not url:
                    # Extract URL from 'formats' if 'url' is missing
                    formats = data.get('formats')
                    if not formats:
                        raise ValueError('No formats found in the data.')

                    # Choose the best audio-only format
                    for f in formats:
                        if f.get('acodec') != 'none' and f.get('vcodec') == 'none':
                            url = f['url']
                            break

                    if not url:
                        # If no audio-only format is found, use the first available format
                        url = formats[0].get('url')

                    if not url:
                        raise ValueError('No URL found for the audio stream.')

                return {
                    'webpage_url': data.get('webpage_url') or data.get('original_url') or data.get('url'),
                    'title': data.get('title'),
                    'url': url,
                    'duration': data.get('duration'),
                    'thumbnail': data.get('thumbnail'),
                    'uploader': data.get('uploader'),
                }
        except Exception as e:
            print(f"An error occurred in create_source: {e}")
            await ctx.send("An error occurred while processing your request.")
            return None

    @classmethod
    async def create_player(cls, ctx, source):
        """Creates a player for the audio source"""
        return cls(
            discord.FFmpegPCMAudio(
                source['url'],
                **ffmpeg_options
            ),
            data=source
        )

async def ensure_voice(ctx):
    """Ensures the bot is connected to a voice channel"""
    if ctx.voice_client is None:
        if ctx.author.voice:
            await ctx.author.voice.channel.connect()
        else:
            await ctx.send("You're not connected to a voice channel.")
            raise commands.CommandError("Author not connected to a voice channel.")
    elif ctx.voice_client.is_playing():
        pass  # Do nothing if already playing

@bot.command(name='join')
async def join(ctx):
    """Joins the user's voice channel"""
    await ensure_voice(ctx)

@bot.command(name='leave')
async def leave(ctx):
    """Leaves the voice channel"""
    if ctx.voice_client:
        await ctx.voice_client.disconnect()
        queues.pop(ctx.guild.id, None)
    else:
        await ctx.send("I'm not connected to a voice channel.")

# Add 'p' as an alias for 'play'
@bot.command(name='play', aliases=['p'])
async def play(ctx, *, search: str):
    """Plays music from YouTube"""
    await ensure_voice(ctx)

    async with ctx.typing():
        sources = await YTDLSource.create_source(ctx, search, loop=bot.loop)
        if sources is None:
            return

        guild_id = ctx.guild.id
        if guild_id not in queues:
            queues[guild_id] = []

        # Check if sources is a list (playlist) or dict (single video)
        if isinstance(sources, list):
            # Playlist
            for source in sources:
                song = await YTDLSource.create_player(ctx, source)
                queues[guild_id].append(song)

            await ctx.send(f"Added **{len(sources)}** songs from the playlist to the queue.")
        else:
            # Single video
            song = await YTDLSource.create_player(ctx, sources)
            queues[guild_id].append(song)
            await ctx.send(f"Queued: **{sources['title']}** [{format_duration(sources['duration'])}]")

        if not ctx.voice_client.is_playing():
            await start_playing(ctx)

async def start_playing(ctx):
    """Starts playing the next song in the queue"""
    guild_id = ctx.guild.id
    if queues[guild_id]:
        song = queues[guild_id].pop(0)
        ctx.voice_client.play(
            song,
            after=lambda e: asyncio.run_coroutine_threadsafe(check_queue(ctx), bot.loop)
        )

        # Create an embed with song info
        embed = discord.Embed(title="Now Playing", color=discord.Color.blue())
        embed.add_field(name="Title", value=song.title, inline=False)
        embed.add_field(name="Duration", value=format_duration(song.duration), inline=True)
        embed.add_field(name="Uploader", value=song.uploader, inline=True)
        embed.add_field(name="URL", value=f"[Click here]({song.webpage_url})", inline=False)
        embed.set_thumbnail(url=song.thumbnail)
        await ctx.send(embed=embed)
    else:
        await ctx.send("The queue is now empty.")

async def check_queue(ctx):
    """Checks the queue for the next song"""
    guild_id = ctx.guild.id
    if guild_id in queues and queues[guild_id]:
        await start_playing(ctx)
    else:
        await ctx.send("No more songs in the queue.")

# Add 's' as an alias for 'skip'
@bot.command(name='skip', aliases=['s'])
async def skip(ctx):
    """Skips the current song"""
    if ctx.voice_client and ctx.voice_client.is_playing():
        ctx.voice_client.stop()
        await ctx.send("Skipped the current song.")
    else:
        await ctx.send("Not playing any music right now.")

@bot.command(name='pause')
async def pause(ctx):
    """Pauses the current song"""
    if ctx.voice_client and ctx.voice_client.is_playing():
        ctx.voice_client.pause()
        await ctx.send("Paused the current song.")
    else:
        await ctx.send("Not playing any music right now.")

@bot.command(name='resume')
async def resume(ctx):
    """Resumes the paused song"""
    if ctx.voice_client and ctx.voice_client.is_paused():
        ctx.voice_client.resume()
        await ctx.send("Resumed the current song.")
    else:
        await ctx.send("The music is not paused.")

@bot.command(name='queue')
async def queue_(ctx):
    """Displays the current song queue"""
    guild_id = ctx.guild.id
    if guild_id in queues and queues[guild_id]:
        queue_list = []
        for idx, song in enumerate(queues[guild_id], start=1):
            queue_list.append(f"{idx}. **{song.title}** [{format_duration(song.duration)}]")
        await ctx.send("Current Queue:\n" + "\n".join(queue_list))
    else:
        await ctx.send("The queue is empty.")

bot.run("REDACTED_BOT_TOKEN")
