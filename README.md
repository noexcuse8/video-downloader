<p align="center">
  <img src="assets/icon.png" alt="Video Downloader icon" width="96" height="96">
</p>

# Video Downloader for Mac

**Download. Trim. Share.** A fast video downloader and clip editor for creators on Apple Silicon.

Getting started with YouTube? Need a short highlight for your next video, a reaction clip, a tutorial excerpt or a vertical Short? Video Downloader lets you download media you have permission to use, select the moment you need and export it directly from one desktop app.

[**Download Video Downloader 1.5.0 (.dmg)**](https://github.com/noexcuse8/video-downloader/releases/download/v1.5.0/Video-Downloader-1.5.0.dmg) · [Website](https://www.horev.it/strumenti/video-downloader) · [All releases](https://github.com/noexcuse8/video-downloader/releases)

**macOS 14+ · Apple Silicon (M1 or newer) · Signed and notarized by Apple · 119 MB**

![Video Downloader 1.5.0 editor with an active trim selection and two clips ready to merge](assets/screenshots/editor.png)

## Built for a quick creator workflow

- **Download media** — paste a supported video URL, choose a resolution, and save video, audio or available subtitles.
- **Trim a moment** — press `I` to mark the start, `O` to mark the end, and `Enter` to save. Instant mode can cut without re-encoding; the start can shift to a nearby keyframe.
- **Make Shorts and Reels** — crop to a vertical 9:16 frame, reposition the crop and export a video.
- **Build a highlight** — collect multiple clips, change playback speed, and join selected clips into one video.
- **Export what you need** — MP4 video, animated GIF, MP3 audio, PNG still frames, or subtitles in TXT and SRT when available.
- **Find your files** — the downloaded media library keeps videos and their exported clips together on your Mac.

## From URL to clip

1. Paste a supported media link, inspect available formats, select a destination folder and download.
2. Open the downloaded video in the built-in editor. Use the timeline to select the start and end of the moment.
3. Save the clip, or add several clips to the list and merge them. Choose 9:16 when you need a vertical version.

<table>
  <tr>
    <td width="50%"><img src="assets/screenshots/download.png" alt="Download screen with URL field and destination selector"><br><strong>Download from a link</strong></td>
    <td width="50%"><img src="assets/screenshots/vertical.png" alt="Video editor with vertical 9:16 crop"><br><strong>Prepare a vertical Short or Reel</strong></td>
  </tr>
</table>

Screenshots show the English interface of version 1.5.0 with a synthetic demo clip. The app also supports Italian.

## Install on your Mac

1. Download [Video-Downloader-1.5.0.dmg](https://github.com/noexcuse8/video-downloader/releases/download/v1.5.0/Video-Downloader-1.5.0.dmg).
2. Open the disk image and drag Video Downloader into Applications.
3. Eject the disk image and launch Video Downloader.

Requires macOS 14 or later and an Apple Silicon Mac. FFmpeg and Deno are bundled, so no additional installation is needed for either tool.

The release is signed with an Apple Developer ID and notarized by Apple. The published DMG has been verified with Gatekeeper.

## Build from source

The complete Python/PySide6 source is included in this repository under the MIT license. To build on an Apple Silicon Mac with macOS 14+ and Python 3.10 or newer:

```sh
git clone https://github.com/noexcuse8/video-downloader.git
cd video-downloader
bash build_mac.sh
```

The script packages the application and creates `dist/Video Downloader.dmg`. See the [build guide](docs/build.md) for prerequisites, running from source, the smoke test and pinned release dependencies.

## Keyboard shortcuts

| Shortcut | Action |
| --- | --- |
| `Space` | Play / pause |
| `I` / `O` | Mark clip start / end |
| `Enter` | Save selected clip |
| `S` | Cut |
| `←` / `→` | Move one frame |
| `Shift` + `←` / `→` | Move one second |
| `Cmd` + `Z` | Undo cut |

## In italiano

Video Downloader è pensato per chi inizia a creare video e vuole ottenere subito i frammenti che gli servono. Scarica video, audio e sottotitoli dai siti supportati, ritaglia con I e O, esporta in MP4, GIF, MP3 o PNG e unisci più clip. [Scopri l’app su Horev.it](https://www.horev.it/strumenti/video-downloader).

## Licenze open source / Open-source licenses

The original Video Downloader source code is licensed under the [MIT License](LICENSE). Bundled third-party components retain their respective licenses. Their license terms and source code are available below.

| Component | License | Source |
| --- | --- | --- |
| yt-dlp 2026.12.12 | [Unlicense](https://github.com/yt-dlp/yt-dlp/blob/master/LICENSE) | [GitHub](https://github.com/yt-dlp/yt-dlp) |
| FFmpeg 9.0 (build with `--enable-gpl`) | [GPL-2.0-or-later](https://ffmpeg.org/legal.html) | [FFmpeg 9.0](https://github.com/FFmpeg/FFmpeg/tree/n9.0) |
| Qt / PySide6 6.12.1 | [LGPL-3.0 / GPL-3.0](https://doc.qt.io/qtforpython-6/licenses.html) | [Qt](https://code.qt.io/cgit/qt/), [PySide6](https://code.qt.io/cgit/pyside/pyside-setup.git/) |
| Deno 2.9.10 | [MIT](https://github.com/denoland/deno/blob/v2.9.10/LICENSE.md) | [GitHub](https://github.com/denoland/deno/tree/v2.9.10) |

Only download and reuse content you have the right to save. Respect the terms of supported websites and the rights of content creators.

## Feedback and support

Built by [Horev Studio](https://www.horev.it/). Found a problem or have an idea for a feature? [Open an issue](https://github.com/noexcuse8/video-downloader/issues) or email [info@horev.it](mailto:info@horev.it).

If Video Downloader saves you time, a GitHub star helps other creators discover it.
