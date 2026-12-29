#!/bin/bash
# Собирает «Video Downloader.dmg» на Mac. Запуск: bash build_mac.sh
set -euo pipefail                       # остановиться при первой же ошибке
cd "$(dirname "$0")"

if [ "$(uname)" != "Darwin" ]; then echo "Этот скрипт работает только на Mac."; exit 1; fi

# Найти подходящий Python (нужен 3.10 или новее)
PY=""
for p in python3.14 python3.13 python3.12 python3.11 python3.10 python3 /opt/homebrew/bin/python3 /usr/local/bin/python3; do
  if command -v "$p" >/dev/null && "$p" -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then PY="$p"; break; fi
done
if [ -z "$PY" ]; then echo "Нужен Python 3.10 или новее: https://www.python.org/downloads/macos/"; exit 1; fi

echo "1/4 Ставлю библиотеки..."
[ -x venv/bin/python ] || "$PY" -m venv venv
venv/bin/python -m pip install -q -U pip
venv/bin/python -m pip install -q -U -r requirements.txt pyinstaller dmgbuild

echo "2/4 Собираю приложение..."
venv/bin/python make_art.py              # иконка и фон установщика
venv/bin/python -m PyInstaller --noconfirm --clean --log-level WARN app.spec

echo "3/4 Проверяю приложение..."
APP="dist/Video Downloader.app"
"$APP/Contents/MacOS/Video Downloader" --self-test
codesign --verify --deep "$APP"

echo "4/4 Собираю установщик..."
rm -f "dist/Video Downloader.dmg"
venv/bin/python -m dmgbuild -s dmg_settings.py "Installa Video Downloader" "dist/Video Downloader.dmg" >/dev/null
echo "Готово: $PWD/dist/Video Downloader.dmg"
