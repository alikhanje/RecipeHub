"""Helpers for YouTube video tutorials.

Only YouTube links are accepted. They are normalized to one canonical form
(``https://www.youtube.com/watch?v=<id>``) and embedded through the
privacy-enhanced ``youtube-nocookie.com`` player, which does not set
tracking cookies until the visitor presses play.
"""

import re
from urllib.parse import parse_qs, urlparse

_VIDEO_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
_YOUTUBE_HOSTS = {"youtube.com", "m.youtube.com", "music.youtube.com", "youtube-nocookie.com"}


def youtube_video_id(url: str) -> str | None:
    """Extract the 11-character video id from a YouTube URL, or ``None``.

    Accepts watch, youtu.be, embed, shorts and live links; anything else
    (other sites, playlists, channels) returns ``None``.
    """
    if not url:
        return None
    parsed = urlparse(str(url).strip())
    if parsed.scheme not in ("http", "https"):
        return None
    host = (parsed.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]

    candidate = ""
    if host == "youtu.be":
        candidate = parsed.path.lstrip("/").split("/")[0]
    elif host in _YOUTUBE_HOSTS:
        if parsed.path == "/watch":
            candidate = parse_qs(parsed.query).get("v", [""])[0]
        else:
            parts = parsed.path.strip("/").split("/")
            if len(parts) >= 2 and parts[0] in ("embed", "shorts", "live"):
                candidate = parts[1]
    return candidate if _VIDEO_ID.match(candidate) else None


def watch_url(video_id: str) -> str:
    return f"https://www.youtube.com/watch?v={video_id}"


def embed_url(video_id: str) -> str:
    return f"https://www.youtube-nocookie.com/embed/{video_id}"


def normalize_youtube_url(url: str) -> str:
    """Canonical watch URL for a valid YouTube link, ``""`` for an empty one.

    Raises ``ValueError`` for links that are not YouTube videos.
    """
    if not url or not str(url).strip():
        return ""
    video_id = youtube_video_id(url)
    if video_id is None:
        raise ValueError("Video link must be a YouTube video URL.")
    return watch_url(video_id)
