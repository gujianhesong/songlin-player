"""收藏列表行：标题 + 来源标签 + 时长。"""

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

from favorites_store import FavoriteTrack, SOURCE_LABELS
from track_list_ui import format_duration


class FavoriteRowWidget(QWidget):
    def __init__(
        self,
        track: FavoriteTrack,
        item: QListWidgetItem,
        list_widget: QListWidget,
        on_activate: Callable[[FavoriteTrack], None] | None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._track = track
        self._item = item
        self._list_widget = list_widget
        self._on_activate = on_activate
        self.setMinimumHeight(34)
        self.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )

        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 2, 8, 2)
        title_text = f"{track.name} — {track.artist}"
        title = QLabel(title_text)
        title.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        layout.addWidget(title, stretch=1)

        src = QLabel(SOURCE_LABELS.get(track.source, track.source))
        src.setObjectName("trackSourceTag")
        src.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        src.setAlignment(Qt.AlignCenter)
        layout.addWidget(src)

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

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(0, 34)


def add_favorite_row(
    list_widget: QListWidget,
    track: FavoriteTrack,
    on_activate: Callable[[FavoriteTrack], None] | None = None,
) -> QListWidgetItem:
    item = QListWidgetItem()
    item.setSizeHint(QSize(0, 34))
    item.setData(Qt.UserRole, track.mid)
    item.setData(Qt.UserRole + 1, f"{track.name} — {track.artist}")
    item.setData(Qt.UserRole + 2, track.source)

    row = FavoriteRowWidget(track, item, list_widget, on_activate)
    list_widget.addItem(item)
    list_widget.setItemWidget(item, row)
    return item