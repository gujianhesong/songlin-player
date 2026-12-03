"""播放栏图标按钮。"""

from __future__ import annotations

from PySide6.QtCore import QSize
from PySide6.QtWidgets import QApplication, QPushButton, QStyle


def icon_button(
    standard_icon: QStyle.StandardPixmap,
    tooltip: str,
    *,
    size: int = 36,
    icon_px: int = 22,
) -> QPushButton:
    btn = QPushButton()
    btn.setProperty("iconButton", True)
    style = QApplication.style()
    btn.setIcon(style.standardIcon(standard_icon))
    btn.setIconSize(QSize(icon_px, icon_px))
    btn.setFixedSize(size, size)
    btn.setToolTip(tooltip)
    return btn