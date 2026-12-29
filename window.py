"""Окно приложения. Само ничего не скачивает, а просит об этом downloader.py."""

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from PySide6.QtCore import QLibraryInfo, QSettings, Qt, QTimer, QTranslator
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QComboBox, QFileDialog, QFrame, QHBoxLayout,
    QLabel, QLineEdit, QMainWindow, QProgressBar, QPushButton, QRadioButton,
    QScrollArea, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget,
)

import cutter
import downloader
import translations
from editor import Editor
from saved import SavedPage
from splash import SECONDS, Splash
from translations import t
from widgets import Worker, button, clear, human_size, human_time, label, show_in_finder, write

HERE = Path(__file__).parent


# ---------- Строки выбора и загрузки ----------

class Option(QRadioButton):
    """Строка выбора: кружок и название слева, размер справа."""

    def __init__(self, text, choice, size=None):
        super().__init__(t(text))
        self.text_it = text         # надпись до перевода
        self.choice = choice        # что скачивать, если выбрали эту строку
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 10, 0)
        right = label(human_size(size), "muted")
        right.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        row.addWidget(right, alignment=Qt.AlignmentFlag.AlignRight)
        self.setMinimumHeight(36)

    def hitButton(self, pos):       # нажимать можно на всю строку, не только на кружок
        return self.rect().contains(pos)


class DownloadRow(QFrame):
    """Одна загрузка на странице «Download»."""

    def __init__(self, title, details, worker):
        super().__init__()
        self.setObjectName("card")
        self.path = None
        self.worker = worker

        self.status = label("Inizio...", "muted", wrap=True)
        self.bar = QProgressBar(textVisible=False, maximum=100)
        self.action = button("Annulla", "plain", self.on_action)

        texts = QVBoxLayout()
        texts.addWidget(label(title, "cardName", wrap=True, translate=False))
        about = label("", "muted")
        write(about, *details)      # звёздочка раскладывает список на отдельные значения
        texts.addWidget(about)
        texts.addWidget(self.bar)
        texts.addWidget(self.status)
        row = QHBoxLayout(self)
        row.setContentsMargins(16, 14, 16, 14)
        row.setSpacing(16)
        row.addLayout(texts, 1)
        row.addWidget(self.action)

        worker.progress.connect(self.on_progress)
        worker.done.connect(self.on_done)
        worker.failed.connect(lambda text: self.finish(text))
        worker.cancelled.connect(lambda: self.finish("Annullato"))

    def on_progress(self, percent):
        self.bar.setValue(int(percent))
        if not self.worker.stop_asked:
            write(self.status, f"{percent:.0f}%" if percent < 100 else "Preparo il file...")

    def on_done(self, path):
        self.path = path
        self.bar.setValue(100)
        write(self.status, "Fatto: {}", path.name)
        write(self.action, "Mostra")

    def finish(self, text):
        write(self.status, text)
        self.bar.hide()
        self.action.hide()

    def on_action(self):
        if self.path is None:
            self.worker.stop_asked = True
            write(self.status, "Mi fermo...")
            self.action.setEnabled(False)
        else:
            show_in_finder(self.path)
        if self.path is not None:
            self.action.setEnabled(True)


# ---------- Главное окно ----------

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Video Downloader")
        self.resize(1120, 800)
        self.setMinimumSize(1060, 600)      # уже нельзя: размеры наедут на названия

        self.settings = QSettings("VideoDownloader", "VideoDownloader")
        self.info = None            # сведения о найденном ролике
        self.url = ""
        self.qt_texts = QTranslator(self)   # перевод меню «Копировать / Вставить»
        self.workers = {}           # что сейчас скачивается: выбор -> работник
        self.search = None          # работник, который узнаёт про ролик

        self.pages = QStackedWidget()
        self.pages.addWidget(self.build_main_page())
        self.pages.addWidget(self.build_downloads_page())
        self.saved = SavedPage()
        self.saved.open_video.connect(self.open_editor)
        self.pages.addWidget(self.saved)
        self.editor = Editor()
        self.editor.closed.connect(self.show_saved)
        self.editor.saved.connect(self.saved.refresh)
        self.pages.addWidget(self.editor)

        root = QWidget(objectName="root")
        row = QHBoxLayout(root)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        row.addWidget(self.build_sidebar())
        row.addWidget(self.pages, 1)
        self.setCentralWidget(root)
        self.link.setFocus()

    # ----- Внешний вид -----

    def build_sidebar(self):
        side = QFrame(objectName="sidebar")
        side.setFixedWidth(220)
        column = QVBoxLayout(side)
        column.setContentsMargins(12, 20, 12, 20)

        logo = QLabel()
        logo.setPixmap(QIcon(str(HERE / "icon.png")).pixmap(44, 44))
        head = QHBoxLayout()
        head.addWidget(logo)
        head.addWidget(label("Video Downloader", "appName"), 1)
        column.addLayout(head)
        column.addSpacing(20)

        self.nav_main = button("Scarica video", "nav", lambda: self.show_page(0))
        self.nav_list = button("Download", "nav", lambda: self.show_page(1))
        self.nav_saved = button("Video scaricati", "nav", self.show_saved)
        self.nav_group = QButtonGroup(self)     # в группе нажата только одна кнопка
        for nav in (self.nav_main, self.nav_list, self.nav_saved):
            nav.setCheckable(True)
            self.nav_group.addButton(nav)
            column.addWidget(nav)
        self.nav_main.setChecked(True)
        column.addStretch()

        languages = QHBoxLayout()
        self.language_group = QButtonGroup(self)
        for code, name in (("it", "Italiano"), ("en", "English")):
            choice = button(name, "lang", lambda _, code=code: self.change_language(code))
            choice.setCheckable(True)
            choice.setChecked(code == translations.language)
            self.language_group.addButton(choice)
            languages.addWidget(choice)
        column.addLayout(languages)
        return side

    def build_main_page(self):
        page = QWidget(objectName="page")
        column = QVBoxLayout(page)
        column.setContentsMargins(28, 24, 28, 24)
        column.setSpacing(14)
        column.addWidget(label("Scarica video da internet", "h1"))
        column.addWidget(label("Incolla il link di un video da YouTube, Vimeo o un altro sito", "muted"))

        self.link = QLineEdit(placeholderText="https://...", clearButtonEnabled=True)
        self.link.returnPressed.connect(self.find_video)
        self.find_button = button("Cerca", "primary", self.find_video)
        row = QHBoxLayout()
        row.setSpacing(12)
        row.addWidget(self.link, 1)
        row.addWidget(self.find_button)
        column.addLayout(row)

        self.message = label("", "muted", wrap=True)
        column.addWidget(self.message)

        # Карточка ролика спрятана, пока ролик не найден
        self.panel = QFrame(objectName="panel")
        self.panel_layout = QVBoxLayout(self.panel)
        self.panel_layout.setContentsMargins(16, 16, 16, 16)
        self.panel_layout.setSpacing(16)
        self.panel.hide()
        column.addWidget(self.panel)
        column.addStretch()

        scroll = QScrollArea(widgetResizable=True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(page)

        self.folder = QLineEdit(self.start_folder(), readOnly=True)
        self.save_button = button("Scarica", "primary", self.start_download)
        self.save_button.setEnabled(False)
        bottom = QHBoxLayout()
        bottom.setContentsMargins(28, 12, 28, 20)
        bottom.setSpacing(12)
        bottom.addWidget(label("Cartella", "muted"))
        bottom.addWidget(self.folder, 1)
        bottom.addWidget(button("Scegli...", "plain", self.choose_folder))
        bottom.addWidget(self.save_button)

        whole = QWidget(objectName="page")
        outer = QVBoxLayout(whole)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll, 1)
        outer.addLayout(bottom)
        return whole

    def build_downloads_page(self):
        page = QWidget(objectName="page")
        column = QVBoxLayout(page)
        column.setContentsMargins(28, 24, 28, 24)
        column.setSpacing(12)
        column.addWidget(label("Download", "h1"))
        self.empty = label("Qui appariranno i tuoi download.", "muted")
        column.addWidget(self.empty)
        self.rows = QVBoxLayout()
        self.rows.setSpacing(12)
        column.addLayout(self.rows)
        column.addStretch()
        scroll = QScrollArea(widgetResizable=True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(page)
        return scroll

    # ----- Страницы -----

    def show_page(self, number):
        if self.editor.path:                # уходим из редактора: остановить видео
            self.editor.leave_file()
        self.pages.setCurrentIndex(number)

    def show_saved(self):
        self.nav_saved.setChecked(True)
        self.show_page(2)
        self.saved.refresh()

    def open_editor(self, item):
        try:
            self.editor.open(item)
        except downloader.DownloaderError as error:
            self.saved.show_error(str(error))
        else:
            self.pages.setCurrentIndex(3)
            self.editor.setFocus()

    # ----- Язык -----

    def load_qt_texts(self):
        """Меню правой кнопки рисует сам Qt, итальянский перевод для него уже готов."""
        QApplication.removeTranslator(self.qt_texts)
        folder = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
        if translations.language == "it" and self.qt_texts.load("qtbase_it", folder):
            QApplication.installTranslator(self.qt_texts)

    def change_language(self, code):
        """Сменить язык сразу, не перезапуская программу и не трогая загрузки."""
        translations.language = code
        self.settings.setValue("language", code)
        self.settings.sync()
        self.load_qt_texts()
        for widget in self.findChildren(QLabel) + self.findChildren(QPushButton):
            if widget.property("text_it"):      # всё, что написала функция write
                write(widget, widget.property("text_it"), *widget.property("values"))
        self.saved.refresh()                    # даты тоже зависят от языка
        self.editor.retranslate()
        if self.editor.path:
            self.editor.setFocus()              # вернуть редактору клавиатуру
        if not self.panel.isHidden():           # карточки проще построить заново
            option = self.choices.checkedButton()
            chosen = self.choices.buttons().index(option) if option else None
            subtitles = self.language.currentIndex() if self.language else None
            self.build_panel()
            if chosen is not None:              # вернуть то, что было выбрано
                self.choices.buttons()[chosen].setChecked(True)
            if subtitles is not None:
                self.language.setCurrentIndex(subtitles)

    # ----- Папка -----

    def start_folder(self):
        saved = self.settings.value("folder", "")
        return saved if saved and Path(saved).is_dir() else str(Path.home() / "Downloads")

    def choose_folder(self):
        folder = QFileDialog.getExistingDirectory(self, t("Dove salvare"), self.folder.text())
        if folder:
            self.folder.setText(folder)
            self.settings.setValue("folder", folder)
            self.settings.sync()        # записать на диск сразу

    # ----- Поиск ролика -----

    def say(self, text, error=False):
        self.message.setObjectName("error" if error else "muted")
        self.message.style().polish(self.message)       # перечитать цвет из style.qss
        write(self.message, text)

    def find_video(self):
        url = self.link.text().strip()
        if self.search:                 # поиск уже идёт
            return
        if not url.startswith(("http://", "https://")):
            self.say("Incolla il link completo, deve iniziare con https://", error=True)
            return

        def job(report):
            info = downloader.get_info(url)
            info["picture"] = downloader.load_picture(info["thumbnail"])
            return info

        self.url = url
        self.panel.hide()
        self.save_button.setEnabled(False)
        write(self.save_button, "Scarica")
        self.find_button.setEnabled(False)
        self.say("Cerco il video...")
        self.search = Worker(job)
        self.search.done.connect(self.show_video)
        self.search.failed.connect(lambda text: self.say(text, error=True))
        self.search.finished.connect(self.search_ended)
        self.search.start()             # поток пошёл, окно не зависает

    def search_ended(self):
        self.search.wait()              # убедиться, что поток точно закончился
        self.search = None
        self.find_button.setEnabled(True)

    def show_video(self, info):
        self.info = info
        self.say("")
        self.build_panel()
        self.panel.show()

    def build_panel(self):
        """Построить карточку найденного ролика."""
        info = self.info
        clear(self.panel_layout)

        # Верх: обложка, название, сайт и длительность
        head = QWidget()
        row = QHBoxLayout(head)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(16)
        picture = QPixmap()
        if info["picture"] and picture.loadFromData(info["picture"]):
            cover = QLabel()
            ratio = self.devicePixelRatioF()    # на Retina точек вдвое больше
            picture = picture.scaled(
                int(240 * ratio), int(135 * ratio), Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation)
            picture.setDevicePixelRatio(ratio)
            cover.setPixmap(picture)
            row.addWidget(cover)
        texts = QVBoxLayout()
        texts.addWidget(label(t(info["title"]), "title", wrap=True, translate=False))
        facts = [info["site"], human_time(info["duration"])]
        texts.addWidget(label("  •  ".join(f for f in facts if f), "muted"))
        texts.addStretch()
        row.addLayout(texts, 1)
        self.panel_layout.addWidget(head)

        # Низ: три карточки. Группа следит, чтобы во всех трёх был один выбор
        self.choices = QButtonGroup(self)
        self.choices.buttonClicked.connect(self.update_save_button)
        cards = QWidget()
        row = QHBoxLayout(cards)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(12)
        row.addWidget(self.video_card(), 1)
        row.addWidget(self.audio_card(), 1)
        row.addWidget(self.text_card(), 1)
        self.panel_layout.addWidget(cards)

        options = self.choices.buttons()
        if options:
            options[0].setChecked(True)
        self.update_save_button()

    def card(self, name, options, empty_text, extra=None):
        frame = QFrame(objectName="card")
        column = QVBoxLayout(frame)
        column.setContentsMargins(12, 12, 12, 12)
        column.setSpacing(4)
        column.addWidget(label(name, "cardName"))
        for option in options:
            self.choices.addButton(option)
            column.addWidget(option)
        if not options:
            column.addWidget(label(empty_text, "muted", wrap=True))
        if extra:
            column.addSpacing(6)
            column.addWidget(extra)
        column.addStretch()
        return frame

    def video_card(self):
        nice = {"2160p": "4K (2160p)", "1440p": "2K (1440p)", "1080p": "Full HD (1080p)", "720p": "HD (720p)"}
        options = [
            Option(nice.get(q["label"], q["label"]), ("video", q["height"]), q["size"])
            for q in self.info["qualities"]
        ]
        return self.card("Video, MP4", options, "Qui non c'è video.")

    def audio_card(self):
        options = []
        if self.info["has_audio"]:
            mp3_size = (self.info["duration"] or 0) * 192_000 / 8
            options = [
                Option("M4A", ("audio", "m4a"), self.info["audio_size"]),
                Option("MP3, 192 kbps", ("audio", "mp3"), mp3_size),
            ]
        return self.card("Audio", options, "Qui non c'è audio.")

    def text_card(self):
        self.language = None
        options = []
        if self.info["texts"]:
            options = [
                Option("TXT, solo testo", ("text", False)),
                Option("SRT, con i tempi", ("text", True)),
            ]
            self.language = QComboBox()
            # Длинный код языка не должен растягивать карточку
            self.language.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            for text in self.info["texts"]:
                name = text["lang"].removesuffix("-orig")
                self.language.addItem(t("Lingua: {} (automatici)" if text["auto"] else "Lingua: {}", name), text)
        return self.card("Testo", options, "Questo video non ha sottotitoli.", self.language)

    def update_save_button(self):
        option = self.choices.checkedButton()
        self.save_button.setEnabled(option is not None)

    # ----- Скачивание -----

    def start_download(self):
        option = self.choices.checkedButton()
        kind, value = option.choice
        url, folder, title = self.url, self.folder.text(), self.info["title"]
        details = ["{}: {}", {"video": "Video", "audio": "Audio", "text": "Testo"}[kind], option.text_it]

        if kind == "video":
            job = lambda report: downloader.download_video(url, folder, value, report)
        elif kind == "audio":
            job = lambda report: downloader.download_audio(url, folder, value, report)
        else:
            text = self.language.currentData()
            details[0] = "{}: {}, {} (automatici)" if text["auto"] else "{}: {}, {}"
            details.append(text["lang"].removesuffix("-orig"))
            job = lambda report: downloader.download_text(
                url, folder, text["lang"], text["auto"], with_times=value)

        key = (url, folder, *details)
        if key in self.workers:
            self.say("È già in corso, guarda in «Download».")
            return

        worker = Worker(job)
        self.workers[key] = worker
        self.rows.insertWidget(0, DownloadRow(title, details, worker))
        worker.finished.connect(lambda: self.download_ended(key))
        worker.start()
        self.empty.hide()
        self.update_counter()
        self.nav_list.setChecked(True)
        self.show_page(1)

    def download_ended(self, key):
        self.workers.pop(key).wait()
        self.update_counter()
        self.saved.refresh()

    def update_counter(self):
        count = len(self.workers)
        if count:
            write(self.nav_list, "Download ({})", count)
        else:
            write(self.nav_list, "Download")

    def closeEvent(self, event):
        """Перед закрытием остановить загрузки и дождаться работников."""
        running = list(self.workers.values())
        for worker in running:
            worker.stop_asked = True
        artist = self.saved.artist
        if artist:
            artist.stop_asked = True
        for worker in running + [w for w in (self.search, artist) if w]:
            worker.wait(5000)
        self.editor.shut_down()
        event.accept()


def load_style():
    """Прочитать style.qss и подставить полный путь к картинке стрелки."""
    style = (HERE / "style.qss").read_text(encoding="utf-8")
    return style.replace("arrow.png", (HERE / "arrow.png").as_posix())


def self_test():
    """Проверка готового приложения: на месте ли помощники внутри него."""
    for name in ("ffmpeg", "deno"):
        flag = "-version" if name == "ffmpeg" else "--version"
        answer = subprocess.run([downloader.find_tool(name), flag], capture_output=True, text=True, check=True)
        print(answer.stdout.splitlines()[0])
    import yt_dlp_ejs
    print("yt-dlp", downloader.yt_dlp.version.__version__, "ejs", yt_dlp_ejs.version)
    print("player", test_player())


def test_player():
    """Сделать секунду тестового видео и дождаться, пока плеер покажет кадр."""
    app = QApplication(sys.argv)
    with tempfile.TemporaryDirectory() as temp:
        clip = Path(temp) / "test.mp4"
        cutter.encode(["-f", "lavfi", "-i", "testsrc2=s=320x180:d=1"], [], clip, 1)
        editor = Editor()
        editor.open({"path": str(clip), "title": "test"})
        stop = time.time() + 20
        while editor.screen.image is None and time.time() < stop:
            app.processEvents()
        picture = editor.screen.image
        editor.shut_down()
    if picture is None:
        raise SystemExit("Плеер не показал ни одного кадра")
    return f"{picture.width()}x{picture.height()}"


def main():
    if "--self-test" in sys.argv:
        self_test()
        sys.stdout.flush()
        os._exit(0)     # выйти сразу, не дожидаясь, пока плеер разберёт себя на части
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.styleHints().setColorScheme(Qt.ColorScheme.Dark)    # тёмная рамка окна
    app.setWindowIcon(QIcon(str(HERE / "icon.png")))
    app.setStyleSheet(load_style())
    saved = QSettings("VideoDownloader", "VideoDownloader").value("language", "it")
    translations.language = saved if saved in ("it", "en") else "it"
    window = MainWindow()
    window.load_qt_texts()
    splash = Splash()
    splash.show()

    def open_window():
        window.show()
        window.activateWindow()
        splash.close()

    QTimer.singleShot(int(SECONDS * 1000), open_window)     # через 2000 миллисекунд
    code = app.exec()
    os._exit(code)      # если работник завис на сети, не ждать его вечно


if __name__ == "__main__":
    main()
