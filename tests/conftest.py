import os
import subprocess
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import imageio_ffmpeg
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

PAGE = """<html><head><title>Test clip</title><script type="application/ld+json">
{"@context": "https://schema.org", "@type": "VideoObject", "name": "Test clip",
 "contentUrl": "%s/clip.mp4", "thumbnailUrl": "%s/thumb.webp"}
</script></head></html>"""


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args): ...


def ffmpeg(folder, *args):
    # FFmpeg misplaces DASH segments when given a Windows path, so use bare file names.
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", *args],
                   check=True, capture_output=True, cwd=folder)


@pytest.fixture(scope="session")
def site(tmp_path_factory):
    """A local website with a page (thumbnail + video) and separate DASH audio/video streams."""
    root = tmp_path_factory.mktemp("site")
    ffmpeg(root, "-f", "lavfi", "-i", "testsrc=size=640x360:rate=25:duration=3",
           "-f", "lavfi", "-i", "sine=duration=3",
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "clip.mp4")
    ffmpeg(root, "-i", "clip.mp4", "-frames:v", "1", "thumb.webp")
    ffmpeg(root, "-i", "clip.mp4", "-c", "copy", "-f", "dash", "stream.mpd")
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=root))
    base = f"http://127.0.0.1:{server.server_port}"
    (root / "page.html").write_text(PAGE % (base, base))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield base
    server.shutdown()


@pytest.fixture
def streams():
    def describe(path):
        result = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-i", str(path)],
                                capture_output=True, text=True)
        return [line for line in result.stderr.splitlines() if "Stream #" in line]
    return describe
