"""Страница «Video scaricati»: список скачанных видео и вырезанных фрагментов."""

import hashlib
import subprocess
from pathlib import Path

from PySide6.QtCore import QDateTime, QLocale, Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget

import cutter
import library
import translations
from widgets import FileRow, Worker, button, clear, human_time, label, show_in_finder, write


def cover_file(path):
    """Где лежит обложка этого видео. Имя обложки получаем из пути к видео."""
    return library.FOLDER / "covers" / (hashlib.sha1(str(path).encode()).hexdigest() + ".jpg")


def day(seconds):
    """Дата вида «29 dic 2026» на языке окна."""
    language = QLocale.Language.Italian if translations.language == "it" else QLocale.Language.English
    return QLocale(language).toString(QDateTime.fromSecsSinceEpoch(int(seconds)), "d MMM yyyy")


class VideoCard(QFrame):
    """Одно видео. Щелчок открывает редактор."""

    clicked = Signal()

    def __init__(self, item):
        super().__init__(objectName="card")
        self.path = Path(item["path"])
        self.exists = self.path.exists()

        self.cover = QLabel(objectName="cover")
        self.cover.setFixedSize(144, 81)
        self.cover.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.show_cover()
        name = label(item["title"], "cardName", wrap=True, translate=False)
        texts = QVBoxLayout()
        texts.addWidget(name)
        height = self.path.stem.rpartition("[")[2].rstrip("]") if self.path.stem.endswith("p]") else ""
        facts = [human_time(item.get("duration")), height, day(item.get("date") or 0)]
        texts.addWidget(label("  •  ".join(f for f in facts if f), "muted", translate=False))
        if not self.exists:
            texts.addWidget(label("File non trovato: è stato spostato o eliminato.", "error", wrap=True))
        texts.addStretch()
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 12, 12, 12)
        row.setSpacing(14)
        row.addWidget(self.cover)
        row.addLayout(texts, 1)
        if self.exists:
            row.addWidget(button("Mostra", "plain", lambda: show_in_finder(self.path)))
            self.setCursor(Qt.CursorShape.PointingHandCursor)

    def show_cover(self):
        picture = QPixmap(str(cover_file(self.path)))
        if not picture.isNull():
            ratio = self.devicePixelRatioF()
            picture = picture.scaled(int(144 * ratio), int(81 * ratio), Qt.AspectRatioMode.KeepAspectRatio,
                                     Qt.TransformationMode.SmoothTransformation)
            picture.setDevicePixelRatio(ratio)
            self.cover.setPixmap(picture)

    def mouseReleaseEvent(self, event):
        if self.exists and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()


class ClipRow(FileRow):
    """Сохранённый фрагмент под своим видео. Его можно перетащить в монтажку."""

    def __init__(self, item):
        super().__init__("small")
        self.path = Path(item["path"])
        exists = self.path.exists()
        name = label(self.path.name, "", translate=False)
        name.setMinimumWidth(10)
        name.setToolTip(self.path.name)
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 6, 8, 6)
        row.addWidget(name, 1)
        if exists:
            row.addWidget(label(human_time(item.get("duration")) or "0:00", "muted", translate=False))
            row.addWidget(button("Mostra", "tiny", lambda: show_in_finder(self.path)))
            self.setCursor(Qt.CursorShape.OpenHandCursor)
        else:
            row.addWidget(label("File non trovato", "error"))


class SavedPage(QScrollArea):
    open_video = Signal(dict)

    def __init__(self):
        super().__init__(widgetResizable=True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        page = QWidget(objectName="page")
        column = QVBoxLayout(page)
        column.setContentsMargins(28, 24, 28, 24)
        column.setSpacing(10)
        column.addWidget(label("Video scaricati", "h1"))
        self.message = label("", "muted", wrap=True)
        column.addWidget(self.message)
        self.list = QVBoxLayout()
        self.list.setSpacing(8)
        column.addLayout(self.list)
        column.addStretch()
        self.setWidget(page)
        self.artist = None          # работник, который рисует обложки
        self.failed_covers = set()

    def refresh(self):
        """Построить список заново."""
        clear(self.list)
        videos = library.videos()
        write(self.message, "Clicca su un video per ritagliarne un pezzo." if videos
              else "Qui appariranno i video che scarichi.")
        self.message.setObjectName("muted")
        self.message.style().polish(self.message)
        for item in videos:
            card = VideoCard(item)
            card.clicked.connect(lambda item=item: self.open_video.emit(item))
            self.list.addWidget(card)
            for clip in item["clips"]:
                box = QWidget()
                shift = QHBoxLayout(box)
                shift.setContentsMargins(40, 0, 0, 0)       # фрагменты стоят чуть правее
                shift.addWidget(ClipRow(clip))
                self.list.addWidget(box)
        self.draw_covers()

    def show_error(self, text):
        write(self.message, text)
        self.message.setObjectName("error")
        self.message.style().polish(self.message)

    def draw_covers(self):
        """Обложка это кадр из самого видео. Готовим их в фоне и храним на будущее."""
        if self.artist:
            return
        todo = [Path(i["path"]) for i in library.videos()
                if Path(i["path"]).exists() and not cover_file(i["path"]).exists()
                and i["path"] not in self.failed_covers]
        if not todo:
            return

        def job(report):
            for path in todo:
                report(0)                   # здесь работник заметит просьбу остановиться
                try:
                    seconds = cutter.probe(path)["duration"]
                    data = cutter.frame_at(path, seconds * 0.15, 162, exact=False)
                except (cutter.DownloaderError, subprocess.SubprocessError, OSError):
                    data = None
                if data:
                    cover_file(path).parent.mkdir(parents=True, exist_ok=True)
                    cover_file(path).write_bytes(data)
                else:
                    self.failed_covers.add(str(path))

        self.artist = Worker(job)
        self.artist.finished.connect(self.covers_ready)
        self.artist.start()

    def covers_ready(self):
        self.artist.wait()
        stopped, self.artist = self.artist.stop_asked, None
        for number in range(self.list.count()):
            card = self.list.itemAt(number).widget()
            if isinstance(card, VideoCard):
                card.show_cover()
        if not stopped:
            self.draw_covers()      # пока рисовали, могли скачать что-то ещё
