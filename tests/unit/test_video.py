"""YouTube link parsing and normalization."""

import pytest

from apps.recipes.video import embed_url, normalize_youtube_url, watch_url, youtube_video_id

pytestmark = pytest.mark.unit

VIDEO = "6CXgPVw_-0g"


@pytest.mark.parametrize(
    "url",
    [
        f"https://www.youtube.com/watch?v={VIDEO}",
        f"https://youtube.com/watch?v={VIDEO}&t=42s",
        f"https://m.youtube.com/watch?v={VIDEO}",
        f"https://youtu.be/{VIDEO}",
        f"https://youtu.be/{VIDEO}?si=abc",
        f"https://www.youtube.com/embed/{VIDEO}",
        f"https://www.youtube-nocookie.com/embed/{VIDEO}",
        f"https://www.youtube.com/shorts/{VIDEO}",
        f"http://www.youtube.com/watch?v={VIDEO}",
    ],
)
def test_recognizes_youtube_video_links(url):
    assert youtube_video_id(url) == VIDEO


@pytest.mark.parametrize(
    "url",
    [
        "",
        None,
        "https://vimeo.com/123456",
        "https://www.youtube.com/@channel",
        "https://www.youtube.com/playlist?list=PL123",
        "https://www.youtube.com/watch?v=short",
        "https://evil.example/watch?v=6CXgPVw_-0g",
        "https://youtube.com.evil.example/watch?v=6CXgPVw_-0g",
        "javascript:alert(1)",
        f"ftp://youtube.com/watch?v={VIDEO}",
    ],
)
def test_rejects_everything_else(url):
    assert youtube_video_id(url) is None


def test_normalize_produces_canonical_watch_url():
    assert normalize_youtube_url(f"https://youtu.be/{VIDEO}?si=x") == watch_url(VIDEO)
    assert normalize_youtube_url("   ") == ""
    with pytest.raises(ValueError):
        normalize_youtube_url("https://vimeo.com/1")


def test_embed_url_uses_privacy_enhanced_player():
    assert embed_url(VIDEO) == f"https://www.youtube-nocookie.com/embed/{VIDEO}"
