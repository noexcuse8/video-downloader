"""Скачивание видео, аудио и текста по ссылке.

Здесь только «мотор»: ни одного print и ни одного input.
Поэтому эти же функции потом сможет вызывать окно приложения.
"""

import re
import shutil
import sys
import tempfile
from pathlib import Path

import yt_dlp

import library


class DownloaderError(Exception):
    """Понятная человеку ошибка, которую можно показать на экране."""


class Cancelled(DownloaderError):
    """Пользователь сам остановил загрузку."""


# ---------- Подготовка ----------

def find_tool(name):
    """Найти программу-помощника (ffmpeg или deno) и вернуть путь к ней."""
    if hasattr(sys, "_MEIPASS"):            # мы внутри собранного приложения
        return str(Path(sys._MEIPASS) / "bin" / name)
    near_python = Path(sys.executable).parent / name
    if near_python.exists():                # установлена вместе с библиотеками
        return str(near_python)
    if name == "ffmpeg":
        try:
            import imageio_ffmpeg
            return imageio_ffmpeg.get_ffmpeg_exe()
        except (ImportError, RuntimeError):
            pass
    return shutil.which(name)               # установлена в системе (или None)


def missing_tools():
    """Вернуть список программ, которых не хватает на компьютере."""
    return [name for name in ("ffmpeg", "deno") if not find_tool(name)]


# Слева кусочек английской ошибки yt-dlp, справа то, что увидит человек.
# Английский вариант этих фраз лежит в translations.py.
FRIENDLY_ERRORS = {
    "is not a valid url": "Questo non sembra un link. Copia l'indirizzo completo del video.",
    "unsupported url": "Da questo sito non si può scaricare.",
    "private video": "Questo video è privato, non è accessibile.",
    "video unavailable": "Video non disponibile: è stato rimosso o nascosto.",
    "confirm you": "Il sito chiede di accedere all'account, quindi non si può scaricare.",
    "too many requests": "Il sito chiede di aspettare. Riprova tra qualche minuto.",
    "no space left": "Lo spazio sul disco è finito.",
    "failed to resolve": "Impossibile raggiungere il sito. Controlla internet.",
    "timed out": "Il sito non ha risposto. Controlla internet e riprova.",
}


def explain(error):
    """Перевести ошибку yt-dlp на понятный язык."""
    text = str(error).removeprefix("ERROR: ")
    for part, friendly in FRIENDLY_ERRORS.items():
        if part in text.lower():
            return friendly
    return text.split("; please report")[0]


def _run(url, options, download):
    """Запустить yt-dlp с нашими настройками и вернуть сведения о ролике."""
    settings = {
        "quiet": True,          # не печатать лишнее
        "no_warnings": True,
        "no_color": True,
        "noprogress": True,     # прогресс покажем сами
        "ffmpeg_location": find_tool("ffmpeg"),
        "js_runtimes": {"deno": {"path": find_tool("deno")}},
        "noplaylist": True,     # из ссылки «ролик + плейлист» взять только ролик
        "extract_flat": "in_playlist",
        **options,              # добавить настройки, которые передала функция
    }
    try:
        with yt_dlp.YoutubeDL(settings) as ydl:
            info = ydl.extract_info(url, download=download)
    except yt_dlp.utils.DownloadError as error:
        raise DownloaderError(explain(error)) from error
    if info.get("_type") == "playlist":
        raise DownloaderError("Questo è il link di una playlist. Serve il link di un solo video.")
    return info


def _progress_hook(on_progress, pair=False):
    """Превратить подробный отчёт yt-dlp в одно число: проценты от 0 до 100.

    pair=True означает, что картинка и звук качаются двумя отдельными файлами.
    """
    best = 0

    def hook(report):
        nonlocal best       # менять переменную best из внешней функции
        total = report.get("total_bytes") or report.get("total_bytes_estimate")
        if not on_progress or report["status"] != "downloading" or not total:
            return
        percent = report.get("downloaded_bytes", 0) / total * 100
        stream = report.get("info_dict", {})
        if pair and stream.get("acodec") == "none":
            percent = percent * 0.9             # картинка: от 0 до 90
        elif pair and stream.get("vcodec") == "none":
            percent = 90 + percent * 0.1        # потом звук: от 90 до 100
        best = max(best, min(percent, 100))     # не давать полосе ехать назад
        on_progress(best)
    return hook


# ---------- Сведения о ролике ----------

def get_info(url):
    """Узнать название, длительность, доступные качества и языки текста."""
    info = _run(url, {}, download=False)
    return {
        "title": info.get("title") or "Senza titolo",
        "site": info.get("extractor_key") or "",
        "duration": info.get("duration"),
        "thumbnail": _find_thumbnail(info),
        "qualities": _find_qualities(info),
        "audio_size": _size(_best_audio(info)),
        "has_audio": any(f.get("acodec") != "none" for f in info.get("formats", [])),
        "texts": _find_texts(info),
    }


def _size(stream):
    """Размер в байтах или None, если сайт его не сообщил."""
    return stream.get("filesize") or stream.get("filesize_approx")


def _best_audio(info):
    """Найти лучший отдельный звук. Если его нет, вернуть пустой словарь."""
    streams = [
        f for f in info.get("formats", [])
        if f.get("vcodec") == "none" and f.get("acodec") != "none"
    ]
    m4a = [f for f in streams if f.get("ext") == "m4a"]
    return max(m4a or streams, key=lambda f: f.get("abr") or 0, default={})


def _find_qualities(info):
    """Собрать список качеств от большего к меньшему, без повторов."""
    videos = [f for f in info.get("formats", []) if f.get("vcodec") != "none"]
    audio_size = _size(_best_audio(info)) or 0
    result = {}         # высота -> сведения; одинаковые высоты не повторятся
    for f in videos:
        height = f.get("height")
        if not height:
            continue
        short_side = min(height, f.get("width") or height)  # у вертикальных это ширина
        note = re.match(r"\d+p", f.get("format_note") or "")
        size = _size(f)
        if size and f.get("acodec") == "none":
            size += audio_size
        is_h264 = (f.get("vcodec") or "").startswith("avc1")
        if height not in result or is_h264:     # такой же выбор сделает загрузка
            result[height] = {
                "height": height,
                "label": note[0] if note else f"{short_side}p",
                "size": size,
            }
    if videos and not result:
        return [{"height": None, "label": "Migliore", "size": None}]
    return [result[height] for height in sorted(result, reverse=True)]


def _find_thumbnail(info):
    """Выбрать картинку-обложку, желательно в формате JPG."""
    links = [t["url"] for t in info.get("thumbnails") or [] if t.get("url")]
    jpg = [link for link in links if ".jpg" in link]
    return (jpg or links or [None])[-1]


def load_picture(link):
    """Скачать обложку. Без неё можно обойтись, поэтому ошибка не страшна."""
    if not link:
        return None
    try:
        with yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True}) as ydl:
            return ydl.urlopen(link).read()
    except Exception:
        return None


def _find_texts(info):
    """Собрать список субтитров: сначала сделанные людьми, потом автоматические."""
    manual = [
        {"lang": lang, "auto": False}
        for lang in info.get("subtitles") or {}
        if lang != "live_chat"      # это чат трансляции, а не субтитры
    ]
    # YouTube предлагает автоперевод на сотню языков. Берём только язык оригинала.
    captions = info.get("automatic_captions") or {}
    original = [lang for lang in captions if lang.endswith("-orig")]
    if not original and info.get("language") in captions:
        original = [info["language"]]
    return manual + [{"lang": lang, "auto": True} for lang in original]


def _download(url, folder, kind, options):
    """Скачать во временную папку и перенести в папку ролика только готовый файл.

    Так загрузки не мешают друг другу, а после отмены не остаётся мусора.
    """
    with tempfile.TemporaryDirectory(dir=folder, prefix=".video-downloader-") as temp:
        info = _run(url, {**options, "outtmpl": str(Path(temp) / "file.%(ext)s")}, download=True)
        ready = Path(info["requested_downloads"][0]["filepath"])
        height = f" [{info['height']}p]" if kind == "video" and info.get("height") else ""
        return _keep(info, folder, kind, height + ready.suffix, ready)


def _keep(info, folder, kind, ending, ready):
    """Положить файл в папку с названием ролика и записать в список скачанного."""
    title, site, video_id = info.get("title") or "Video", info.get("extractor_key") or "", info.get("id") or ""
    home = library.video_folder(folder, site, video_id, title)
    path = library.place(ready, home / (library.safe_name(title) + ending))
    library.add(kind, path, title, site, video_id, info.get("duration"))
    return path


# ---------- Видео ----------

def download_video(url, folder, height=None, on_progress=None):
    """Скачать видео не выше height точек (None означает лучшее качество)."""
    limit = f"[height<={height}]" if height else ""
    return _download(url, folder, "video", {
        # YouTube хранит картинку и звук отдельно: берём оба, ffmpeg их склеит.
        # После «/» запасной вариант: один файл, где всё уже вместе.
        "format": f"bestvideo{limit}+bestaudio/best{limit}",
        # При равном размере предпочесть H.264 и AAC: их открывает QuickTime.
        "format_sort": ["res", "vcodec:h264", "acodec:aac"],
        "merge_output_format": "mp4",
        "progress_hooks": [_progress_hook(on_progress, pair=True)],
    })


# ---------- Аудио ----------

def download_audio(url, folder, kind="m4a", on_progress=None):
    """Скачать только звук. kind: "m4a" или "mp3"."""
    if kind not in ("m4a", "mp3"):
        raise ValueError("kind deve essere m4a o mp3")
    return _download(url, folder, "audio", {
        "format": "bestaudio[ext=m4a]/bestaudio/best",
        "postprocessors": [{
            "key": "FFmpegExtractAudio",
            "preferredcodec": kind,
            "preferredquality": "192",
        }],
        "progress_hooks": [_progress_hook(on_progress)],
    })


# ---------- Текст ----------

def download_text(url, folder, lang, auto=False, with_times=False):
    """Сохранить субтитры: .txt (просто текст) или .srt (текст со временем)."""
    # Временная папка исчезнет сама, когда закончится блок with.
    with tempfile.TemporaryDirectory(dir=folder, prefix=".video-downloader-") as temp:
        info = _run(url, {
            "skip_download": True,      # само видео не нужно
            "writesubtitles": not auto,
            "writeautomaticsub": auto,
            "subtitleslangs": [re.escape(lang)],
            "subtitlesformat": "vtt/srt",
            "outtmpl": str(Path(temp) / "text.%(ext)s"),
        }, download=True)
        files = [f for f in Path(temp).iterdir() if f.suffix in (".vtt", ".srt")]
        if not files:
            raise DownloaderError("Impossibile ottenere il testo di questo video.")
        cues = parse_subtitles(files[0].read_text(encoding="utf-8"))
        if auto:
            cues = remove_repeats(cues)
        if not cues:
            raise DownloaderError("I sottotitoli ci sono, ma sono vuoti.")

        ready = Path(temp) / "ready"
        ready.write_text(to_srt(cues) if with_times else to_plain(cues), encoding="utf-8")
        return _keep(info, folder, "text", f" [{lang}]{'.srt' if with_times else '.txt'}", ready)


TIME_LINE = re.compile(r"((?:\d+:)?\d+:\d+[.,]\d+)\s*-->\s*((?:\d+:)?\d+:\d+[.,]\d+)")


def parse_subtitles(raw):
    """Разобрать файл субтитров в список реплик (начало, конец, строки)."""
    cues = []
    lines = None                        # пока не встретили время, строки не собираем
    for line in raw.splitlines():
        found = TIME_LINE.search(line)
        if found:
            lines = []
            cues.append((found[1], found[2], lines))
        elif line == "":
            lines = None                # пустая строка заканчивает реплику
        elif lines is not None:
            clean = re.sub(r"<[^>]*>", "", line)    # убрать метки вроде <c>
            for code, char in (("&nbsp;", " "), ("&lt;", "<"), ("&gt;", ">"), ("&amp;", "&")):
                clean = clean.replace(code, char)
            if clean.strip():
                lines.append(clean.strip())
    return [cue for cue in cues if cue[2]]


def remove_repeats(cues):
    """Убрать повторы: автосубтитры показывают прошлую строку ещё раз."""
    result, previous = [], []
    for start, end, lines in cues:
        new_lines = [line for line in lines if line not in previous]
        if new_lines:
            result.append((start, end, new_lines))
        previous = lines
    return result


def to_plain(cues):
    return "\n".join(line for _, _, lines in cues for line in lines) + "\n"


def to_srt(cues):
    def fix(time):                      # 01:02.500 -> 00:01:02,500
        time = time.replace(".", ",")
        return time if time.count(":") == 2 else "00:" + time
    blocks = [
        f"{number}\n{fix(start)} --> {fix(end)}\n" + "\n".join(lines)
        for number, (start, end, lines) in enumerate(cues, start=1)
    ]
    return "\n\n".join(blocks) + "\n"
