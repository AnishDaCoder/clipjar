"""Downloads one video through yt-dlp. Contains no GUI code."""

import re
import subprocess
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import imageio_ffmpeg
from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadCancelled, YoutubeDLError

YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"}
VIDEO_ID = re.compile(r"[\w-]{11}", re.ASCII)

# First matching pattern wins, so specific causes come before generic ones.
FRIENDLY_ERRORS = [
    (r"not a bot", "YouTube is asking this connection to prove it isn't a robot. "
                   "Turn off any VPN, or try again later."),
    (r"confirm your age|age.restricted", "This video is age-restricted, so it can't be downloaded."),
    (r"private video", "This video is private."),
    (r"members.only|join this channel", "This video is only for paying channel members."),
    (r"premieres in|live event will begin", "This video hasn't been released yet."),
    (r"in your country|geo.?restrict", "This video isn't available in your country."),
    (r"no space left|not enough space", "Your disk is full. Free up some space and try again."),
    (r"permission denied|read-only file system", "ClipJar can't save to that folder. Choose another one."),
    (r"getaddrinfo|name resolution|name or service|timed out|unreachable|connection (refused|reset|aborted)",
     "Couldn't reach YouTube. Check your internet connection and try again."),
    (r"http error 4(03|29)|too many requests", "YouTube refused the download. Turn off any VPN, "
                                               "or wait a few minutes and try again."),
    (r"video unavailable|not available|been removed", "This video isn't available. It may have been removed."),
]
FALLBACK_ERROR = ("Something went wrong. YouTube may have changed how it works, "
                  "so check whether a newer version of ClipJar is out.")


class DownloadFailed(Exception):
    """str() is safe to show to the user; `detail` holds the technical cause."""

    def __init__(self, message: str, detail: str = ""):
        super().__init__(message)
        self.detail = detail


@dataclass(frozen=True)
class Request:
    url: str
    folder: Path
    kind: str  # "mp4" or "mp3"
    quality: int | None  # mp4: maximum height, None for no limit. mp3: kbps.


class _SilentLogger:
    """A windowed app has no console, so yt-dlp must not write to stdout."""

    def debug(self, message): ...
    def warning(self, message): ...
    def error(self, message): ...


def video_url(text: str) -> str | None:
    """Return a clean link to the single video in `text`, or None if there isn't one."""
    text = text.strip()
    try:
        parts = urlsplit(text if "://" in text else f"https://{text}")
        host = parts.hostname
    except ValueError:
        return None
    path = [p for p in parts.path.split("/") if p]
    candidate = ""
    if host in ("youtu.be", "www.youtu.be") and path:
        candidate = path[0]
    elif host in YOUTUBE_HOSTS and path == ["watch"]:
        candidate = parse_qs(parts.query).get("v", [""])[0]
    elif host in YOUTUBE_HOSTS and len(path) >= 2 and path[0] in ("shorts", "live", "embed"):
        candidate = path[1]
    return f"https://www.youtube.com/watch?v={candidate}" if VIDEO_ID.fullmatch(candidate) else None


def friendly_error(detail: str) -> str:
    for pattern, message in FRIENDLY_ERRORS:
        if re.search(pattern, detail, re.IGNORECASE):
            return message
    return FALLBACK_ERROR


def deno_path() -> str:
    if getattr(sys, "frozen", False):
        return str(Path(sys._MEIPASS, "bin", "deno.exe" if sys.platform == "win32" else "deno"))
    import deno  # not bundled into the packaged app, which ships only the binary

    return deno.find_deno_bin()


def build_options(request: Request, work_dir: str) -> dict:
    options = {
        "paths": {"home": work_dir},
        "outtmpl": "%(title).150B.%(ext)s",
        "windowsfilenames": True,
        "noplaylist": True,
        "socket_timeout": 20,
        "ffmpeg_location": imageio_ffmpeg.get_ffmpeg_exe(),
        "js_runtimes": {"deno": {"path": deno_path()}},
        "logger": _SilentLogger(),
        "color": "no_color",
    }
    if request.kind == "mp3":
        return options | {
            "format": "ba/b",
            "writethumbnail": True,
            "postprocessors": [
                {"key": "FFmpegExtractAudio", "preferredcodec": "mp3",
                 "preferredquality": str(request.quality)},
                {"key": "FFmpegMetadata"},
                {"key": "EmbedThumbnail"},
            ],
        }
    resolution = f"res:{request.quality}" if request.quality else "res"
    return options | {
        "format": "bv*+ba/b",
        # H.264 + AAC plays on practically every device, so prefer it at equal resolution.
        "format_sort": [resolution, "vcodec:h264", "acodec:aac"],
        "merge_output_format": "mp4",
        "postprocessors": [
            {"key": "FFmpegVideoRemuxer", "preferedformat": "mp4"},
            {"key": "FFmpegMetadata"},
        ],
    }


def unique_path(path: Path) -> Path:
    candidate, number = path, 2
    while candidate.exists():
        candidate = path.with_name(f"{path.stem} ({number}){path.suffix}")
        number += 1
    return candidate


class _Progress:
    """Merges the separate video and audio downloads into one 0-1 value."""

    def __init__(self, info: dict, report: Callable[[float], None]):
        formats = info.get("requested_formats") or [info]
        sizes = [f.get("filesize") or f.get("filesize_approx") for f in formats]
        if not all(sizes):
            sizes = [1] * len(formats)
        self.shares = [size / sum(sizes) for size in sizes]
        self.finished = 0
        self.highest = 0.0
        self.report = report

    def update(self, event: dict) -> None:
        if self.finished >= len(self.shares):
            return
        done = sum(self.shares[:self.finished])
        share = self.shares[self.finished]
        if event["status"] == "finished":
            self.finished += 1
            self._advance(done + share)
        elif event["status"] == "downloading":
            # Size estimates swing wildly for fragmented streams, so count fragments instead.
            if event.get("fragment_count"):
                current, total = event.get("fragment_index") or 0, event["fragment_count"]
            else:
                current = event["downloaded_bytes"]
                total = event.get("total_bytes") or event.get("total_bytes_estimate")
            if total:
                self._advance(done + share * min(current / total, 1))

    def _advance(self, fraction: float) -> None:
        self.highest = max(self.highest, fraction)
        self.report(self.highest)


def download(
    request: Request,
    *,
    on_title: Callable[[str], None] = lambda title: None,
    on_progress: Callable[[float], None] = lambda fraction: None,
    on_converting: Callable[[], None] = lambda: None,
    is_cancelled: Callable[[], bool] = lambda: False,
) -> Path:
    """Download and convert, returning the saved file.

    Raises DownloadFailed, or yt-dlp's DownloadCancelled once `is_cancelled` returns True.
    """
    progress: _Progress | None = None

    def stop_if_cancelled():
        if is_cancelled():
            raise DownloadCancelled

    def progress_hook(event):
        stop_if_cancelled()
        progress.update(event)

    def postprocessor_hook(event):
        stop_if_cancelled()
        if event["status"] == "started":
            on_converting()

    try:
        request.folder.mkdir(parents=True, exist_ok=True)
        # Working inside the target folder keeps the final move on one disk, and
        # removing the directory cleans up partial files after a failure or cancel.
        with tempfile.TemporaryDirectory(prefix=".clipjar-", dir=request.folder) as work_dir:
            options = build_options(request, work_dir) | {
                "progress_hooks": [progress_hook],
                "postprocessor_hooks": [postprocessor_hook],
            }
            with YoutubeDL(options) as ydl:
                info = ydl.extract_info(request.url, download=False)
                stop_if_cancelled()
                if info.get("is_live"):
                    raise DownloadFailed("This is a live stream. Try again once it has ended.")
                on_title(info["title"])
                progress = _Progress(info, on_progress)
                info = ydl.process_ie_result(info, download=True)
            finished = Path(info["requested_downloads"][0]["filepath"])
            return finished.rename(unique_path(request.folder / finished.name))
    except DownloadCancelled:
        raise
    except (YoutubeDLError, OSError) as error:
        raise DownloadFailed(friendly_error(str(error)), str(error)) from error


def self_test() -> None:
    """Fail loudly if a packaged build is missing one of its bundled tools."""
    from yt_dlp_ejs.yt import solver

    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-version"], check=True, capture_output=True)
    subprocess.run([deno_path(), "--version"], check=True, capture_output=True)
    if not solver.core() or not solver.lib():
        raise RuntimeError("yt-dlp-ejs scripts are missing")
