"""我的收藏 Tab。"""

from __future__ import annotations

from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from favorite_list_ui import add_favorite_row
from favorites_store import FavoriteTrack, FavoritesStore, SOURCE_LABELS
from lyrics_panel import LyricsPanel


class FavoritesTab(QWidget):
    play_track = Signal(str, str, str)
    status_message = Signal(str)

    def __init__(self, store: FavoritesStore, parent=None) -> None:
        super().__init__(parent)
        self.store = store
        self._all: list[FavoriteTrack] = []
        self._visible: list[FavoriteTrack] = []

        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        self.filter_input = QLineEdit()
        self.filter_input.setPlaceholderText("筛选收藏（歌名 / 歌手 / 来源）")
        self.filter_input.textChanged.connect(self._apply_filter)
        self.remove_btn = QPushButton("取消收藏")
        self.remove_btn.setToolTip("移除当前选中项")
        self.remove_btn.clicked.connect(self._remove_selected)
        top.addWidget(self.filter_input, stretch=1)
        top.addWidget(self.remove_btn)
        layout.addLayout(top)

        self.lyrics_panel = LyricsPanel()
        self.hint = QLabel("")
        self.hint.setObjectName("hintLabel")
        self.hint.setMinimumHeight(self.lyrics_panel.header.sizeHint().height())

        head_row = QHBoxLayout()
        head_row.setSpacing(12)
        head_row.addWidget(self.hint, 3)
        head_row.addWidget(self.lyrics_panel.header, 2, Qt.AlignmentFlag.AlignVCenter)
        layout.addLayout(head_row)

        self.list_widget = QListWidget()
        self.list_widget.setSpacing(0)
        self.list_widget.itemDoubleClicked.connect(self._on_play_item)
        self.list_widget.viewport().installEventFilter(self)
        self.list_widget.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list_widget.customContextMenuRequested.connect(self._context_menu)

        content_row = QHBoxLayout()
        content_row.setSpacing(12)
        content_row.addWidget(self.list_widget, 3)
        content_row.addWidget(self.lyrics_panel, 2)
        layout.addLayout(content_row, stretch=1)

        self.reload_from_store()

    def reload_from_store(self) -> None:
        self._all = self.store.all_items()
        self._apply_filter()

    def set_lyrics(self, text: str) -> None:
        self.lyrics_panel.set_lrc(text)

    def set_lyrics_loading(self) -> None:
        self.lyrics_panel.set_loading()

    def update_lyrics_position(self, ms: int) -> None:
        self.lyrics_panel.set_playback_position(ms)

    def clear_lyrics_playback(self) -> None:
        self.lyrics_panel.clear_playback()

    def playlist_entries(self) -> list[tuple[str, str]]:
        return [(t.mid, f"{t.name} — {t.artist}") for t in self._visible]

    def index_of_playing(self, source: str, mid: str) -> int:
        for i, t in enumerate(self._visible):
            if t.source == source and t.mid == mid:
                return i
        return -1

    def highlight(self, source: str, mid: str) -> None:
        for i in range(self.list_widget.count()):
            item = self.list_widget.item(i)
            if not item:
                continue
            if item.data(Qt.UserRole) == mid and item.data(Qt.UserRole + 2) == source:
                self.list_widget.setCurrentItem(item)
                self.list_widget.scrollToItem(item)
                break

    def request_play(self, mid: str, title: str) -> None:
        for t in self._visible:
            if t.mid == mid and f"{t.name} — {t.artist}" == title:
                self.set_lyrics_loading()
                self.play_track.emit(t.source, t.mid, title)
                return

    def eventFilter(self, watched, event) -> bool:
        if (
            watched is self.list_widget.viewport()
            and event.type() == QEvent.Type.MouseButtonDblClick
        ):
            pos = (
                event.position().toPoint()
                if hasattr(event, "position")
                else event.pos()
            )
            item = self.list_widget.itemAt(pos)
            if item is not None:
                self._on_play_item(item)
                return True
        return super().eventFilter(watched, event)

    def _apply_filter(self) -> None:
        q = self.filter_input.text().strip().lower()
        if not q:
            self._visible = list(self._all)
        else:
            self._visible = []
            for t in self._all:
                hay = " ".join(
                    (
                        t.name,
                        t.artist,
                        t.album,
                        SOURCE_LABELS.get(t.source, t.source),
                        t.source,
                    )
                ).lower()
                if q in hay:
                    self._visible.append(t)
        self.list_widget.clear()
        for t in self._visible:
            add_favorite_row(self.list_widget, t, self._activate_track)
        if not self._all:
            self.hint.setText("还没有收藏 — 播放时点下方「☆ 收藏」")
        elif not self._visible:
            self.hint.setText("没有匹配的收藏")
        else:
            shown = len(self._visible)
            total = len(self._all)
            extra = f"（共 {total} 首）" if shown != total else f"共 {total} 首"
            self.hint.setText(f"双击播放 · 已显示 {shown} 首{extra}")

    def _activate_track(self, track: FavoriteTrack) -> None:
        title = f"{track.name} — {track.artist}"
        self.set_lyrics_loading()
        self.play_track.emit(
            str(track.source), str(track.mid), title
        )

    def _on_play_item(self, item: QListWidgetItem) -> None:
        if not item:
            return
        source = str(item.data(Qt.ItemDataRole.UserRole + 2) or "").strip()
        mid = str(item.data(Qt.ItemDataRole.UserRole) or "").strip()
        title = str(item.data(Qt.ItemDataRole.UserRole + 1) or "").strip()
        if not source or not mid:
            self.status_message.emit("无法播放：收藏数据不完整")
            return
        if not title:
            title = mid
        self.set_lyrics_loading()
        self.play_track.emit(source, mid, title)

    def _context_menu(self, pos) -> None:
        item = self.list_widget.itemAt(pos)
        if not item:
            return
        menu = QMenu(self)
        act = menu.addAction("取消收藏")
        if menu.exec(self.list_widget.mapToGlobal(pos)) != act:
            return
        self._remove_item(item)

    def _remove_selected(self) -> None:
        item = self.list_widget.currentItem()
        if not item:
            self.status_message.emit("请先选中要移除的收藏")
            return
        self._remove_item(item)

    def _remove_item(self, item: QListWidgetItem) -> None:
        source = item.data(Qt.UserRole + 2)
        mid = item.data(Qt.UserRole)
        if not source or not mid:
            return
        if self.store.remove(source, mid):
            self.status_message.emit("已取消收藏")
            self.reload_from_store()
        else:
            self.status_message.emit("移除失败")