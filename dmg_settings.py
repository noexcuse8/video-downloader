# Как выглядит окно установщика. Читает программа dmgbuild, её зовёт build_mac.sh.
import sys

sys.path.insert(0, ".")
from make_art import APP, FOLDER, HEIGHT, WIDTH

files = ["dist/Video Downloader.app"]
symlinks = {"Applications": "/Applications"}        # чтобы было куда перетащить
icon = "icon.icns"                                  # значок самого диска
background = "build/art/background.tiff"

window_rect = ((240, 180), (WIDTH, HEIGHT + 32))     # 32 это заголовок окна
icon_locations = {"Video Downloader.app": APP, "Applications": FOLDER}
icon_size = 112
text_size = 14
show_sidebar = show_toolbar = show_status_bar = show_pathbar = show_tab_view = False
format = "UDZO"
