# Build Video Downloader from source

## Requirements

- A Mac with Apple Silicon (M1 or newer), running macOS 14 or later.
- Native Apple Silicon Python 3.10 or later. Python 3.14 was used for the 1.5.0 release.
- Xcode Command Line Tools (`xcode-select --install` if they are missing).
- Internet access for the initial download of Python dependencies.

The build script creates an isolated Python environment and bundles FFmpeg and Deno. It uses macOS tools such as `iconutil`, `tiffutil`, `codesign` and `hdiutil`.

## Build the app and DMG

```sh
git clone https://github.com/noexcuse8/video-downloader.git
cd video-downloader
bash build_mac.sh
```

This installs dependencies, generates the icon and installer artwork, packages the app with PyInstaller, runs the built-in self-test, and builds the disk image with dmgbuild.

Output:

```text
dist/Video Downloader.app
dist/Video Downloader.dmg
```

The local build is intended for development. It uses local code signing; the official release has a Developer ID signature and Apple notarization.

## Run directly from source

```sh
python3 -m venv venv
venv/bin/python -m pip install --upgrade pip
venv/bin/python -m pip install -r requirements.txt
venv/bin/python window.py
```

The small terminal interface can also be started with `venv/bin/python menu.py`. It supports downloads; editing is in the graphical interface.

## Smoke test

After installing dependencies, run:

```sh
venv/bin/python window.py --self-test
```

Or test the packaged app:

```sh
"dist/Video Downloader.app/Contents/MacOS/Video Downloader" --self-test
codesign --verify --deep --strict "dist/Video Downloader.app"
```

The self-test checks FFmpeg, Deno, yt-dlp and its JavaScript component, then generates a short synthetic video and verifies that the editor can display a frame. It does not need to download any online media.

## Release 1.5.0 dependency versions

| Dependency | Version |
| --- | --- |
| Python | 3.14 |
| yt-dlp | 2026.12.12 |
| Deno | 2.9.10 |
| imageio-ffmpeg | 0.8.2 (FFmpeg 9.0) |
| PySide6 Essentials / Addons | 6.12.1 |
| PyInstaller | 6.22.3 |
| dmgbuild | 2.0.0 |

The build script upgrades dependencies by default so that the downloader can keep up with changes to supported sites. To reproduce the dependency versions above, install the pinned release requirements in a fresh virtual environment and run the packaging steps manually:

```sh
python3.14 -m venv venv
venv/bin/python -m pip install -r requirements-release.txt
venv/bin/python make_art.py
venv/bin/python -m PyInstaller --noconfirm --clean --log-level WARN app.spec
"dist/Video Downloader.app/Contents/MacOS/Video Downloader" --self-test
venv/bin/python -m dmgbuild -s dmg_settings.py "Installa Video Downloader" "dist/Video Downloader.dmg"
```

## Project structure

| File | Purpose |
| --- | --- |
| `window.py`, `widgets.py`, `style.qss` | Qt desktop interface and styling |
| `downloader.py`, `menu.py` | Download engine and terminal interface |
| `editor.py`, `timeline.py`, `cutter.py` | Video preview, trim selection and FFmpeg exports |
| `library.py`, `saved.py` | Local download and clip library |
| `translations.py` | Italian and English interface strings |
| `splash.py`, `make_art.py`, `dmg_settings.py` | Startup UI, icon generation and installer artwork |
| `app.spec`, `build_mac.sh` | PyInstaller packaging and automated macOS build |

See the original [Russian developer notes](developer-notes.ru.md) for a more detailed walkthrough of the implementation.
