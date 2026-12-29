"""Ножницы: вырезать фрагмент, склеить несколько, сделать GIF, MP3 и картинки.

Всю работу делает ffmpeg. Мы только собираем для него команду, список слов.
Оригинальное видео никогда не меняется: результат всегда новый файл.
"""

import re
import subprocess
import tempfile
import threading
from pathlib import Path

import library
from downloader import Cancelled, DownloaderError, explain, find_tool

SUFFIX = {"video": ".mp4", "mute": ".mp4", "gif": ".gif", "mp3": ".mp3", "png": ".png"}
_slots = threading.Semaphore(2)     # не больше двух сохранений сразу, остальные ждут


# ---------- Запуск ffmpeg ----------

def run_ffmpeg(words, seconds, report=None):
    """Запустить ffmpeg и сообщать проценты. seconds это длина результата."""
    command = [find_tool("ffmpeg"), "-hide_banner", "-nostdin", "-y", "-v", "error",
               "-progress", "pipe:1", "-stats_period", "0.2", *map(str, words)]
    with tempfile.TemporaryFile("w+", errors="replace") as errors:
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=errors, text=True)
        try:
            for line in process.stdout:         # ffmpeg пишет строки «имя=значение»
                name, _, value = line.strip().partition("=")
                if name == "out_time_us" and report:
                    done = int(value) / 1e6 if value.lstrip("-").isdigit() else 0
                    report(max(0, min(done / seconds * 100, 99)))
        except BaseException:                   # человек нажал «Отменить»
            process.kill()
            raise
        finally:
            process.stdout.close()
            process.wait()
        if process.returncode:
            errors.seek(0)
            lines = errors.read().strip().splitlines() or ["ffmpeg"]
            raise DownloaderError(explain(lines[-1]))


def encode(before, after, target, seconds, report=None):
    """Сжать видео в H.264: сначала быстрым чипом Mac, а если он отказался, процессором."""
    fast = ["-c:v", "h264_videotoolbox", "-q:v", "75"]
    slow = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "18"]
    for codec in (fast, slow):
        try:
            return run_ffmpeg([*before, *codec, "-pix_fmt", "yuv420p", *after,
                               "-movflags", "+faststart", target], seconds, report)
        except Cancelled:
            raise
        except DownloaderError:
            if codec is slow:
                raise


# ---------- Сведения о файле ----------

def probe(path):
    """Узнать длину, размер, частоту кадров и есть ли звук."""
    text = subprocess.run([find_tool("ffmpeg"), "-hide_banner", "-nostdin", "-i", str(path)],
                          capture_output=True, text=True, errors="replace").stderr
    length = re.search(r"Duration: (\d+):(\d+):([\d.]+)", text)
    video = re.search(r"Stream .*?Video: (\w+).*", text)
    size = video and re.search(r"\b(\d{2,5})x(\d{2,5})\b", video[0])
    if not (length and size):
        raise DownloaderError("Non riesco ad aprire questo video.")
    fps = re.search(r"([\d.]+) fps", video[0]) or re.search(r"([\d.]+) tbr", video[0])
    fps = float(fps[1]) if fps else 25
    # ffmpeg округляет: 23.98 на самом деле 24000/1001. За час набежала бы секунда.
    for exact in (24000 / 1001, 30000 / 1001, 60000 / 1001, 120000 / 1001):
        if abs(fps - exact) < 0.006:
            fps = exact
    return {
        "duration": int(length[1]) * 3600 + int(length[2]) * 60 + float(length[3]),
        "codec": video[1], "width": int(size[1]), "height": int(size[2]),
        "fps": fps or 25, "has_audio": "Audio: " in text,
    }


def frame_at(path, seconds, height, exact=True):
    """Вернуть кадр картинкой JPG. exact=False быстрее, но берёт соседний целый кадр."""
    answer = subprocess.run([
        find_tool("ffmpeg"), "-v", "error", "-nostdin", *([] if exact else ["-noaccurate_seek"]),
        "-ss", f"{max(0, seconds):.4f}", "-i", str(path), "-map", "0:v:0", "-frames:v", "1",
        "-vf", f"scale=-2:{height}", "-c:v", "mjpeg", "-q:v", "4", "-f", "image2pipe", "-",
    ], capture_output=True)
    return answer.stdout or None


def keyframe_before(path, seconds):
    """Найти ближайший целый кадр перед этим моментом: с него начнёт мгновенный рез."""
    answer = subprocess.run([
        find_tool("ffmpeg"), "-v", "error", "-nostdin", "-ss", f"{seconds + 0.001:.4f}", "-i", str(path),
        "-map", "0:v:0", "-c", "copy", "-copyts", "-frames:v", "1", "-f", "framecrc", "-",
    ], capture_output=True, text=True).stdout
    base = re.search(r"#tb 0: (\d+)/(\d+)", answer)
    packet = re.search(r"^0,\s*-?\d+,\s*(-?\d+)", answer, re.MULTILINE)
    if not (base and packet):
        return None
    return max(0, int(packet[1]) * int(base[1]) / int(base[2]))


# ---------- Вид: 9:16 и скорость ----------

def even(number):
    """Размер видео должен делиться на 2, иначе H.264 его не примет."""
    return int(number) // 2 * 2


def vertical_part(info):
    """Какой кусок кадра попадёт в вертикальное видео: ширина и высота."""
    width, height = info["width"], info["height"]
    if width * 16 >= height * 9:
        return even(height * 9 / 16), even(height)
    return even(width), even(width * 16 / 9)        # кадр и так узкий: срезать верх и низ


def stretch(info):
    """Во сколько раз придётся растянуть кусок, чтобы получить 1080x1920."""
    return 1080 / vertical_part(info)[0]


def picture_filters(info, speed, crop):
    """Собрать обработку картинки. crop это место рамки: 0 слева, 0.5 посередине, 1 справа."""
    filters = []
    if crop is not None:
        width, height = vertical_part(info)
        left = even((info["width"] - width) * crop)
        filters += [f"crop={width}:{height}:{left}:{even((info['height'] - height) / 2)}",
                    "scale=1080:1920:flags=lanczos", "setsar=1"]
    if speed != 1:      # вдвое быстрее значит: время каждого кадра разделить на 2
        filters += [f"setpts=(PTS-STARTPTS)/{speed}", f"fps={info['fps']:.6f}"]
    return filters


def sound_filters(speed):
    """atempo меняет скорость, но не высоту голоса. За один шаг не больше чем вдвое."""
    filters = []
    while speed > 2:
        filters.append("atempo=2")
        speed /= 2
    while speed < 0.5:
        filters.append("atempo=0.5")
        speed /= 0.5
    return filters + ([f"atempo={speed:g}"] if speed != 1 else [])


# ---------- Сохранение ----------

def window(start, end, fps):
    """Перевести начало и конец в «откуда» и «сколько» для ffmpeg.

    Отступаем на четверть кадра назад, чтобы из-за округления не потерять первый кадр.
    """
    quarter = 0.25 / fps
    begin = max(0, start - quarter)
    return ["-ss", f"{begin:.6f}", "-t", f"{end - quarter - begin:.6f}"]


def in_turn(job, report):
    """Подождать своей очереди и выполнить работу."""
    report = report or (lambda percent: None)
    while not _slots.acquire(timeout=0.2):
        report(0)
    try:
        return job(report)
    finally:
        _slots.release()


def save(source, start, end, name, kind="video", instant=False, report=None, speed=1, crop=None):
    """Сохранить фрагмент в папку видео.

    kind: "video", "mute" (без звука), "gif", "mp3" или "png" (один кадр, момент start).
    """
    return in_turn(lambda report: _save(
        Path(source), start, end, name, kind, instant, report, speed, crop), report)


def _save(source, start, end, name, kind, instant, report, speed, crop):
    info = probe(source)
    piece = [*window(start, end, info["fps"]), "-i", source]
    seconds = (end - start) / speed
    picture, sound = picture_filters(info, speed, crop), sound_filters(speed)
    instant = instant and kind in ("video", "mute") and speed == 1 and crop is None
    suffix = source.suffix if instant else SUFFIX[kind]
    with_sound = info["has_audio"] and kind != "mute"

    with tempfile.TemporaryDirectory(dir=source.parent, prefix=".video-downloader-") as temp:
        ready = Path(temp) / f"clip{suffix}"
        if instant:         # переложить готовые кадры, ничего не пересжимая
            begin = keyframe_before(source, start)
            if begin is None:
                raise DownloaderError("Questo video non si può tagliare all'istante.")
            seconds = end - begin
            run_ffmpeg(["-ss", f"{begin + 0.001:.4f}", "-i", source, "-t", f"{seconds:.4f}", "-map", "0:v:0",
                        *(["-map", "0:a:0"] if with_sound else []), "-c", "copy",
                        "-avoid_negative_ts", "make_zero", ready], seconds, report)
        elif kind == "png":
            run_ffmpeg([*piece, "-map", "0:v:0", "-frames:v", "1", ready], 1, report)
        elif kind == "gif":     # сначала подобрать 256 лучших цветов, потом рисовать ими
            small = ",".join([*picture, "fps=12.5", "scale='min(480,iw)':-2:flags=lanczos"])
            run_ffmpeg([*piece, "-filter_complex",
                        f"[0:v:0]{small},split[a][b];[a]palettegen=stats_mode=diff[p];"
                        "[b][p]paletteuse=dither=bayer:bayer_scale=5", ready], seconds, report)
        elif kind == "mp3":
            run_ffmpeg([*piece, "-map", "0:a:0", *(["-af", ",".join(sound)] if sound else []),
                        "-c:a", "libmp3lame", "-b:a", "192k", ready], seconds, report)
        else:
            words = ["-map", "0:v:0", *(["-vf", ",".join(picture)] if picture else [])]
            if with_sound:
                words += ["-map", "0:a:0", *(["-af", ",".join(sound)] if sound else [])]
            encode([*piece, *words], ["-c:a", "aac", "-b:a", "192k"], ready, seconds, report)
        report(100)
        path = library.place(ready, source.parent / (library.safe_name(name, 200) + suffix))
    library.add("clip" if kind == "video" else kind, path, path.stem,
                duration=None if kind == "png" else seconds, source=source)
    return path


# ---------- Склейка ----------

def join(pieces, name, report=None):
    """Склеить фрагменты в один ролик в том порядке, в каком они стоят в списке.

    Каждый фрагмент это словарь: source, start, end, speed, crop.
    """
    return in_turn(lambda report: _join(pieces, name, report), report)


def _join(pieces, name, report):
    infos = [probe(piece["source"]) for piece in pieces]
    sizes = [(1080, 1920) if piece["crop"] is not None else (even(info["width"]), even(info["height"]))
             for piece, info in zip(pieces, infos)]
    # Ролик будет лежачим или стоячим, как первый фрагмент, а размер возьмём у самого крупного такого
    lying = sizes[0][0] >= sizes[0][1]
    width, height = max((s for s in sizes if (s[0] >= s[1]) == lying), key=lambda s: s[0] * s[1])
    fps = min(60, max(info["fps"] for info in infos))

    inputs, chains, labels, total = [], [], "", 0
    for number, (piece, info) in enumerate(zip(pieces, infos)):
        seconds = (piece["end"] - piece["start"]) / piece["speed"]
        total += seconds
        inputs += [*window(piece["start"], piece["end"], info["fps"]), "-i", piece["source"]]
        # Привести все картинки к одному размеру: вписать целиком и добавить чёрные поля
        picture = [*picture_filters(info, piece["speed"], piece["crop"]),
                   f"scale={width}:{height}:force_original_aspect_ratio=decrease:force_divisible_by=2",
                   f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2", "setsar=1", "setpts=PTS-STARTPTS",
                   f"fps={fps:.6f}", "format=yuv420p"]
        chains.append(f"[{number}:v:0]{','.join(picture)}[v{number}]")
        # И все звуки к одному виду. Где звука нет, подставить тишину той же длины
        if info["has_audio"]:
            sound = [*sound_filters(piece["speed"]), "aresample=48000", "aformat=channel_layouts=stereo",
                     "asetpts=PTS-STARTPTS", "apad", f"atrim=duration={seconds:.6f}"]
            chains.append(f"[{number}:a:0]{','.join(sound)}[a{number}]")
        else:
            chains.append(f"anullsrc=r=48000:cl=stereo,atrim=duration={seconds:.6f}[a{number}]")
        labels += f"[v{number}][a{number}]"
    chains.append(f"{labels}concat=n={len(pieces)}:v=1:a=1[v][a]")

    source = Path(pieces[0]["source"])
    with tempfile.TemporaryDirectory(dir=source.parent, prefix=".video-downloader-") as temp:
        ready = Path(temp) / "clip.mp4"
        encode([*inputs, "-filter_complex", ";".join(chains), "-map", "[v]", "-map", "[a]"],
               ["-c:a", "aac", "-b:a", "192k"], ready, total, report)
        report(100)
        path = library.place(ready, source.parent / (library.safe_name(name, 200) + ".mp4"))
    library.add("clip", path, path.stem, duration=total, source=source)
    return path


# ---------- Копия для просмотра ----------

def make_preview(source, target, seconds, report=None):
    """Сделать лёгкую копию для просмотра. В ней целый кадр каждые 12, и перемотка мгновенная."""
    encode(["-i", source, "-map", "0:v:0", "-map", "0:a:0?", "-vf", "scale=-2:540", "-fps_mode", "passthrough"],
           ["-g", "12", "-c:a", "aac"], target, seconds, report)
    return target
