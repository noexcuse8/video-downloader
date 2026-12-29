# Рецепт для PyInstaller: что положить внутрь приложения.
import shutil
import sys
from pathlib import Path

import deno
import imageio_ffmpeg

# Положить помощников под короткими именами ffmpeg и deno
tools = Path(workpath) / "tools"
tools.mkdir(parents=True, exist_ok=True)
for name, source in (("ffmpeg", imageio_ffmpeg.get_ffmpeg_exe()), ("deno", deno.find_deno_bin())):
    shutil.copy2(source, tools / name)
    (tools / name).chmod(0o755)

a = Analysis(
    ["window.py"],
    binaries=[(str(tools / "ffmpeg"), "bin"), (str(tools / "deno"), "bin")],
    datas=[("style.qss", "."), ("icon.png", "."), ("logo.png", "."), ("arrow.png", ".")],
    excludes=["tkinter", "imageio_ffmpeg", "PIL", "numpy"],
)
exe = EXE(PYZ(a.pure), a.scripts, exclude_binaries=True, name="Video Downloader",
          console=False, strip=False, upx=False)
files = COLLECT(exe, a.binaries, a.datas, name="Video Downloader", strip=False, upx=False)
if sys.platform == "darwin":
    app = BUNDLE(
        files, name="Video Downloader.app", icon="icon.icns",
        bundle_identifier="local.dimas.videodownloader", version="1.5.0",
        info_plist={"NSHighResolutionCapable": True, "CFBundleDevelopmentRegion": "it",
                    "CFBundleLocalizations": ["it", "en"],
                    "LSMinimumSystemVersion": "14.0"},
    )
