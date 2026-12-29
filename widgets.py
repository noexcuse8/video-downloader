"""Общие детали окна: работник, надписи, кнопки, строка с файлом."""

import subprocess
import sys

from PySide6.QtCore import QMimeData, Qt, QThread, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QDrag
from PySide6.QtWidgets import QApplication, QFrame, QLabel, QPushButton

import downloader
import translations
from translations import t


# ---------- Работник: делает долгое дело, пока окно живёт своей жизнью ----------

class Worker(QThread):
    """Запускает функцию в отдельном потоке и сообщает окну, что вышло."""

    progress = Signal(float)
    done = Signal(object)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, job):
        super().__init__()
        self.job = job              # функция, которую надо выполнить
        self.stop_asked = False

    def report(self, percent):
        """Эту функцию downloader вызывает, когда меняются проценты."""
        if self.stop_asked:
            raise downloader.Cancelled("Annullato")
        self.progress.emit(percent)

    def run(self):                  # Qt сам выполнит run() в новом потоке
        try:
            result = self.job(self.report)
        except downloader.Cancelled:
            self.cancelled.emit()
        except downloader.DownloaderError as error:
            self.failed.emit(str(error))
        except Exception as error:  # неожиданная ошибка не должна закрыть окно
            self.failed.emit(t("Errore imprevisto: {}", str(error)))
        else:
            self.done.emit(result)


# ---------- Маленькие помощники ----------

def human_size(size):
    if not size:
        return ""
    if size >= 1e9:
        text = f"≈ {size / 1e9:.1f} GB"
        return text.replace(".", ",") if translations.language == "it" else text
    return f"≈ {max(1, round(size / 1e6))} MB"


def human_time(seconds):
    if not seconds:
        return ""
    minutes, seconds = divmod(int(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02}:{seconds:02}" if hours else f"{minutes}:{seconds:02}"


def write(widget, text, *values):
    """Написать text на нужном языке и запомнить его, чтобы потом перевести заново."""
    widget.setProperty("text_it", text)
    widget.setProperty("values", list(values))
    widget.setText(t(text, *values))


def label(text, name="", wrap=False, translate=True):
    widget = QLabel(text)           # название ролика не переводим: translate=False
    if translate:
        write(widget, text)
    widget.setObjectName(name)      # по этому имени style.qss находит надпись
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setWordWrap(wrap)
    return widget


def button(text, name, action):
    widget = QPushButton()
    write(widget, text)
    widget.setObjectName(name)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    widget.clicked.connect(action)  # нажали кнопку -> выполнилась функция action
    return widget


def clear(layout):
    while layout.count():
        widget = layout.takeAt(0).widget()
        if widget:
            widget.hide()
            widget.deleteLater()


def show_in_finder(path):
    if sys.platform == "darwin":
        subprocess.run(["open", "-R", str(path)])       # выделить файл в Finder
    else:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent)))


class FileRow(QFrame):
    """Строка с готовым файлом. Её можно перетащить мышкой в DaVinci, Premiere или Finder."""

    def __init__(self, name="card"):
        super().__init__()
        self.setObjectName(name)
        self.path = None            # файл появится, когда будет готов
        self.pressed_at = None

    def mousePressEvent(self, event):
        self.pressed_at = event.position().toPoint()

    def mouseMoveEvent(self, event):
        if not self.path or self.pressed_at is None or not self.path.exists():
            return
        moved = (event.position().toPoint() - self.pressed_at).manhattanLength()
        if moved >= QApplication.startDragDistance():
            self.pressed_at = None
            drag = self.make_drag()
            drag.exec(Qt.DropAction.CopyAction)     # только копия, наш файл останется на месте

    def make_drag(self):
        data = QMimeData()
        data.setUrls([QUrl.fromLocalFile(str(self.path))])
        drag = QDrag(self)
        drag.setMimeData(data)
        drag.setPixmap(self.grab())
        return drag
