"""FM 广播列表行（与歌曲列表 track_list_ui 同款布局）。"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QSizePolicy,
    QWidget,
)

from fm_source import FmStation


class FmRowWidget(QWidget):
    """setItemWidget 时由行内处理双击，与 TrackRowWidget 一致。"""

    def __init__(
        self,
        station: FmStation,
        item: QListWidgetItem,
        list_widget: QListWidget,
        on_activate: Callable[[FmStation], None] | None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._station = station
        self._item = item
        self._list_widget = list_widget
        self._on_activate = on_activate
        self.setMinimumHeight(34)
        self.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )

        region = station.state.strip() if station.state else ""
        if region:
            title_text = f"{station.name} — {region}"
        else:
            title_text = station.name

        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 2, 8, 2)
        title = QLabel(title_text)
        title.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        layout.addWidget(title, stretch=1)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        self._list_widget.setCurrentItem(self._item)
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        self._list_widget.setCurrentItem(self._item)
        if self._on_activate:
            self._on_activate(self._station)
        event.accept()

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(0, 34)


def add_fm_row(
    list_widget: QListWidget,
    station: FmStation,
    on_activate: Callable[[FmStation], None] | None = None,
) -> QListWidgetItem:
    item = QListWidgetItem()
    item.setSizeHint(QSize(0, 34))
    item.setData(Qt.ItemDataRole.UserRole, station.url)
    item.setData(Qt.ItemDataRole.UserRole + 1, station.name)
    item.setToolTip(station.url)

    row = FmRowWidget(station, item, list_widget, on_activate)
    list_widget.addItem(item)
    list_widget.setItemWidget(item, row)
    return item