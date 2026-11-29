"""Общие виджеты: экран для кадров и строка-карточка настроек."""

import os
import subprocess
from pathlib import Path

from PySide6.QtCore import QRect, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget
from qfluentwidgets import BodyLabel, CaptionLabel, CardWidget, IconWidget


class FrameView(QWidget):
    """Чёрный экран, на котором рисуются кадры. Видео с кассеты всегда показывается в 4:3."""

    def __init__(self, placeholder: str = '', parent=None):
        super().__init__(parent)
        self._image: QImage | None = None
        self._placeholder = placeholder
        self.force_aspect: float | None = 4 / 3
        self.setMinimumSize(320, 240)

    def set_image(self, image: QImage | None) -> None:
        self._image = image if image is not None and not image.isNull() else None
        self.update()

    def clear(self) -> None:
        self.set_image(None)

    def set_placeholder(self, text: str) -> None:
        self._placeholder = text
        self.update()

    def _aspect(self) -> float:
        if self.force_aspect:
            return self.force_aspect
        if self._image is None or self._image.height() == 0:
            return 4 / 3
        width, height = self._image.width(), self._image.height()
        if (width, height) in ((720, 576), (720, 480), (704, 576), (704, 480), (704, 564)):
            return 4 / 3  # SD-видео с прямоугольными пикселями (704×564 — после обрезки краёв)
        return width / height

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(0, 0, 0))
        if self._image is None:
            if self._placeholder:
                painter.setPen(QColor(150, 150, 150))
                font = QFont(self.font())
                font.setPointSize(12)
                painter.setFont(font)
                painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self._placeholder)
            return
        aspect = self._aspect()
        width, height = self.width(), self.height()
        if width / max(height, 1) > aspect:
            target_w, target_h = height * aspect, height
        else:
            target_w, target_h = width, width / aspect
        target = QRectF((width - target_w) / 2, (height - target_h) / 2, target_w, target_h)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawImage(target, self._image, QRectF(QRect(0, 0, self._image.width(), self._image.height())))


def setting_card(icon, title: str, description: str, *widgets: QWidget) -> CardWidget:
    card = CardWidget()
    layout = QHBoxLayout(card)
    layout.setContentsMargins(16, 12, 16, 12)
    layout.setSpacing(12)
    icon_widget = IconWidget(icon)
    icon_widget.setFixedSize(20, 20)
    layout.addWidget(icon_widget)
    texts = QVBoxLayout()
    texts.setSpacing(2)
    texts.addWidget(BodyLabel(title))
    caption = CaptionLabel(description)
    caption.setWordWrap(True)
    texts.addWidget(caption)
    card.description_label = caption
    layout.addLayout(texts, 1)
    for widget in widgets:
        layout.addWidget(widget)
    return card


def open_folder(path: str | Path) -> None:
    folder = Path(path)
    folder.mkdir(parents=True, exist_ok=True)
    os.startfile(folder)  # noqa: S606 — только Windows, открываем свою папку в Проводнике


def show_in_explorer(path: str | Path) -> None:
    subprocess.Popen(['explorer', '/select,', str(Path(path))])
