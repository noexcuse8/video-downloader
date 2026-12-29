"""Список скачанного: что, когда и в какую папку сохранено.

Список лежит в маленьком файле library.json. Сами видео программа не ищет по диску,
она помнит только то, что скачала сама.
"""

import json
import os
import threading
import time
import unicodedata
from pathlib import Path

from PySide6.QtCore import QStandardPaths

# Папка с данными программы: ~/Library/Application Support/VideoDownloader
FOLDER = Path(QStandardPaths.writableLocation(
    QStandardPaths.StandardLocation.GenericDataLocation)) / "VideoDownloader"

_lock = threading.RLock()       # пока один поток меняет список, другие ждут
_chosen = {}                    # какие папки уже выбраны, пока программа открыта


# ---------- Имена ----------

def safe_name(title, limit=150):
    """Сделать из названия ролика имя папки. «Что случилось с Билли?» не изменится."""
    name = title.replace("/", "-").replace(":", "-")    # эти два знака Mac не разрешает
    # Убрать невидимые управляющие символы (Cc), половинки символов (Cs)
    # и знаки, которые переворачивают текст задом наперёд
    name = "".join(
        c for c in name
        if unicodedata.category(c) not in ("Cc", "Cs") and c not in "\u202a\u202b\u202c\u202d\u202e"
    )
    name = name.strip().lstrip(". ")            # имя с точкой в начале было бы скрытым
    # Русская буква занимает 2 байта, эмодзи 4. Режем по байтам, не ломая символ.
    name = name.encode()[:limit].decode(errors="ignore").strip()
    return name or "Video"


def free_path(path):
    """Не затирать старое: «ролик.mp4», потом «ролик (2).mp4»."""
    result, number = path, 2
    while result.exists():
        result = path.with_name(f"{path.stem} ({number}){path.suffix}")
        number += 1
    return result


def place(ready, target):
    """Перенести готовый файл на место, ничего не затирая. Вернуть новый путь."""
    with _lock:
        return Path(ready).rename(free_path(Path(target)))


def video_folder(base, site, video_id, title):
    """Найти или создать папку ролика внутри выбранной папки base."""
    key = (str(base), site, video_id)
    with _lock:
        known = [_chosen.get(key)] + [
            Path(item["path"]).parent for item in load()
            if (item.get("site"), item.get("id")) == (site, video_id)
        ]
        for folder in known:            # этот ролик уже качали: берём его папку
            if folder and folder.parent == Path(base) and folder.is_dir():
                return folder
        name, number = safe_name(title), 1
        folder = Path(base) / name
        while folder.exists():          # такое имя занято другим роликом
            number += 1
            folder = Path(base) / f"{name} ({number})"
        folder.mkdir()
        _chosen[key] = folder
        return folder


# ---------- Список ----------

def load():
    """Прочитать список. Если файла нет или он испорчен, вернуть пустой."""
    path = FOLDER / "library.json"
    with _lock:
        try:
            items = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(items, list):
                raise ValueError("ждали список")
            return [i for i in items if isinstance(i, dict) and isinstance(i.get("path"), str)]
        except FileNotFoundError:
            return []
        except (ValueError, OSError):
            try:                        # испорченный файл не удаляем, а откладываем
                path.rename(free_path(FOLDER / "library-broken.json"))
            except OSError:
                pass
            return []


def add(kind, path, title, site="", video_id="", duration=None, source=None):
    """Записать новый файл. source это видео, из которого вырезан фрагмент."""
    with _lock:
        items = [i for i in load() if i["path"] != str(path)]
        items.append({
            "kind": kind, "path": str(path), "title": title, "site": site, "id": video_id,
            "duration": duration, "source": str(source) if source else None, "date": time.time(),
        })
        FOLDER.mkdir(parents=True, exist_ok=True)
        # Сначала пишем рядом, потом подменяем за один шаг.
        # Если в эту секунду выключат свет, старый список останется целым.
        draft = FOLDER / "library.tmp"
        draft.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(draft, FOLDER / "library.json")


def videos():
    """Скачанные видео, новые сверху. У каждого в "clips" лежат его фрагменты."""
    items = load()
    result = [dict(i, clips=[c for c in items if c.get("source") == i["path"]][::-1])
              for i in items if i.get("kind") == "video" and not i.get("source")]
    return result[::-1]
