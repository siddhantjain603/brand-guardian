import pytest

from backend.src.services.url_validation import validate_youtube_url

ID = "dT7S75eYhcQ"
CANON = f"https://www.youtube.com/watch?v={ID}"


@pytest.mark.parametrize("url", [
    f"https://youtu.be/{ID}",
    f"https://www.youtube.com/watch?v={ID}&t=10",
    f"https://m.youtube.com/watch?v={ID}",
    f"https://youtube.com/shorts/{ID}",
    f"https://www.youtube.com/embed/{ID}",
    f"  https://youtu.be/{ID}  ",
])
def test_accepts_and_canonicalises(url):
    assert validate_youtube_url(url) == CANON


@pytest.mark.parametrize("url", [
    "",
    "not a url",
    "http://169.254.169.254/latest/meta-data",
    "file:///etc/passwd",
    "https://evil.com/watch?v=dT7S75eYhcQ",
    "https://youtube.com.evil.com/watch?v=dT7S75eYhcQ",
    "https://user:pw@www.youtube.com/watch?v=dT7S75eYhcQ",
    "https://www.youtube.com:8080/watch?v=dT7S75eYhcQ",
    "https://www.youtube.com/watch?v=short",
    "https://www.youtube.com/playlist?list=PL123",
])
def test_rejects(url):
    with pytest.raises(ValueError):
        validate_youtube_url(url)
