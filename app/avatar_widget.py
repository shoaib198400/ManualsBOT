from __future__ import annotations

import math
from pathlib import Path

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QWidget


class AvatarWidget(QWidget):
    def __init__(self, image_path: Path, parent: QWidget | None = None):
        super().__init__(parent)
        self.setMinimumSize(260, 260)

        self._pixmap = QPixmap(str(image_path)) if image_path.exists() else QPixmap()
        self._phase = 0.0
        self._state = "idle"

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(40)

    def set_state(self, state: str) -> None:
        self._state = state

    def _tick(self) -> None:
        speed = {
            "idle": 0.04,
            "typing": 0.12,
            "thinking": 0.16,
            "speaking": 0.2,
        }.get(self._state, 0.04)
        self._phase += speed
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        center_x = self.width() / 2
        center_y = self.height() / 2

        pulse = 1.0
        glow_strength = 30
        if self._state == "idle":
            pulse = 1.0 + 0.015 * math.sin(self._phase)
            glow_strength = 35
        elif self._state == "typing":
            pulse = 1.0 + 0.03 * math.sin(self._phase * 2.2)
            glow_strength = 55
        elif self._state == "thinking":
            pulse = 1.0 + 0.04 * math.sin(self._phase * 2.8)
            glow_strength = 70
        elif self._state == "speaking":
            pulse = 1.0 + 0.05 * math.sin(self._phase * 3.2)
            glow_strength = 85

        glow_color = QColor(70, 180, 255, glow_strength)
        painter.setBrush(glow_color)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(int(center_x - 105), int(center_y - 105), 210, 210)

        if self._pixmap.isNull():
            painter.setPen(QPen(QColor("#dce6f2"), 2))
            painter.setBrush(QColor("#1f2a36"))
            painter.drawRoundedRect(40, 40, self.width() - 80, self.height() - 80, 18, 18)
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "🤖")
            return

        target_w = self._pixmap.width() * pulse
        target_h = self._pixmap.height() * pulse
        ratio = min((self.width() - 24) / target_w, (self.height() - 24) / target_h)

        draw_w = int(target_w * ratio)
        draw_h = int(target_h * ratio)
        x = int(center_x - draw_w / 2)
        y = int(center_y - draw_h / 2)

        painter.drawPixmap(x, y, draw_w, draw_h, self._pixmap)

        blink_value = abs(math.sin(self._phase * 0.55))
        if blink_value < 0.1:
            eye_y = y + int(draw_h * 0.32)
            eye_left = x + int(draw_w * 0.34)
            eye_right = x + int(draw_w * 0.62)
            painter.setPen(QPen(QColor(15, 25, 35, 190), 4))
            painter.drawLine(eye_left, eye_y, eye_left + 18, eye_y)
            painter.drawLine(eye_right, eye_y, eye_right + 18, eye_y)
