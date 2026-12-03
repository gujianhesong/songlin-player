"""细轨道滑条：控件背景透明，中间一条有色细杆 + 圆点手柄。"""

from __future__ import annotations

from PySide6.QtCore import QEvent, Qt, QRect
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QSlider


class ThinTrackSlider(QSlider):
    TRACK_H = 4
    HANDLE_R = 6

    def __init__(self, orientation: Qt.Orientation = Qt.Horizontal, parent=None) -> None:
        super().__init__(orientation, parent)
        self.setAutoFillBackground(False)
        self.setFixedHeight(24)
        self.valueChanged.connect(lambda _: self.update())

    def changeEvent(self, event) -> None:
        if event.type() == QEvent.Type.EnabledChange:
            self.update()
        super().changeEvent(event)

    def _ratio(self) -> float:
        lo, hi = self.minimum(), self.maximum()
        if hi <= lo:
            return 0.0
        return (self.value() - lo) / (hi - lo)

    def paintEvent(self, _event) -> None:
        w, h = self.width(), self.height()
        y = (h - self.TRACK_H) // 2
        ratio = self._ratio()

        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)

        track_bg = QColor("#d4d4d8")
        track_fill = QColor("#3b82f6")
        if not self.isEnabled():
            track_fill.setAlpha(110)

        p.setBrush(track_bg)
        p.drawRoundedRect(QRect(0, y, w, self.TRACK_H), 2, 2)

        fill_w = max(0, int(w * ratio))
        if fill_w > 0:
            p.setBrush(track_fill)
            p.drawRoundedRect(QRect(0, y, fill_w, self.TRACK_H), 2, 2)

        if self.isEnabled() and self.maximum() > self.minimum():
            hx = int(ratio * max(w - self.HANDLE_R * 2, 0) + self.HANDLE_R)
            hy = h // 2
            r = self.HANDLE_R
            p.setBrush(QColor("#ffffff"))
            p.setPen(QColor("#3b82f6") if self.isEnabled() else QColor("#9ca3af"))
            p.drawEllipse(hx - r, hy - r, r * 2, r * 2)
        p.end()