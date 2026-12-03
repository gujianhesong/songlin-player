"""歌曲列表行：左侧标题；有 duration_sec 时右侧显示时长。"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QWidget

from kuwo_client import Track


def format_duration(seconds: int) -> str:
    if seconds <= 0:
        return "--:--"
    m, s = divmod(seconds, 60)
    if m >= 60:
        h, m = divmod(m, 60)
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


class TrackRowWidget(QWidget):
    """setItemWidget 会挡住 QListWidget 的双击，在行内自行处理。"""

    def __init__(
        self,
        track: Track,
        item: QListWidgetItem,
        list_widget: QListWidget,
        on_activate: Callable[[Track], None] | None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._track = track
        self._item = item
        self._list_widget = list_widget
        self._on_activate = on_activate

        flag = " [VIP]" if track.vip else ""
        title_text = f"{track.name} — {track.artist}{flag}"
        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 2, 8, 2)
        title = QLabel(title_text)
        title.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        layout.addWidget(title, stretch=1)
        if track.duration_sec > 0:
            duration = QLabel(format_duration(track.duration_sec))
            duration.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            duration.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            duration.setObjectName("trackDuration")
            duration.setMinimumWidth(52)
            layout.addWidget(duration)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        self._list_widget.setCurrentItem(self._item)
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        self._list_widget.setCurrentItem(self._item)
        if self._on_activate:
            self._on_activate(self._track)
        event.accept()


def add_track_row(
    list_widget: QListWidget,
    track: Track,
    on_activate: Callable[[Track], None] | None = None,
) -> QListWidgetItem:
    item = QListWidgetItem()
    item.setSizeHint(QSize(0, 34))
    item.setData(Qt.UserRole, track.mid)
    item.setData(Qt.UserRole + 1, f"{track.name} — {track.artist}")

    row = TrackRowWidget(track, item, list_widget, on_activate)
    list_widget.addItem(item)
    list_widget.setItemWidget(item, row)
    return item