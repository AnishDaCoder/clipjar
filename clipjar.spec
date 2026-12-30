# Build with: uv run pyinstaller clipjar.spec
import sys
import tomllib
from pathlib import Path

import deno
from PyInstaller.utils.hooks import collect_all

version = tomllib.loads(Path("pyproject.toml").read_text())["project"]["version"]
datas, binaries, hiddenimports = collect_all("yt_dlp_ejs")

a = Analysis(
    ["src/clipjar/__main__.py"],
    pathex=["src"],
    datas=datas + [("src/clipjar/icon.png", "clipjar")],
    binaries=binaries + [(deno.find_deno_bin(), "bin")],
    hiddenimports=hiddenimports,
    excludes=["tkinter", "deno"],
)
pyz = PYZ(a.pure)

if sys.platform == "linux":
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, name="ClipJar", console=False)
else:
    # An installed app starts faster as a folder than as a single self-extracting file.
    exe = EXE(pyz, a.scripts, name="ClipJar", console=False, exclude_binaries=True,
              icon="installer/icon.ico")
    folder = COLLECT(exe, a.binaries, a.datas, name="ClipJar")
    if sys.platform == "darwin":
        app = BUNDLE(
            folder,
            name="ClipJar.app",
            icon="src/clipjar/icon.png",
            version=version,
            bundle_identifier="org.clipjar.ClipJar",
        )
