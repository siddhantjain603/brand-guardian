import os

import pytest

from backend.src.services import video_indexer as vi
from backend.src.services.video_indexer import VideoIndexerService, VideoProcessingError, format_timestamp


@pytest.fixture
def service(fake_env, monkeypatch):
    monkeypatch.setattr(vi, "DefaultAzureCredential", lambda: object())
    s = VideoIndexerService()
    monkeypatch.setattr(s, "get_access_token", lambda: "arm")
    monkeypatch.setattr(s, "get_account_token", lambda arm: "vi")
    return s


def test_format_timestamp():
    assert format_timestamp("0:00:32.5") == "00:32"
    assert format_timestamp("0:12:05") == "12:05"
    assert format_timestamp("1:02:03.1") == "1:02:03"
    assert format_timestamp(None) == "00:00"


def test_extract_data_adds_times_and_dedupes_ocr(service):
    data = {
        "summarizedInsights": {"duration": {"seconds": 42}},
        "videos": [{"insights": {
            "transcript": [
                {"text": "Guaranteed results!", "instances": [{"start": "0:00:32.1"}]},
                {"text": "  ", "instances": [{"start": "0:00:40"}]},
            ],
            "ocr": [
                {"text": "SALE", "instances": [{"start": "0:00:01"}]},
                {"text": "sale", "instances": [{"start": "0:00:02"}]},
                {"text": "50% off", "instances": [{"start": "0:00:03"}]},
            ],
        }}],
    }
    out = service.extract_data(data)
    assert out["transcript"] == "[00:32] Guaranteed results!"
    assert out["ocr_text"] == ["[00:01] SALE", "[00:03] 50% off"]
    assert out["video_metadata"]["duration"] == 42


class Resp:
    def __init__(self, payload, status=200):
        self._p, self.status_code, self.text = payload, status, "body"

    def json(self):
        return self._p


def _poll(monkeypatch, states):
    seq = iter(states)
    monkeypatch.setattr(vi.requests, "get", lambda *a, **k: Resp({"state": next(seq)}))


def test_wait_returns_when_processed(service, monkeypatch):
    _poll(monkeypatch, ["Uploaded", "Processing", "Processed"])
    sleeps = []
    result = service.wait_for_processing("v1", sleep=sleeps.append, clock=lambda: 0)
    assert result["state"] == "Processed"
    assert len(sleeps) == 2


@pytest.mark.parametrize("state,text", [("Failed", "failed"), ("Quarantined", "quarantined")])
def test_wait_raises_on_bad_states(service, monkeypatch, state, text):
    _poll(monkeypatch, [state])
    with pytest.raises(VideoProcessingError, match=text):
        service.wait_for_processing("v1", sleep=lambda s: None, clock=lambda: 0)


def test_wait_times_out(service, monkeypatch):
    monkeypatch.setenv("VI_TIMEOUT_SECONDS", "100")
    _poll(monkeypatch, ["Processing"] * 50)
    now = {"t": 0}

    def sleep(s):
        now["t"] += s

    with pytest.raises(VideoProcessingError, match="timed out"):
        service.wait_for_processing("v1", sleep=sleep, clock=lambda: now["t"])


def test_wait_status_error_is_generic(service, monkeypatch):
    monkeypatch.setattr(vi.requests, "get", lambda *a, **k: Resp({}, status=500))
    with pytest.raises(VideoProcessingError) as e:
        service.wait_for_processing("v1", sleep=lambda s: None, clock=lambda: 0)
    assert "body" not in str(e.value)


class FakeYDL:
    created = None
    write = True

    def __init__(self, opts):
        FakeYDL.created = opts

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def download(self, urls):
        if FakeYDL.write:
            open(FakeYDL.created["outtmpl"], "wb").write(b"x")


def test_download_uses_given_path_and_limits(service, monkeypatch, tmp_path):
    monkeypatch.setattr(vi.yt_dlp, "YoutubeDL", FakeYDL)
    FakeYDL.write = True
    path = str(tmp_path / "video.mp4")
    assert service.download_youtube_video("https://www.youtube.com/watch?v=dT7S75eYhcQ", path) == path
    assert FakeYDL.created["noplaylist"] is True
    assert FakeYDL.created["max_filesize"] == vi.MAX_DOWNLOAD_BYTES
    assert FakeYDL.created["outtmpl"] == path
    assert "match_filter" in FakeYDL.created


def test_download_skipped_video_is_clear_error(service, monkeypatch, tmp_path):
    monkeypatch.setattr(vi.yt_dlp, "YoutubeDL", FakeYDL)
    FakeYDL.write = False
    with pytest.raises(VideoProcessingError, match="longer than"):
        service.download_youtube_video("u", str(tmp_path / "v.mp4"))
    assert not os.path.exists(tmp_path / "v.mp4")


def test_duration_filter_really_rejects_long_videos():
    from yt_dlp.utils import match_filter_func
    f = match_filter_func("duration <= 600")
    assert f({"duration": 100, "id": "a", "title": "t"}) is None
    assert f({"duration": 5000, "id": "a", "title": "t"}) is not None
