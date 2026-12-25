"""Strict YouTube URL validation (the old check was `"youtube.com" in url`)."""

import re
from urllib.parse import parse_qs, urlparse

_VIDEO_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
_YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com"}
_SHORT_HOSTS = {"youtu.be", "www.youtu.be"}


def validate_youtube_url(url: str) -> str:
    """
    Return the canonical https://www.youtube.com/watch?v=<id> URL, or raise
    ValueError. Only real YouTube hosts are accepted, so the downloader can
    never be pointed at an arbitrary or internal address.
    """
    try:
        parsed = urlparse((url or "").strip())
        host = (parsed.hostname or "").lower()
        port = parsed.port
    except ValueError:
        raise ValueError("Not a valid URL.") from None

    if parsed.scheme not in ("http", "https") or port not in (None, 80, 443) or parsed.username:
        raise ValueError("Please provide a plain http(s) YouTube video URL.")

    video_id = None
    segments = [s for s in parsed.path.split("/") if s]
    if host in _SHORT_HOSTS and len(segments) == 1:
        video_id = segments[0]
    elif host in _YOUTUBE_HOSTS:
        if parsed.path == "/watch":
            video_id = (parse_qs(parsed.query).get("v") or [""])[0]
        elif len(segments) == 2 and segments[0] in ("shorts", "embed", "live"):
            video_id = segments[1]

    if not video_id or not _VIDEO_ID.match(video_id):
        raise ValueError("Please provide a valid YouTube video URL (youtube.com or youtu.be).")
    return f"https://www.youtube.com/watch?v={video_id}"
