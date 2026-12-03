from __future__ import annotations


def format_duration(duration: int | float | None) -> str:
    """Format seconds as MM:SS or H:MM:SS."""
    if duration is None:
        return "N/A"

    total_seconds = max(0, int(duration))
    minutes, seconds = divmod(total_seconds, 60)
    hours, minutes = divmod(minutes, 60)

    if hours:
        return f"{hours}:{minutes:02d}:{seconds:02d}"
    return f"{minutes}:{seconds:02d}"


def normalize_query(query: str) -> str:
    """Convert plain text into a single-result yt-dlp search query."""
    cleaned = query.strip()
    if not cleaned:
        raise ValueError("A search term or URL is required.")
    if cleaned.startswith(("http://", "https://")):
        return cleaned
    return f"ytsearch1:{cleaned}"
