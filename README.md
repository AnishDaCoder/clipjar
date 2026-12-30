# ClipJar

A simple desktop app that saves YouTube videos as MP4 (video) or MP3 (audio).

1. Paste a YouTube link.
2. Choose Video or Audio.
3. Click Download.

ClipJar uses [yt-dlp](https://github.com/yt-dlp/yt-dlp) to download videos. Everything it
needs, including FFmpeg, comes with the app, so there is nothing else to install.

## Install

Download the file for your computer from this repository's Releases page:

| Computer | File | What to do |
| --- | --- | --- |
| Windows 10 or 11 | `ClipJar-Setup.exe` | Open it and click through the setup |
| Mac with an Apple chip (M1 or newer), macOS 14 or later | `ClipJar-Mac.dmg` | Open it and drag ClipJar to Applications |
| Linux (64-bit Intel or AMD), Ubuntu 22.04 or similarly recent | `ClipJar-Linux` | Run `chmod +x ClipJar-Linux`, then `./ClipJar-Linux` |

The app isn't code-signed, so Windows and macOS warn you the first time you open it:

- Windows: click More info, then Run anyway.
- macOS: try to open the app once, then go to System Settings > Privacy & Security and
  click Open Anyway.

To update, install the newer version over the old one.

## If a download fails

- Turn off your VPN. YouTube often blocks VPN and data-center connections.
- Get the newest ClipJar. YouTube changes often, and old versions stop working.
- Click Details next to the error and include that text if you open an issue.

ClipJar downloads one video at a time. It doesn't support playlists, live streams that are
still running, or videos that need you to sign in.

## Run from source

With [uv](https://docs.astral.sh/uv/) installed:

```
uv run clipjar
```

Run the tests with `uv run pytest`. Build the standalone app with
`uv run pyinstaller clipjar.spec`; the result is in `dist/`.

## Publish a release

Push a tag that matches the version in `pyproject.toml`. GitHub Actions tests the app, builds
the three downloads and publishes them:

```
git tag v0.1.0
git push origin v0.1.0
```

To pick up a new yt-dlp, run `uv lock --upgrade-package yt-dlp --upgrade-package yt-dlp-ejs`,
raise the version in `pyproject.toml`, commit, and tag again.

## Download page

`site/` is a small web page with a download button that matches the visitor's computer. To turn
it on, open the repository's Settings > Pages and set Source to GitHub Actions. Then open the
Actions tab, choose Download page and click Run workflow. Later changes to `site/` publish
themselves. The buttons work once you have published a release.

## Please use it responsibly

Only download videos you own, that are openly licensed, or that you have permission to save.
YouTube's terms of service restrict downloading, and copyright law applies where you live.
ClipJar isn't affiliated with YouTube or Google.

## License

[GPL-3.0-or-later](LICENSE)
