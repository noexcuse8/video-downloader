"""Мини-редактор: выбрать фрагмент двумя ползунками и сохранить."""

import tempfile
from pathlib import Path

from PySide6.QtCore import QElapsedTimer, QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer, QVideoSink
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QProgressBar,
    QScrollArea, QScrollBar, QSizePolicy, QVBoxLayout, QWidget,
)

import cutter
import library
from timeline import Timeline, stamp
from translations import t
from widgets import FileRow, Worker, button, clear, label, show_in_finder, write

LONG_GIF = 15       # секунд: дальше GIF уже очень большой
BIG_STRETCH = 2     # во столько раз растянутая картинка уже заметно мутная
SPEEDS = (0.25, 0.5, 0.75, 1, 1.25, 1.5, 2, 3, 4)

# Номера клавиш на клавиатуре Mac. Они не зависят от раскладки:
# клавиша I остаётся клавишей I, даже если включён русский язык.
MAC_KEYS = {34: "I", 31: "O", 1: "S", 38: "J", 40: "K", 37: "L", 6: "Z", 49: "Space",
            123: "Left", 124: "Right", 36: "Return", 76: "Return"}
QT_KEYS = {
    Qt.Key.Key_I: "I", Qt.Key.Key_O: "O", Qt.Key.Key_S: "S", Qt.Key.Key_J: "J", Qt.Key.Key_K: "K",
    Qt.Key.Key_L: "L", Qt.Key.Key_Z: "Z", Qt.Key.Key_Space: "Space", Qt.Key.Key_Left: "Left",
    Qt.Key.Key_Right: "Right", Qt.Key.Key_Return: "Return", Qt.Key.Key_Enter: "Return",
}


class Screen(QWidget):
    """Экран плеера: рисует кадр, который прислал проигрыватель."""

    clicked = Signal()
    crop_moved = Signal(float)      # человек подвинул рамку 9:16

    def __init__(self):
        super().__init__()
        self.crop = None            # место рамки от 0 до 1, None значит «рамки нет»
        self.pressed_at = None
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumHeight(120)
        self.sink = QVideoSink(self)
        self.sink.videoFrameChanged.connect(self.show_frame)
        self.image, self.text = None, ""

    def show_frame(self, frame):
        if frame.isValid():
            self.image = frame.toImage()
            self.update()

    def picture_place(self):
        """Вписать кадр в экран, сохранив его форму."""
        size = self.image.size().scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
        return QRectF((self.width() - size.width()) / 2, (self.height() - size.height()) / 2,
                      size.width(), size.height())

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.fillRect(self.rect(), QColor("#05070b"))
        if self.image:
            place = self.picture_place()
            painter.drawImage(place, self.image)
            if self.crop is not None:       # затемнить то, что не попадёт в 9:16
                frame = self.crop_place(place)
                shade = QColor(5, 7, 11, 190)
                painter.fillRect(QRectF(place.left(), place.top(), frame.left() - place.left(), place.height()), shade)
                painter.fillRect(QRectF(frame.right(), place.top(), place.right() - frame.right(), place.height()), shade)
                painter.setPen(QPen(QColor("#ff7a1a"), 2))
                painter.drawRect(frame)
        elif self.text:
            painter.setPen(QColor("#9aa1b2"))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.text)

    def crop_place(self, place):
        """Где на экране стоит рамка 9:16."""
        width = min(place.width(), place.height() * 9 / 16)
        height = min(place.height(), width * 16 / 9)
        return QRectF(place.left() + (place.width() - width) * self.crop,
                      place.top() + (place.height() - height) / 2, width, height)

    def mousePressEvent(self, event):
        self.pressed_at, self.old_crop, self.moved = event.position().x(), self.crop, False

    def mouseMoveEvent(self, event):
        if self.pressed_at is None or self.crop is None or not self.image:
            return
        shift = event.position().x() - self.pressed_at
        self.moved = self.moved or abs(shift) >= QApplication.startDragDistance()
        place = self.picture_place()
        free = place.width() - self.crop_place(place).width()
        if self.moved and free > 0:
            self.crop = max(0, min(self.old_crop + shift / free, 1))
            self.crop_moved.emit(self.crop)
            self.update()

    def mouseReleaseEvent(self, event):
        if self.pressed_at is not None and not self.moved:      # просто щелчок: играть или пауза
            self.clicked.emit()
        self.pressed_at = None


class NameDialog(QDialog):
    """Спрашивает имя файла. Готовое имя уже выделено, хватит нажать Enter."""

    def __init__(self, parent, name, ending, note=""):
        super().__init__(parent)
        self.setObjectName("dialog")
        self.setWindowTitle(t("Nome del file"))
        self.setMinimumWidth(520)
        self.field = QLineEdit(name)
        self.field.selectAll()
        self.field.returnPressed.connect(self.accept)
        line = QHBoxLayout()
        line.addWidget(self.field, 1)
        line.addWidget(label(ending, "muted", translate=False))
        buttons = QHBoxLayout()
        buttons.addStretch()
        buttons.addWidget(button("Annulla", "plain", self.reject))
        save = button("Salva", "primary", self.accept)
        save.setDefault(True)
        buttons.addWidget(save)
        column = QVBoxLayout(self)
        column.setContentsMargins(20, 18, 20, 18)
        column.setSpacing(12)
        column.addWidget(label("Come vuoi chiamare il file?", "cardName"))
        column.addLayout(line)
        if note:
            column.addWidget(label(note, "error", wrap=True, translate=False))
        column.addLayout(buttons)


class SaveRow(FileRow):
    """Одно сохранение: сначала полоса и «Отменить», потом «Показать»."""

    def __init__(self, name, worker):
        super().__init__("small")
        self.worker = worker
        self.title = label(name, "", wrap=True, translate=False)
        self.title.setToolTip(name)
        self.title.setMinimumWidth(10)      # длинное имя не должно растягивать окно
        self.status = label("In attesa...", "muted", wrap=True)
        self.bar = QProgressBar(textVisible=False, maximum=100)
        self.action = button("Annulla", "tiny", self.on_action)
        self.action.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        line = QHBoxLayout()
        line.addWidget(self.status, 1)
        line.addWidget(self.action)
        column = QVBoxLayout(self)
        column.setContentsMargins(10, 8, 10, 8)
        column.setSpacing(5)
        column.addWidget(self.title)
        column.addWidget(self.bar)
        column.addLayout(line)
        worker.progress.connect(self.on_progress)
        worker.done.connect(self.on_done)
        worker.failed.connect(self.finish)
        worker.cancelled.connect(lambda: self.finish("Annullato"))

    def on_progress(self, percent):
        self.bar.setValue(int(percent))
        if percent and not self.worker.stop_asked:
            write(self.status, f"{percent:.0f}%")

    def on_done(self, path):
        self.path = path
        self.bar.hide()
        self.title.setText(path.name)
        self.title.setToolTip(path.name)
        write(self.status, "Pronto, trascinalo dove vuoi")
        write(self.action, "Mostra")
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def finish(self, text):
        write(self.status, text)
        self.bar.hide()
        self.action.hide()

    def on_action(self):
        if self.path:
            show_in_finder(self.path)
        else:
            self.worker.stop_asked = True
            write(self.status, "Mi fermo...")
            self.action.hide()


class PieceRow(QFrame):
    """Отложенный фрагмент: галочка, картинка, время и крестик. Строку можно таскать вверх и вниз."""

    chosen = Signal()               # щёлкнули: показать этот фрагмент
    removed = Signal()
    dragged = Signal(int)           # тащат мышкой: высота, на которой сейчас мышка
    dropped = Signal()

    def __init__(self, piece, number, here):
        super().__init__(objectName="small")
        self.piece, self.pressed_at, self.moving = piece, None, False
        self.check = QCheckBox()
        self.check.setChecked(piece["checked"])
        self.check.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        picture = QLabel()
        if not piece["image"].isNull():
            ratio = self.devicePixelRatioF()
            small = QPixmap.fromImage(piece["image"]).scaled(
                int(44 * ratio), int(36 * ratio), Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation)
            small.setDevicePixelRatio(ratio)
            picture.setPixmap(small)
        name = label("", "")
        write(name, "Frammento {}", number)
        texts = QVBoxLayout()
        texts.setSpacing(1)
        texts.addWidget(name)
        texts.addWidget(label(f"{stamp(piece['start'])} – {stamp(piece['end'])}", "tinyText", translate=False))
        facts = ["9:16"] if piece["crop"] is not None else []
        facts += [f"{piece['speed']:g}x"] if piece["speed"] != 1 else []
        facts += [piece["title"]] if not here else []       # фрагмент из другого видео
        if facts:
            more = label("  ·  ".join(facts), "tinyText", translate=False)
            more.setMinimumWidth(10)
            texts.addWidget(more)
        self.setToolTip(piece["title"])
        cross = button("×", "tiny", lambda: self.removed.emit())
        cross.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        row = QHBoxLayout(self)
        row.setContentsMargins(8, 6, 8, 6)
        row.setSpacing(7)
        row.addWidget(self.check)
        row.addWidget(picture)
        row.addLayout(texts, 1)
        row.addWidget(cross)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self, event):
        self.pressed_at, self.moving = event.position().y(), False

    def mouseMoveEvent(self, event):
        if self.pressed_at is None:
            return
        self.moving = self.moving or abs(event.position().y() - self.pressed_at) >= QApplication.startDragDistance()
        if self.moving:
            self.dragged.emit(self.mapToParent(event.position().toPoint()).y())

    def mouseReleaseEvent(self, event):
        was_moving, self.pressed_at, self.moving = self.moving, None, False
        (self.dropped if was_moving else self.chosen).emit()


class Editor(QWidget):
    closed = Signal()
    saved = Signal()

    def __init__(self):
        super().__init__(objectName="page")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.path, self.info = None, None
        self.memory = {}            # что было выбрано в каждом видео, пока программа открыта
        self.saves = []             # работники, которые сейчас сохраняют
        self.helpers = []           # работники, которые делают копию для просмотра
        self.previews = tempfile.TemporaryDirectory(prefix="video-downloader-preview-")
        self.pieces = []            # отложенные фрагменты, можно из разных видео
        self.speed = 1              # с какой скоростью сохранять
        self.shuttle = 0            # скорость клавиш J и L: -2, -1, 0, 1, 2...
        self.loading, self.and_then = False, None
        self.stop_at = None         # где остановить просмотр фрагмента

        self.screen = Screen()
        self.screen.clicked.connect(self.toggle_play)
        self.screen.crop_moved.connect(self.move_crop)
        self.sound = QAudioOutput(self)
        self.player = QMediaPlayer(self)
        self.player.setAudioOutput(self.sound)
        if hasattr(self.player, "setPitchCompensation"):    # менять скорость, но не голос
            self.player.setPitchCompensation(True)
        self.player.setVideoSink(self.screen.sink)
        self.player.mediaStatusChanged.connect(self.on_media)

        self.clock = QTimer(self, interval=15)          # следит за моментом во время игры
        self.clock.timeout.connect(self.tick)
        self.seeker = QTimer(self, interval=30, singleShot=True)    # не чаще 30 раз в секунду
        self.seeker.timeout.connect(self.seek_now)
        self.back_time = QElapsedTimer()
        self.shift_timer = QTimer(self, interval=250, singleShot=True)
        self.shift_timer.timeout.connect(self.find_shift)
        self.build()

    # ----- Внешний вид -----

    def build(self):
        self.title = label("", "title", translate=False)
        self.title.setMinimumWidth(10)
        head = QHBoxLayout()
        head.setSpacing(14)
        head.addWidget(self.tool("‹ Indietro", self.leave))
        head.addWidget(self.title, 1)

        self.track = Timeline()
        self.track.moved.connect(self.go_to)
        self.track.selected.connect(self.select)
        self.track.view_changed.connect(self.update_scroll)
        self.scroll = QScrollBar(Qt.Orientation.Horizontal)
        self.scroll.valueChanged.connect(lambda value: self.track.set_offset(value / 1000))

        self.play_button = self.tool("▶", self.toggle_play)
        self.play_button.setFixedWidth(48)
        self.times = label("", "times", translate=False)
        tools = QHBoxLayout()
        tools.setSpacing(8)
        tools.addWidget(self.play_button)
        tools.addWidget(self.tool("✂ Taglia", self.cut))
        tools.addWidget(self.tool("−", lambda: self.track.set_zoom(self.track.zoom / 1.6)))
        tools.addWidget(self.tool("+", lambda: self.track.set_zoom(self.track.zoom * 1.6)))
        tools.addSpacing(8)
        tools.addWidget(self.times, 1)
        self.vertical = self.tool("9:16", self.toggle_vertical)
        self.vertical.setCheckable(True)
        self.speed_box = QComboBox()
        self.speed_box.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        for speed in SPEEDS:
            self.speed_box.addItem(f"{speed:g}x", speed)
        self.speed_box.setCurrentIndex(SPEEDS.index(1))
        self.speed_box.currentIndexChanged.connect(self.change_speed)
        tools.addWidget(self.vertical)
        tools.addWidget(self.speed_box)

        self.instant = QCheckBox(t("Istantaneo"))
        self.instant.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.instant.toggled.connect(self.find_shift)
        self.shift_text = label("", "tinyText", wrap=True)
        self.png_button = self.tool("PNG", self.ask_photo)
        self.mp3_button = self.tool("MP3", lambda: self.ask_save("mp3"))
        self.mute_button = self.tool("Senza audio", lambda: self.ask_save("mute"))
        self.save_button = button("Salva", "primary", lambda: self.ask_save("video"))
        self.save_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        saving = QHBoxLayout()
        saving.setSpacing(8)
        saving.addWidget(self.instant)
        saving.addWidget(self.shift_text, 1)
        saving.addWidget(self.png_button)
        saving.addWidget(self.mp3_button)
        saving.addWidget(self.mute_button)
        saving.addWidget(self.tool("Salva GIF", lambda: self.ask_save("gif")))
        saving.addWidget(self.save_button)

        # Справа: отложенные фрагменты и то, что уже сохранено
        self.pieces_box, self.saves_box = QVBoxLayout(), QVBoxLayout()
        self.save_all = self.tool("", self.ask_save_all)
        self.join_button = self.tool("", self.ask_join)
        self.saved_title = label("Salvati", "cardName")
        inside = QWidget(objectName="page")
        column = QVBoxLayout(inside)
        column.setContentsMargins(0, 0, 8, 0)
        column.setSpacing(8)
        self.empty = label("Metti qui più pezzi, anche da video diversi: li salvi insieme o li unisci.",
                           "tinyText", wrap=True)
        column.addWidget(label("Frammenti", "cardName"))
        column.addWidget(self.tool("+ Aggiungi frammento", self.add_piece))
        column.addWidget(self.empty)
        column.addLayout(self.pieces_box)
        column.addWidget(self.save_all)
        column.addWidget(self.join_button)
        column.addSpacing(8)
        column.addWidget(self.saved_title)
        column.addLayout(self.saves_box)
        column.addStretch()
        self.side = QScrollArea(widgetResizable=True)
        self.side.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.side.setFixedWidth(250)
        self.side.setWidget(inside)
        middle = QHBoxLayout()
        middle.setSpacing(14)
        middle.addWidget(self.screen, 1)
        middle.addWidget(self.side)

        page = QVBoxLayout(self)
        page.setContentsMargins(24, 16, 24, 12)
        page.setSpacing(8)
        page.addLayout(head)
        page.addLayout(middle, 1)
        page.addWidget(self.track)
        page.addWidget(self.scroll)
        page.addLayout(tools)
        page.addLayout(saving)
        page.addWidget(label(
            "Spazio play  ·  I inizio  ·  O fine  ·  Invio salva  ·  S taglia  ·  ⌘Z annulla taglio  ·  "
            "← → fotogramma  ·  ⇧← → secondo  ·  J K L", "tinyText"))
        self.set_tips()

    def tool(self, text, action):
        """Обычная кнопка, которая не отбирает клавиатуру у редактора."""
        widget = button(text, "tool", action)
        widget.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        return widget

    def retranslate(self):
        """Надписи функции write переводит главное окно, здесь остальное."""
        self.instant.setText(t("Istantaneo"))
        self.set_tips()
        self.refresh()

    def set_tips(self):
        """Подсказки, которые видны, если подержать мышку над кнопкой."""
        self.png_button.setToolTip(t("Salva il fotogramma attuale"))
        self.vertical.setToolTip(t("Verticale per Reels e Shorts. Trascina il riquadro sul video."))
        self.speed_box.setToolTip(t("Velocità"))

    # ----- Открыть и закрыть -----

    def open(self, item):
        """Открыть видео из списка. Ошибку покажет страница «Video scaricati»."""
        path = Path(item["path"])
        info = cutter.probe(path)
        self.leave_file()
        self.path, self.info = path, info
        self.name = item["title"]
        self.title.setText(self.name)
        self.track.open(path, info)
        old = self.memory.get(path, {})
        self.track.start, self.track.end = old.get("start", 0), old.get("end", info["duration"])
        self.track.cuts = list(old.get("cuts", []))
        self.set_look(old.get("speed", 1), old.get("crop"))
        self.track.now = self.track.start
        for widget in (self.mp3_button, self.mute_button):
            widget.setEnabled(info["has_audio"])
        self.screen.image, self.screen.text = None, t("Preparo l'anteprima...")
        self.screen.update()
        self.show_pieces()
        ready = self.preview_file()
        if ready.exists():              # копия осталась с прошлого раза
            self.track.use_file(ready)
            self.play_file(ready)
        else:
            self.play_file(path)
            self.start_preview(ready)
        self.find_shift()
        self.refresh()
        self.setFocus()

    def play_file(self, path, and_then=None):
        """Открыть файл в плеере. and_then выполнится, когда он загрузится."""
        self.loading, self.and_then = True, and_then
        self.player.setSource(QUrl.fromLocalFile(str(path)))

    def on_media(self, status):
        # Плеер сообщает LoadedMedia и после каждой паузы, а нам нужен только первый раз.
        # И командовать им прямо из его же сигнала нельзя, поэтому ждём 0 миллисекунд.
        if status == QMediaPlayer.MediaStatus.LoadedMedia and self.loading:
            self.loading = False
            QTimer.singleShot(0, self.on_loaded)

    def on_loaded(self):
        if not self.path:
            return
        self.player.pause()             # на паузе плеер показывает кадр
        self.seek_now()
        if self.and_then:
            self.and_then()

    def preview_file(self):
        """Где лежит лёгкая копия этого видео. Папка исчезнет вместе с программой."""
        return Path(self.previews.name) / f"{abs(hash((str(self.path), self.path.stat().st_mtime)))}.mp4"

    def start_preview(self, ready):
        """В фоне сделать лёгкую копию: по ней перемотка мгновенная.

        Ещё она выручает, если Mac не умеет проигрывать формат оригинала (AV1).
        """
        source, seconds = self.path, self.info["duration"]
        draft = library.free_path(ready.with_name("draft-" + ready.name))
        worker = Worker(lambda report: cutter.make_preview(source, draft, seconds, report).rename(ready))
        worker.progress.connect(lambda percent: self.preview_progress(source, percent))
        worker.done.connect(lambda path: self.preview_ready(source, path))
        self.run(worker, self.helpers)

    def preview_progress(self, source, percent):
        if source == self.path and self.screen.image is None:
            self.screen.text = t("Preparo l'anteprima...") + f" {percent:.0f}%"
            self.screen.update()

    def preview_ready(self, source, preview):
        if source != self.path:         # человек уже открыл другое видео
            return
        and_then = None
        if self.playing():              # подменить файл на ходу и продолжить с того же места
            speed, stop_at = self.shuttle, self.stop_at

            def and_then():
                self.stop_at = stop_at
                self.play(speed)
            self.pause()
        self.track.use_file(preview)
        self.play_file(preview, and_then)

    def run(self, worker, shelf):
        """Запустить работника и держать на полке, пока он не закончит."""
        shelf.append(worker)

        def ended():
            worker.wait()
            shelf.remove(worker)
        worker.finished.connect(ended)
        worker.start()

    def leave_file(self):
        if self.path:
            self.memory[self.path] = {"start": self.track.start, "end": self.track.end,
                                      "cuts": self.track.cuts, "speed": self.speed, "crop": self.screen.crop}
        self.pause()
        self.player.setSource(QUrl())
        for worker in self.helpers:
            worker.stop_asked = True
        self.track.clear()
        self.path = None

    def leave(self):
        self.leave_file()
        self.closed.emit()

    def shut_down(self):
        """Программа закрывается: всё остановить и убрать за собой."""
        self.leave_file()
        workers = self.saves + self.helpers
        for worker in workers:
            worker.stop_asked = True
        self.track.maker.stop()
        for worker in workers + [self.track.maker]:
            worker.wait(5000)
        self.previews.cleanup()

    # ----- Просмотр -----

    def milliseconds(self, seconds):
        """Целимся в середину кадра, чтобы не попасть на соседний."""
        return round((min(seconds, self.info["duration"] - 1 / self.info["fps"]) + 0.5 / self.info["fps"]) * 1000)

    def playing(self):
        return self.clock.isActive()

    def go_to(self, seconds):
        """Перейти к моменту и показать его кадр."""
        if self.path:
            self.pause()
            self.set_now(max(0, min(self.track.snap(seconds), self.info["duration"] - 1 / self.info["fps"])))
            if not self.seeker.isActive():
                self.seeker.start()

    def seek_now(self):
        if self.path:
            self.player.setPosition(self.milliseconds(self.track.now))

    def set_now(self, seconds):
        self.track.now = seconds
        if self.playing() and self.track.zoom > 1:      # дорожка едет за моментом
            if not self.track.offset <= seconds <= self.track.offset + self.track.visible():
                self.track.set_offset(seconds)
        self.refresh()

    def toggle_play(self):
        if not self.path:
            return
        if self.playing():
            return self.pause()
        start, end, frame = self.track.start, self.track.end, 1 / self.info["fps"]
        if end - 1.5 * frame <= self.track.now <= end:      # фрагмент доиграл: начать сначала
            self.track.now = start
        # Внутри фрагмента играем до его конца, снаружи просто смотрим дальше
        self.stop_at = end if start <= self.track.now < end else None
        self.play(self.speed)

    def play(self, speed):
        self.shuttle = speed
        if speed > 0:
            self.player.setPlaybackRate(speed)
            self.player.setPosition(self.milliseconds(self.track.now))
            self.player.play()
        else:
            self.player.pause()
            self.back_time.start()
        self.clock.start()
        write(self.play_button, "❚❚")

    def pause(self):
        self.clock.stop()
        self.shuttle, self.stop_at = 0, None
        self.player.pause()
        self.player.setPlaybackRate(1)
        write(self.play_button, "▶")

    def tick(self):
        """Во время игры: подвинуть линию и остановиться вовремя."""
        frame, last = 1 / self.info["fps"], self.info["duration"] - 1 / self.info["fps"]
        if self.shuttle < 0:            # назад плеер не умеет, поэтому шагаем сами
            if self.back_time.elapsed() < 40:
                return
            self.set_now(max(0, self.track.now + self.back_time.restart() / 1000 * self.shuttle))
            self.seek_now()
            if self.track.now == 0:
                self.pause()
            return
        now = self.player.position() / 1000
        end = self.stop_at if self.stop_at is not None else self.info["duration"]
        if now >= end - frame / 2 or self.player.playbackState() == QMediaPlayer.PlaybackState.StoppedState:
            self.pause()
            self.set_now(max(0, min(self.track.snap(end - frame), last)))
            self.seek_now()
        else:
            self.set_now(now)

    def frame_now(self):
        """Начало кадра, который сейчас на экране."""
        fps = self.info["fps"]
        return int(self.track.now * fps + 0.01) / fps

    # ----- Выбор фрагмента -----

    def select(self, start, end, show):
        self.track.start, self.track.end = start, end
        self.go_to(show)
        self.shift_timer.start()

    def mark_start(self):
        start = self.frame_now()
        self.track.start = start
        if self.track.end <= start:
            self.track.end = self.info["duration"]
        self.shift_timer.start()
        self.refresh()

    def mark_end(self):
        end = min(self.track.snap(self.frame_now() + 1 / self.info["fps"]), self.info["duration"])
        self.track.end = end            # кадр на экране ещё входит во фрагмент
        if self.track.start >= end:
            self.track.start = 0
        self.shift_timer.start()
        self.refresh()

    def cut(self):
        """Ножницы: разрезать дорожку в текущем моменте."""
        moment = self.frame_now() if self.path else 0
        if 0 < moment < self.track.duration and moment not in self.track.cuts:
            self.undo_list().append(moment)
            self.track.cuts = sorted(self.track.cuts + [moment])
            self.track.update()

    def undo_list(self):
        """В каком порядке резали, чтобы Cmd+Z отменял последний разрез."""
        return self.memory.setdefault(("cuts", self.path), [])

    def undo_cut(self):
        if self.path and self.undo_list():
            self.track.cuts.remove(self.undo_list().pop())
            self.track.update()

    def refresh(self):
        """Обновить надписи со временем."""
        track = self.track
        length = track.end - track.start
        text = f"I {stamp(track.start)}   O {stamp(track.end)}   =  {stamp(length)}"
        if self.speed != 1:             # сколько будет длиться готовый фрагмент
            text += f"  →  {stamp(length / self.speed)}"
        self.times.setText(text)
        track.update()

    def update_scroll(self):
        track = self.track
        self.scroll.blockSignals(True)
        self.scroll.setRange(0, max(0, int((track.duration - track.visible()) * 1000)))
        self.scroll.setPageStep(max(1, int(track.visible() * 1000)))
        self.scroll.setValue(int(track.offset * 1000))
        self.scroll.blockSignals(False)

    # ----- 9:16 и скорость -----

    def set_look(self, speed, crop):
        """Поставить скорость и рамку, например как у фрагмента из списка."""
        self.speed_box.setCurrentIndex(SPEEDS.index(speed))
        self.vertical.setChecked(crop is not None)
        self.screen.crop = crop
        self.look_changed()

    def toggle_vertical(self):
        self.screen.crop = 0.5 if self.vertical.isChecked() else None
        self.look_changed()

    def move_crop(self, crop):
        self.pause()

    def change_speed(self):
        self.speed = self.speed_box.currentData()
        self.look_changed()

    def look_changed(self):
        self.pause()
        self.screen.update()
        self.refresh()
        self.shift_timer.start()

    # ----- Мгновенный рез -----

    def find_shift(self):
        """Узнать, на сколько сдвинется начало, если не пересжимать видео."""
        if not self.path:
            return
        if self.speed != 1 or self.screen.crop is not None:     # тут без пересжатия никак
            self.instant.setEnabled(False)
            return write(self.shift_text, "Non disponibile con 9:16 o velocità")
        begin = cutter.keyframe_before(self.path, self.track.start)
        self.instant.setEnabled(begin is not None)
        if begin is None:
            self.instant.blockSignals(True)
            self.instant.setChecked(False)
            self.instant.blockSignals(False)
            return write(self.shift_text, "Questo video non si può tagliare all'istante.")
        if not self.instant.isChecked():
            return write(self.shift_text, "Senza ricodifica, l'inizio può spostarsi")
        shift = max(0, self.track.start - begin)
        text = "L'inizio non si sposta" if shift < 0.5 / self.info["fps"] else "Inizierà {} s prima"
        if self.info["codec"] != "h264":        # VP9 и AV1 монтажки открывают не всегда
            text += ". Formato {}: DaVinci potrebbe non aprirlo"
        values = ([f"{shift:.1f}"] if "Inizierà" in text else []) + ([self.info["codec"].upper()] if "Formato" in text else [])
        write(self.shift_text, text, *values)

    # ----- Сохранение -----

    def ask_name(self, name, ending, note=""):
        """Вернуть имя или None, если человек передумал."""
        self.pause()
        dialog = NameDialog(self, name, ending, note)
        agreed = dialog.exec() == QDialog.DialogCode.Accepted
        self.setFocus()
        return dialog.field.text().strip() or name if agreed else None

    def ask_save(self, kind):
        if not self.path or (kind in ("mp3", "mute") and not self.info["has_audio"]):
            return
        start, end = self.track.start, self.track.end
        note, seconds = "", (end - start) / self.speed
        if kind == "gif" and seconds > LONG_GIF:
            note = t("Il frammento dura {} s: la GIF sarà molto grande.", f"{seconds:.0f}")
        elif kind != "gif" and kind != "mp3" and self.screen.crop is not None:
            note = self.stretch_note([self.info])
        short = library.safe_name(self.name, 100)
        name = f"{short} {stamp(start, True)}-{stamp(end, True)}"
        name = self.ask_name(name, cutter.SUFFIX[kind], note)
        if name:
            self.save(self.path, start, end, name, kind, self.speed, self.screen.crop)

    def stretch_note(self, infos):
        """Предупредить, если для 9:16 придётся сильно растянуть маленькую картинку."""
        times = max([cutter.stretch(info) for info in infos], default=1)
        if times <= BIG_STRETCH:
            return ""
        return t("Il video è piccolo: per il 9:16 verrà ingrandito {} volte e sarà sfocato.", f"{times:.1f}")

    def ask_photo(self):
        """Стоп-кадр: то, что сейчас на экране, но из оригинала и в полном размере."""
        if self.path:
            now, frame = self.frame_now(), 1 / self.info["fps"]
            name = self.ask_name(f"{library.safe_name(self.name, 100)} {stamp(now, True)}", ".png")
            if name:
                self.save(self.path, now, now + frame, name, "png", 1, None)

    def save(self, source, start, end, name, kind, speed, crop):
        """Сохранять в фоне: редактор свободен, можно выбирать следующий фрагмент."""
        instant = self.instant.isChecked() and self.instant.isEnabled()
        self.start_saving(name, lambda report: cutter.save(
            source, start, end, name, kind, instant, report, speed, crop))

    def start_saving(self, name, job):
        worker = Worker(job)
        worker.done.connect(lambda path: self.saved.emit())
        row = SaveRow(name, worker)
        self.saves_box.insertWidget(0, row)
        self.saved_title.show()
        QTimer.singleShot(50, lambda: self.show_row(row))
        self.run(worker, self.saves)

    def show_row(self, row):
        """Прокрутить панель, чтобы было видно, как идёт сохранение."""
        if self.saves_box.indexOf(row) >= 0:
            self.side.ensureWidgetVisible(row)

    # ----- Несколько фрагментов -----

    def add_piece(self):
        if self.path:
            start = self.track.start
            picture = QImage.fromData(cutter.frame_at(self.track.source, start, 100, self.track.exact) or b"")
            self.pieces.append({"source": self.path, "title": self.name, "start": start, "end": self.track.end,
                                "speed": self.speed, "crop": self.screen.crop, "image": picture, "checked": True})
            self.show_pieces()

    def show_pieces(self):
        """Построить список фрагментов заново."""
        clear(self.pieces_box)
        for number, piece in enumerate(self.pieces, start=1):
            row = PieceRow(piece, number, piece["source"] == self.path)
            row.check.toggled.connect(lambda on, piece=piece: self.check_piece(piece, on))
            row.chosen.connect(lambda piece=piece: self.show_piece(piece))
            row.removed.connect(lambda piece=piece: self.remove_piece(piece))
            row.dragged.connect(lambda y, row=row: self.drag_piece(row, y))
            row.dropped.connect(lambda: QTimer.singleShot(0, self.show_pieces))     # обновить номера
            self.pieces_box.addWidget(row)
        self.empty.setVisible(not self.pieces)
        self.saved_title.setVisible(self.saves_box.count() > 0)
        self.count_pieces()

    def count_pieces(self):
        """Сколько фрагментов отмечено галочкой. Склеивать можно от двух."""
        count = len(self.checked())
        write(self.save_all, "Salva tutti ({})", count)
        write(self.join_button, "Unisci in un video ({})", count)
        self.save_all.setVisible(bool(self.pieces))
        self.join_button.setVisible(len(self.pieces) > 1)
        self.save_all.setEnabled(count > 0)
        self.join_button.setEnabled(count > 1)

    def checked(self):
        return [piece for piece in self.pieces if piece["checked"]]

    def check_piece(self, piece, on):
        piece["checked"] = on
        self.count_pieces()

    def show_piece(self, piece):
        """Вернуть ползунки, скорость и рамку как у этого фрагмента."""
        if piece["source"] != self.path:
            try:
                self.open({"path": str(piece["source"]), "title": piece["title"]})
            except cutter.DownloaderError as error:
                return write(self.shift_text, str(error))
        self.set_look(piece["speed"], piece["crop"])
        self.select(piece["start"], piece["end"], piece["start"])

    def drag_piece(self, row, y):
        """Фрагмент тащат: поставить его туда, где мышка."""
        old = self.pieces_box.indexOf(row)
        others = [self.pieces_box.itemAt(n).widget() for n in range(self.pieces_box.count()) if n != old]
        new = sum(y > other.geometry().center().y() for other in others)
        if new != old:
            self.pieces_box.insertWidget(new, self.pieces_box.takeAt(old).widget())
            self.pieces.insert(new, self.pieces.pop(old))

    def remove_piece(self, piece):
        self.pieces = [p for p in self.pieces if p is not piece]
        self.show_pieces()

    def pieces_note(self):
        """Предупреждение для отмеченных фрагментов 9:16."""
        try:
            return self.stretch_note([cutter.probe(p["source"]) for p in self.checked() if p["crop"] is not None])
        except cutter.DownloaderError:
            return ""               # файл пропал: об этом скажет само сохранение

    def ask_save_all(self):
        pieces = self.checked()
        name = self.ask_name(library.safe_name(self.name, 100), " 1, 2, 3...mp4", self.pieces_note())
        if name:
            for number, piece in enumerate(pieces, start=1):
                self.save(piece["source"], piece["start"], piece["end"], f"{name} {number}", "video",
                          piece["speed"], piece["crop"])

    def ask_join(self):
        pieces = self.checked()
        name = self.ask_name(library.safe_name(pieces[0]["title"], 100) + " mix", ".mp4", self.pieces_note())
        if name:
            self.start_saving(name, lambda report: cutter.join(pieces, name, report))

    # ----- Клавиши -----

    def keyPressEvent(self, event):
        key = MAC_KEYS.get(event.nativeVirtualKey()) if event.nativeVirtualKey() else None
        key = key or QT_KEYS.get(Qt.Key(event.key()) if event.key() in QT_KEYS else None)
        command = bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)     # на Mac это Cmd
        shift = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        if not self.path or not key:
            return super().keyPressEvent(event)
        step = 1 if shift else 1 / self.info["fps"]
        if key == "Return" or (command and key == "S"):
            self.ask_save("video")
        elif command:
            if key == "Z":
                self.undo_cut()
        elif key == "Space":
            self.toggle_play()
        elif key == "I":
            self.mark_start()
        elif key == "O":
            self.mark_end()
        elif key == "S":
            self.cut()
        elif key == "Left":
            self.go_to(self.frame_now() - step)
        elif key == "Right":
            self.go_to(self.frame_now() + step)
        elif key == "K":
            self.pause()
        elif key == "L" and not event.isAutoRepeat():       # ещё раз L: вдвое быстрее
            self.stop_at = None
            self.play(min(max(self.shuttle, 0) * 2 or 1, 4))
        elif key == "J" and not event.isAutoRepeat():
            self.play(max(min(self.shuttle, 0) * 2 or -1, -4))
