import pytest
from yt_dlp.utils import DownloadCancelled

from clipjar import engine

WATCH = "https://www.youtube.com/watch?v=jNQXAC9IVRw"


@pytest.mark.parametrize("text", [
    WATCH,
    f"  {WATCH}&list=PL123&t=4s\n",
    "youtube.com/watch?v=jNQXAC9IVRw",
    "https://youtu.be/jNQXAC9IVRw?si=abc",
    "https://m.youtube.com/watch?v=jNQXAC9IVRw",
    "https://music.youtube.com/watch?v=jNQXAC9IVRw",
    "https://www.youtube.com/shorts/jNQXAC9IVRw",
    "https://www.youtube.com/live/jNQXAC9IVRw?feature=share",
])
def test_accepts_video_links(text):
    assert engine.video_url(text) == WATCH


@pytest.mark.parametrize("text", [
    "", "hello", "https://", "http://[bad", "https://vimeo.com/123",
    "https://www.youtube.com/playlist?list=PL123",
    "https://www.youtube.com/@somechannel",
    "https://youtube.com.evil.example/watch?v=jNQXAC9IVRw",
    "https://www.youtube.com/watch?v=short",
])
def test_rejects_everything_else(text):
    assert engine.video_url(text) is None


@pytest.mark.parametrize("detail, expected", [
    ("Sign in to confirm you\u2019re not a bot", "robot"),
    ("Sign in to confirm your age", "age-restricted"),
    ("Private video. Sign in if you've been granted access", "private"),
    ("The uploader has not made this video available in your country", "country"),
    ("unable to download video data: HTTP Error 403: Forbidden", "refused"),
    ("[Errno 28] No space left on device", "disk is full"),
    ("Failed to resolve 'www.youtube.com' ([Errno -2] Name or service not known)", "internet"),
    ("Video unavailable", "removed"),
    ("something nobody predicted", "newer version"),
])
def test_errors_are_explained(detail, expected):
    assert expected in engine.friendly_error(detail)


def test_mp4_merges_separate_streams(site, tmp_path, streams):
    progress = []
    path = engine.download(engine.Request(f"{site}/stream.mpd", tmp_path, "mp4", 1080),
                           on_progress=progress.append)
    found = "\n".join(streams(path))
    assert path.suffix == ".mp4"
    assert "Video: h264" in found and "Audio: aac" in found
    assert progress == sorted(progress) and progress[-1] == pytest.approx(1)
    assert list(tmp_path.iterdir()) == [path]


def test_mp3_has_cover_art_and_requested_bitrate(site, tmp_path, streams):
    path = engine.download(engine.Request(f"{site}/page.html", tmp_path, "mp3", 128))
    found = "\n".join(streams(path))
    assert path.suffix == ".mp3"
    assert "Audio: mp3" in found and "128 kb/s" in found and "attached pic" in found
    assert list(tmp_path.iterdir()) == [path]


def test_second_download_does_not_overwrite(site, tmp_path):
    request = engine.Request(f"{site}/clip.mp4", tmp_path, "mp4", None)
    assert [engine.download(request).name for _ in range(2)] == ["clip.mp4", "clip (2).mp4"]


def test_cancel_leaves_nothing_behind(site, tmp_path):
    titles = []
    with pytest.raises(DownloadCancelled):
        engine.download(engine.Request(f"{site}/clip.mp4", tmp_path, "mp4", None),
                        on_title=titles.append, is_cancelled=lambda: bool(titles))
    assert titles and not list(tmp_path.iterdir())


def test_failure_leaves_nothing_behind(site, tmp_path):
    with pytest.raises(engine.DownloadFailed) as caught:
        engine.download(engine.Request(f"{site}/missing.mp4", tmp_path, "mp4", None))
    assert "404" in caught.value.detail
    assert not list(tmp_path.iterdir())


def test_bundled_tools_work():
    engine.self_test()
