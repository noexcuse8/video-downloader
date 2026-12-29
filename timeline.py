"""Дорожка видео: кадры, два ползунка, линия текущего момента и разрезы.

Главное правило: время и место на экране связаны одним числом scale,
это сколько пикселей занимает одна секунда.
    x = (секунды - offset) * scale + EDGE
    секунды = (x - EDGE) / scale + offset
"""

import bisect
import threading

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, QThread, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

import cutter

EDGE = 18           # пустое место по краям, чтобы ползунок было за что взять
RULER = 24          # высота линейки со временем
TRACK = 64          # высота полосы с кадрами
GRIP = 14           # ширина ползунка
ORANGE = QColor("#ff7a1a")


def stamp(seconds, dots=False):
    """75.5 -> «1:15.50». С dots=True двоеточий нет: так можно назвать файл."""
    hundredths = round(seconds * 100)
    minutes, rest = divmod(hundredths, 6000)
    hours, minutes = divmod(minutes, 60)
    text = f"{hours}:{minutes:02}" if hours else f"{minutes}"
    text += f":{rest // 100:02}.{rest % 100:02}"
    return text.replace(":", ".") if dots else text


class FrameMaker(QThread):
    """Готовит маленькие кадры для дорожки, пока окно живёт своей жизнью."""

    ready = Signal(float, QImage)

    def __init__(self):
        super().__init__()
        self.source, self.exact = None, False
        self.wanted = []                    # какие секунды сейчас видны на экране
        self.bell = threading.Condition()   # звонок: «есть новая работа»
        self.stopped = False

    def ask(self, source, exact, times):
        with self.bell:
            self.source, self.exact, self.wanted = source, exact, list(times)
            self.bell.notify()

    def stop(self):
        with self.bell:
            self.stopped = True
            self.bell.notify()

    def run(self):
        while True:
            with self.bell:
                while not self.wanted and not self.stopped:
                    self.bell.wait()
                if self.stopped:
                    return
                moment, source, exact = self.wanted.pop(0), self.source, self.exact
            data = cutter.frame_at(source, moment, TRACK * 2, exact)
            image = QImage.fromData(data) if data else QImage()
            if not image.isNull():
                self.ready.emit(moment, image)


class Timeline(QWidget):
    moved = Signal(float)           # человек передвинул текущий момент
    selected = Signal(float, float, float)  # новые начало и конец, и какой кадр показать
    view_changed = Signal()         # поменялся масштаб или прокрутка

    def __init__(self):
        super().__init__()
        self.setFixedHeight(RULER + TRACK + 4)
        self.setMouseTracking(True)
        self.maker = FrameMaker()
        self.maker.ready.connect(self.keep_frame)
        self.maker.start()
        self.clear()

    def clear(self):
        self.duration, self.fps, self.ratio = 0, 25, 16 / 9
        self.start = self.end = self.now = 0
        self.cuts = []              # где человек разрезал дорожку, в секундах
        self.zoom, self.offset = 1, 0
        self.frames, self.times = {}, []    # готовые кадры: секунда -> картинка
        self.fresh = set()          # какие кадры уже просили у нынешнего файла
        self.source, self.exact = None, False
        self.held = None            # что держит мышка: "start", "end" или "now"
        self.maker.ask(None, False, [])
        self.update()

    def open(self, source, info):
        self.clear()
        self.source, self.duration, self.fps = source, info["duration"], info["fps"]
        self.ratio = info["width"] / info["height"]
        self.end = self.duration
        self.view_moved()

    def use_file(self, source):
        """Появилась лёгкая копия: дальше брать точные кадры из неё."""
        self.source, self.exact = source, True
        self.fresh = set()
        self.ask_frames()

    # ----- Пиксели и секунды -----

    @property
    def scale(self):
        fit = (self.width() - 2 * EDGE) / (self.duration or 1)     # всё видео влезает целиком
        return max(fit, 0.0001) * self.zoom

    def visible(self):
        """Сколько секунд помещается на экране."""
        return (self.width() - 2 * EDGE) / self.scale

    def x_of(self, seconds):
        return (seconds - self.offset) * self.scale + EDGE

    def seconds_at(self, x):
        return max(0, min((x - EDGE) / self.scale + self.offset, self.duration))

    def snap(self, seconds):
        """Подвинуть к ближайшему кадру: между кадрами резать нечего."""
        return min(round(seconds * self.fps) / self.fps, self.duration)

    # ----- Масштаб -----

    def set_zoom(self, zoom, x=None):
        """Приблизить так, чтобы место под мышкой (или текущий момент) не уехало."""
        if not self.duration:
            return
        if x is None:
            x = self.x_of(self.now)
            x = x if EDGE <= x <= self.width() - EDGE else self.width() / 2
        moment = self.seconds_at(x)
        fit = (self.width() - 2 * EDGE) / self.duration
        self.zoom = max(1, min(zoom, max(1, self.fps * 24 / fit)))  # предел: кадр в 24 пикселя
        self.offset = moment - (x - EDGE) / self.scale
        self.view_moved()

    def set_offset(self, offset):
        self.offset = offset
        self.view_moved()

    def view_moved(self):
        self.offset = max(0, min(self.offset, self.duration - self.visible()))
        self.ask_frames()
        self.view_changed.emit()
        self.update()

    def wheelEvent(self, event):
        steps = event.angleDelta()
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:     # на Mac это Cmd
            self.set_zoom(self.zoom * 1.0015 ** (steps.y() or steps.x()), event.position().x())
        else:
            pixels = event.pixelDelta() if not event.pixelDelta().isNull() else steps / 2
            shift = pixels.x() if abs(pixels.x()) > abs(pixels.y()) else pixels.y()
            self.set_offset(self.offset - shift / self.scale)
        event.accept()

    def event(self, event):
        if event.type() == QEvent.Type.NativeGesture:       # щипок двумя пальцами
            if event.gestureType() == Qt.NativeGestureType.ZoomNativeGesture:
                self.set_zoom(self.zoom * (1 + event.value()), event.position().x())
                return True
        return super().event(event)

    def resizeEvent(self, event):
        self.view_moved()

    # ----- Кадры -----

    def slots(self):
        """Поделить видимую часть на клетки: по одному кадру в клетке."""
        if not self.duration:
            return []
        step = max(TRACK * self.ratio, 24) / self.scale     # сколько секунд в клетке
        number = int(self.offset / step)
        result = []
        while number * step < min(self.offset + self.visible() + step, self.duration):
            result.append((number * step, step))
            number += 1
        return result

    def ask_frames(self):
        if not self.source:
            return
        moments = [round(self.snap(begin), 3) for begin, _ in self.slots()]
        self.maker.ask(self.source, self.exact, [m for m in moments if m not in self.fresh])

    def keep_frame(self, moment, image):
        if self.source:
            if moment not in self.frames:
                bisect.insort(self.times, moment)
            self.frames[moment] = image
            self.fresh.add(moment)
            self.update()

    def nearest_frame(self, moment):
        """Нужный кадр ещё не готов? Показать пока самый близкий."""
        place = bisect.bisect_left(self.times, moment)
        near = self.times[max(0, place - 1):place + 1]
        return self.frames[min(near, key=lambda t: abs(t - moment))] if near else None

    # ----- Рисование -----

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        if not self.duration:
            return
        left, right = self.x_of(0), self.x_of(self.duration)
        painter.setClipRect(QRectF(max(0, left - GRIP), 0, min(self.width(), right + GRIP) - max(0, left - GRIP), self.height()))
        self.paint_ruler(painter)

        painter.fillRect(QRectF(left, RULER, right - left, TRACK), QColor("#1a202c"))
        painter.save()
        painter.setClipRect(QRectF(left, RULER, right - left, TRACK), Qt.ClipOperation.IntersectClip)
        for begin, step in self.slots():
            image = self.nearest_frame(self.snap(begin))
            if image:
                wide = TRACK * image.width() / image.height()
                painter.drawImage(QRectF(self.x_of(begin), RULER, max(wide, step * self.scale), TRACK), image)
        painter.restore()

        # Всё, что не выбрано, затемнить
        a, b = self.x_of(self.start), self.x_of(self.end)
        shade = QColor(8, 10, 16, 185)
        painter.fillRect(QRectF(left, RULER, a - left, TRACK), shade)
        painter.fillRect(QRectF(b, RULER, right - b, TRACK), shade)

        for cut in self.cuts:       # разрезы
            painter.fillRect(QRectF(self.x_of(cut) - 2, RULER, 4, TRACK), QColor("#0d1017"))
            painter.setPen(QPen(QColor("#f2f3f7"), 1, Qt.PenStyle.DashLine))
            painter.drawLine(QPointF(self.x_of(cut), RULER), QPointF(self.x_of(cut), RULER + TRACK))

        painter.setPen(QPen(ORANGE, 3))         # рамка и два ползунка
        painter.drawLine(QPointF(a, RULER + 1), QPointF(b, RULER + 1))
        painter.drawLine(QPointF(a, RULER + TRACK - 1), QPointF(b, RULER + TRACK - 1))
        for x in (a - GRIP, b):
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(ORANGE)
            painter.drawRoundedRect(QRectF(x, RULER, GRIP, TRACK), 4, 4)
            painter.setPen(QPen(QColor("#3a1a05"), 2))
            middle = RULER + TRACK / 2
            painter.drawLine(QPointF(x + GRIP / 2, middle - 10), QPointF(x + GRIP / 2, middle + 10))

        x = self.x_of(self.now)                 # текущий момент
        painter.setPen(QPen(QColor("white"), 2))
        painter.drawLine(QPointF(x, RULER - 6), QPointF(x, RULER + TRACK + 3))
        painter.setBrush(QColor("white"))
        painter.drawPolygon(QPolygonF([QPointF(x - 5, RULER - 12), QPointF(x + 5, RULER - 12), QPointF(x, RULER - 4)]))

    def paint_ruler(self, painter):
        """Подписи времени: выбрать такой шаг, чтобы они не слипались."""
        steps = (0.1, 0.2, 0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600)
        step = next((s for s in steps if s * self.scale >= 80), 3600)
        font = painter.font()
        font.setPixelSize(11)
        painter.setFont(font)
        painter.setPen(QColor("#9aa1b2"))
        number = int(self.offset / step)
        while number * step <= min(self.offset + self.visible(), self.duration):
            x = self.x_of(number * step)
            text = stamp(number * step)
            painter.drawText(QPointF(x + 3, 11), text if step < 1 else text[:-3])
            painter.drawLine(QPointF(x, 3), QPointF(x, 12))
            number += 1

    # ----- Мышка -----

    def what_is_at(self, x, y):
        a, b = self.x_of(self.start), self.x_of(self.end)
        if y >= RULER - 2:
            if a - GRIP - 3 <= x <= a + 3:
                return "start"
            if b - 3 <= x <= b + GRIP + 3:
                return "end"
        return "now"

    def mousePressEvent(self, event):
        if not self.duration or event.button() != Qt.MouseButton.LeftButton:
            return
        x, y = event.position().x(), event.position().y()
        self.held = self.what_is_at(x, y)
        if self.held == "now":
            moment = self.seconds_at(x)
            if self.cuts and y >= RULER:        # щёлкнули по куску: выбрать его целиком
                borders = [0, *self.cuts, self.duration]
                place = bisect.bisect_right(borders, moment, hi=len(borders) - 1)
                self.selected.emit(borders[place - 1], borders[place], moment)
            else:
                self.moved.emit(moment)

    def mouseMoveEvent(self, event):
        x, y = event.position().x(), event.position().y()
        if not self.held:
            near = self.duration and self.what_is_at(x, y) != "now"
            self.setCursor(Qt.CursorShape.SizeHorCursor if near else Qt.CursorShape.ArrowCursor)
            return
        moment, frame = self.snap(self.seconds_at(x)), 1 / self.fps
        if self.held == "start":
            start = max(0, min(moment, self.end - frame))
            self.selected.emit(start, self.end, start)
        elif self.held == "end":
            end = max(moment, self.start + frame)
            self.selected.emit(self.start, min(end, self.duration), end - frame)    # последний кадр фрагмента
        else:
            self.moved.emit(moment)

    def mouseReleaseEvent(self, event):
        self.held = None
