"""播放模式选择（按钮 + 菜单，避免 ComboBox 下拉样式问题）。"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QActionGroup
from PySide6.QtWidgets import (
    QHBoxLayout,
    QMenu,
    QSizePolicy,
    QToolButton,
    QWidget,
)

from playback_modes import MODE_LABELS, SEQUENTIAL


class PlayModeSelector(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._key = SEQUENTIAL

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self._btn = QToolButton()
        self._btn.setObjectName("playModeBtn")
        self._btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self._btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self._btn.setToolTip("当前列表播放模式（各音乐 Tab 与「我的收藏」）")
        self._btn.setFixedHeight(34)
        self._btn.setSizePolicy(
            QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed
        )
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

        self._menu = QMenu(self)
        self._menu.setObjectName("playModeMenu")
        self._group = QActionGroup(self)
        self._group.setExclusive(True)
        for key, label in MODE_LABELS:
            act = self._menu.addAction(label)
            act.setData(key)
            act.setCheckable(True)
            self._group.addAction(act)
            if key == SEQUENTIAL:
                act.setChecked(True)
        self._btn.setMenu(self._menu)
        self._menu.triggered.connect(self._on_selected)
        self._menu.aboutToShow.connect(self._sync_menu_width)

        layout.addWidget(self._btn)
        self._apply_label(SEQUENTIAL)
        self._resize_button()

    def _label_for(self, key: str) -> str:
        for k, label in MODE_LABELS:
            if k == key:
                return label
        return MODE_LABELS[0][1]

    def _apply_label(self, key: str) -> None:
        self._btn.setText(self._label_for(key))
        self._resize_button()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._resize_button()

    def _resize_button(self) -> None:
        saved = self._btn.text()
        longest = max(MODE_LABELS, key=lambda item: len(item[1]))[1]
        self._btn.setText(longest)
        width = self._btn.sizeHint().width() + 12
        self._btn.setText(saved)
        self._btn.setFixedWidth(width)
        self.setFixedWidth(width)

    def _sync_menu_width(self) -> None:
        self._menu.setFixedWidth(self._btn.width())

    def _on_selected(self, action) -> None:
        key = action.data()
        if not key:
            return
        self._key = str(key)
        action.setChecked(True)
        self._apply_label(self._key)

    def current_key(self) -> str:
        return self._key