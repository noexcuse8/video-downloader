"""Рисует красную иконку и фон установщика. Запускается сам из build_mac.sh."""

import shutil
import subprocess
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor, QColorSpace, QFont, QGuiApplication, QImage, QLinearGradient, QPainter, QPainterPath, QPen,
)

from splash import color_picture

HERE = Path(__file__).parent
OUT = HERE / "build" / "art"
RED = "#ff0000"

# Окно установщика. Эти же числа читает dmg_settings.py
WIDTH, HEIGHT = 720, 480
SPARE = 40          # запас белого снизу: высота заголовка окна на разных macOS разная
APP, FOLDER = (180, 210), (540, 210)        # середины значков


def make_icon():
    """Красный скруглённый квадрат: 824 точки внутри 1024, как у всех иконок на Mac."""
    icon = QImage(1024, 1024, QImage.Format.Format_ARGB32)
    icon.fill(Qt.GlobalColor.transparent)
    icon.setColorSpace(QColorSpace(QColorSpace.NamedColorSpace.SRgb))
    painter = QPainter(icon)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(RED))
    painter.drawRoundedRect(QRectF(100, 100, 824, 824), 185, 185)
    painter.end()
    icon.save(str(HERE / "icon.png"))

    # В одном файле .icns лежат все размеры: от 16 до 1024 точек
    folder = OUT / "icon.iconset"
    folder.mkdir()
    for size in (16, 32, 128, 256, 512):
        for name, pixels in ((f"icon_{size}x{size}.png", size), (f"icon_{size}x{size}@2x.png", size * 2)):
            icon.scaled(pixels, pixels, Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation).save(str(folder / name))
    subprocess.run(["iconutil", "-c", "icns", folder, "-o", HERE / "icon.icns"], check=True)


def wave(painter, top, height, color):
    """Волна через всё окно: поднимается к правому краю, туда, где папка."""
    path = QPainterPath(QPointF(-10, top))
    path.cubicTo(WIDTH * 0.3, top - height, WIDTH * 0.45, top + height, WIDTH * 0.7, top)
    path.cubicTo(WIDTH * 0.85, top - height * 0.7, WIDTH * 0.95, top - height, WIDTH + 10, top - height * 1.3)
    path.lineTo(WIDTH + 10, HEIGHT + SPARE)
    path.lineTo(-10, HEIGHT + SPARE)
    painter.fillPath(path, color)


def make_background(scale, name):
    """Фон окна. scale=1 для обычного экрана, scale=2 для Retina."""
    picture = QImage(WIDTH * scale, (HEIGHT + SPARE) * scale, QImage.Format.Format_RGB32)
    picture.setColorSpace(QColorSpace(QColorSpace.NamedColorSpace.SRgb))
    painter = QPainter(picture)
    painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
    painter.scale(scale, scale)
    painter.drawImage(QRectF(0, 0, WIDTH, HEIGHT + SPARE), color_picture(144, 92, 1.0))

    # Ленты летят слева направо: к папке они ярче
    for number in range(9):
        y = 70 + number * 34
        path = QPainterPath(QPointF(-20, y + 60))
        path.cubicTo(WIDTH * 0.3, y - 60, WIDTH * 0.5, y + 110, WIDTH + 20, y - 40)
        glow = QLinearGradient(0, 0, WIDTH, 0)
        glow.setColorAt(0, QColor(255, 255, 255, 0))
        glow.setColorAt(1, QColor(255, 255, 255, 80 if number % 2 else 40))
        painter.strokePath(path, QPen(glow, 2 + number % 3 * 5))

    wave(painter, 400, 36, QColor(255, 255, 255, 70))
    wave(painter, 418, 30, QColor(255, 255, 255, 120))
    wave(painter, 436, 24, QColor("white"))

    # Под значками белые карточки. Низ у них красный средней яркости:
    # на нём видно и чёрную, и белую подпись, а какую выберет Finder, мы не знаем
    for x, y in (APP, FOLDER):
        card = QRectF(x - 92, y - 88, 184, 190)
        painter.setPen(Qt.PenStyle.NoPen)
        for grow in range(12, 0, -2):       # мягкая тень
            painter.setBrush(QColor(120, 0, 30, 10))
            painter.drawRoundedRect(card.adjusted(-grow, -grow + 6, grow, grow + 6), 28 + grow, 28 + grow)
        shape = QPainterPath()
        shape.addRoundedRect(card, 28, 28)
        painter.fillPath(shape, QColor("white"))
        painter.save()
        painter.setClipPath(shape)
        painter.fillRect(QRectF(card.left(), y + 60, card.width(), 60), QColor("#e4002b"))
        painter.restore()

    # Стрелка из трёх уголков, каждый следующий ярче
    for number, strength in enumerate((110, 180, 255)):
        x = WIDTH / 2 - 34 + number * 26
        corner = QPainterPath(QPointF(x, APP[1] - 30))
        corner.lineTo(x + 26, APP[1])
        corner.lineTo(x, APP[1] + 30)
        painter.strokePath(corner, QPen(QColor(255, 255, 255, strength), 11, Qt.PenStyle.SolidLine,
                                        Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))

    font = QFont(".AppleSystemUIFont")
    font.setPixelSize(24)
    font.setWeight(QFont.Weight.Bold)
    painter.setFont(font)
    painter.setPen(QColor("white"))
    painter.drawText(QRectF(0, 34, WIDTH, 40), Qt.AlignmentFlag.AlignCenter,
                     "Trascina l'app nella cartella Applicazioni")
    # Логотип чёрный с красным, поэтому кладём его на белый круг
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("white"))
    painter.drawEllipse(QPointF(WIDTH / 2, 404), 66, 66)
    logo = QImage(str(HERE / "logo.png")).scaledToWidth(96 * scale, Qt.TransformationMode.SmoothTransformation)
    painter.drawImage(QRectF(WIDTH / 2 - 48, 354, 96, 96), logo)
    painter.end()
    picture.save(str(OUT / name))


if __name__ == "__main__":
    app = QGuiApplication([])
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True)
    make_icon()
    make_background(1, "background.png")
    make_background(2, "background@2x.png")
    # Обычная и двойная картинка в одном файле: Mac сам возьмёт нужную
    subprocess.run(["tiffutil", "-cathidpicheck", OUT / "background.png", OUT / "background@2x.png",
                    "-out", OUT / "background.tiff"], check=True, capture_output=True)
