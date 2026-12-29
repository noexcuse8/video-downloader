"""Заставка: логотип Horev Studio на живом цветном фоне. Видна 2 секунды."""

import math
from pathlib import Path

from PySide6.QtCore import QElapsedTimer, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QImage, QLinearGradient, QPainter, QPainterPath, QRadialGradient
from PySide6.QtWidgets import QWidget

from widgets import label

HERE = Path(__file__).parent
SECONDS = 2.0               # сколько видна заставка

# Цветные пятна: цвет, размер, где стоит (0 слева и сверху, 1 справа и снизу), как быстро плавает
SPOTS = [
    ("#ff0000", 0.55, 0.10, 0.15, 1.7),
    ("#ff7a00", 0.50, 0.90, 0.10, 2.1),
    ("#ff2d87", 0.55, 0.95, 0.85, 1.5),
    ("#ffb300", 0.40, 0.45, 1.00, 2.4),
    ("#ff0048", 0.50, 0.05, 0.90, 1.9),
]


def color_picture(width, height, moment):
    """Нарисовать цветные пятна для момента времени (в секундах).

    Каждое пятно ходит по кругу: синус и косинус дают числа, которые плавно качаются от -1 до 1.
    """
    picture = QImage(width, height, QImage.Format.Format_RGB32)
    base = QLinearGradient(0, 0, width, height)
    base.setColorAt(0, QColor("#ff1a1a"))
    base.setColorAt(0.5, QColor("#ff5a1f"))
    base.setColorAt(1, QColor("#ff2d78"))
    painter = QPainter(picture)
    painter.fillRect(picture.rect(), base)
    for number, (color, size, x, y, speed) in enumerate(SPOTS):
        angle = moment * speed + number * 1.3
        center = QPointF((x + 0.16 * math.cos(angle)) * width, (y + 0.16 * math.sin(angle)) * height)
        spot = QRadialGradient(center, size * width)
        solid, clear = QColor(color), QColor(color)
        clear.setAlpha(0)
        spot.setColorAt(0, solid)
        spot.setColorAt(1, clear)
        painter.fillRect(picture.rect(), spot)
    painter.end()
    return picture


def less_motion():
    """Включено ли в настройках Mac «Уменьшить движение»."""
    hints = QGuiApplication.styleHints()        # по шагам: одной строкой PySide падает
    wishes = hints.accessibility()
    return wishes.motionPreference() == Qt.MotionPreference.ReducedMotion


class Splash(QWidget):
    """Окошко с логотипом. Оно всегда на итальянском."""

    def __init__(self, still=None):
        super().__init__(None, Qt.WindowType.SplashScreen | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)      # для круглых углов
        self.setFixedSize(620, 560)
        self.still = less_motion() if still is None else still
        self.moment = 0.0           # сколько секунд прошло

        # Логотип уменьшаем один раз и сразу с запасом точек для экрана Retina
        ratio = self.devicePixelRatioF()
        self.logo = QImage(str(HERE / "logo.png")).scaledToWidth(
            int(340 * ratio), Qt.TransformationMode.SmoothTransformation)

        site = label("www.horev.it", "splashLink", translate=False)
        mail = label("Per il tuo software su misura scrivi a info@horev.it", "splashText", translate=False)
        for text, top in ((site, 398), (mail, 428)):
            text.setParent(self)
            text.setAlignment(Qt.AlignmentFlag.AlignCenter)
            text.setGeometry(0, top, self.width(), 26)

        self.clock = QElapsedTimer()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)

    def showEvent(self, event):
        self.clock.start()
        self.timer.start(16)        # около 60 кадров в секунду

    def hideEvent(self, event):
        self.timer.stop()

    def tick(self):
        self.moment = self.clock.elapsed() / 1000
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        place = QRectF(self.rect())
        corners = QPainterPath()
        corners.addRoundedRect(place, 28, 28)
        painter.setClipPath(corners)

        # Пятна мягкие, поэтому рисуем их маленькими и растягиваем: так в 100 раз меньше работы
        painter.drawImage(place, color_picture(62, 56, 0 if self.still else self.moment))

        # Светлая середина под логотип: в центре белая, к краям прозрачная
        painter.save()
        painter.translate(310, 236)
        painter.scale(1, 0.94)
        light = QRadialGradient(0, 0, 330)
        light.setColorAt(0, QColor(255, 255, 255, 255))
        light.setColorAt(0.74, QColor(255, 255, 255, 250))
        light.setColorAt(1, QColor(255, 255, 255, 0))
        painter.fillRect(QRectF(-310, -300, 620, 700), light)
        painter.restore()

        shown = 1 if self.still else min(self.moment / 0.5, 1)      # от 0 до 1 за полсекунды
        shown = 1 - (1 - shown) ** 3                                # быстро в начале, мягко в конце
        painter.setOpacity(shown)
        painter.drawImage(QRectF(140, 44 + 14 * (1 - shown), 340, 340), self.logo)
        painter.setOpacity(1)

        # Полоса загрузки
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 90))
        painter.drawRoundedRect(QRectF(170, 512, 280, 5), 2.5, 2.5)
        painter.setBrush(QColor("white"))
        painter.drawRoundedRect(QRectF(170, 512, max(5, 280 * min(self.moment / SECONDS, 1)), 5), 2.5, 2.5)
