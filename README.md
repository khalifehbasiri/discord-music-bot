# Discord Music Bot

[![CI](https://github.com/khalifehbasiri/discord-music-bot/actions/workflows/ci.yml/badge.svg)](https://github.com/khalifehbasiri/discord-music-bot/actions/workflows/ci.yml)

A small, queue-based Discord music bot built with
[`discord.py`](https://discordpy.readthedocs.io/) and
[`yt-dlp`](https://github.com/yt-dlp/yt-dlp). It accepts URLs, playlists, and
plain-text searches, then streams audio through FFmpeg into a Discord voice
channel.

## Supported links and searches

The bot is primarily designed for YouTube. The `!play` command accepts:

- A direct YouTube video link, including shortened `youtu.be` links
- A YouTube playlist link, which adds its playable entries to the server queue
- A plain-text search such as `!play lo-fi study music`; the top YouTube search
  result is queued
- Other media URLs recognized by yt-dlp, when the source provides a compatible
  audio stream

Support for non-YouTube sites is best effort because those sites can change
without notice. Private, age-restricted, region-restricted, DRM-protected, or
otherwise inaccessible media may not play.

## Features

- Separate playback queues for each Discord server
- URL, playlist, and single-result search support
- Automatic queue advancement after each track
- Pause, resume, skip, and queue inspection commands
- Rich now-playing messages with duration, uploader, source, and artwork
- Environment-based secrets and FFmpeg configuration
- Unit tests and GitHub Actions validation

## Commands

| Command | Alias | Description |
| --- | --- | --- |
| `!join` | — | Join your current voice channel |
| `!play <search or URL>` | `!p` | Queue a YouTube video, playlist, search result, or compatible yt-dlp URL |
| `!queue` | — | Show up to 20 queued tracks |
| `!pause` | — | Pause playback |
| `!resume` | — | Resume playback |
| `!skip` | `!s` | Skip the current track |
| `!leave` | — | Disconnect and clear the server queue |

Set `BOT_PREFIX` to use a prefix other than `!`.

## Requirements

- Python 3.11 or newer
- FFmpeg available on `PATH`, or configured with `FFMPEG_EXECUTABLE`
- A Discord application with a bot user
- The Message Content intent enabled in the Discord Developer Portal
- Permission for the bot to connect and speak in the target voice channel

## Setup

1. Clone the repository and create a virtual environment:

   ```bash
   git clone https://github.com/khalifehbasiri/discord-music-bot.git
   cd discord-music-bot
   python -m venv .venv
   ```

2. Activate the environment:

   ```powershell
   .\.venv\Scripts\Activate.ps1
   ```

   On macOS or Linux, run `source .venv/bin/activate` instead.

3. Install the project:

   ```bash
   python -m pip install .
   ```

4. Configure the bot token. PowerShell example:

   ```powershell
   $env:DISCORD_BOT_TOKEN = "your-token"
   $env:FFMPEG_EXECUTABLE = "ffmpeg"
   ```

5. Start the bot:

   ```bash
   discord-music-bot
   ```

   You can also run `python -m discord_music_bot`.

## Configuration

| Variable | Required | Default | Purpose |
| --- | --- | --- | --- |
| `DISCORD_BOT_TOKEN` | Yes | — | Discord bot authentication token |
| `BOT_PREFIX` | No | `!` | Command prefix |
| `FFMPEG_EXECUTABLE` | No | `ffmpeg` | FFmpeg executable or absolute path |
| `LOG_LEVEL` | No | `INFO` | Python logging level |

Copy `.env.example` as a reference, but load values through your shell, secret
manager, or deployment platform. This project intentionally does not load or
commit `.env` files.

## Development

Run the dependency-free helper tests from the repository root:

```powershell
$env:PYTHONPATH = "src"
python -m unittest discover -s tests -v
python -m compileall -q src tests
```

## Security and responsible use

Never commit a Discord token. If a token is exposed, reset it immediately in
the Discord Developer Portal. The bot only reads its token from
`DISCORD_BOT_TOKEN`.

Use this project only for media you are authorized to access, and follow the
terms of Discord and the relevant media services. Stream availability depends
on yt-dlp, FFmpeg, regional restrictions, and upstream site changes.

## License

Released under the [MIT License](LICENSE).
