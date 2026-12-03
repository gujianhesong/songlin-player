"""FM 广播 Tab（Radio Browser 热门电台）。"""

from __future__ import annotations

from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtWidgets import (
    QLabel,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)

from fm_list_ui import add_fm_row
from fm_source import FmRadioClient, FmSearchPage, FmStation

PAGE_SIZE = 40


class FmTab(QWidget):
    play_live = Signal(str, str)
    status_message = Signal(str)

    def __init__(self, client: FmRadioClient, parent=None) -> None:
        super().__init__(parent)
        self.client = client
        self._Worker = None
        self._workers: list = []
        self._stations: list[FmStation] = []
        self._offset = 0
        self._has_more = False
        self._busy = False
        self._urls: set[str] = set()

        layout = QVBoxLayout(self)
        self.hint = QLabel("加载中…")
        self.hint.setObjectName("hintLabel")
        layout.addWidget(self.hint)

        self.list_widget = QListWidget()
        self.list_widget.setSpacing(0)
        self.list_widget.itemDoubleClicked.connect(self._on_play_item)
        self.list_widget.viewport().installEventFilter(self)
        self.list_widget.verticalScrollBar().valueChanged.connect(self._on_scroll)
        layout.addWidget(self.list_widget, stretch=1)

    def bind_worker(self, worker_cls) -> None:
        self._Worker = worker_cls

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

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._stations and not self._busy:
            self._fetch(reset=True)

    def _start_worker(self, fn, on_ok) -> None:
        worker = self._Worker(fn)
        worker.finished.connect(on_ok)
        worker.failed.connect(self._on_fail)
        worker.finished.connect(worker.deleteLater)
        worker.failed.connect(worker.deleteLater)
        self._workers.append(worker)
        worker.start()

    def _on_fail(self, msg: str) -> None:
        self._busy = False
        self.hint.setText(f"错误：{msg}")
        self.status_message.emit(msg)

    def _fetch(self, *, reset: bool) -> None:
        if self._busy:
            return
        if reset:
            self._offset = 0
            self._urls.clear()
            self._stations.clear()
            self.list_widget.clear()
        self._busy = True
        self.hint.setText("加载热门电台…")
        offset = self._offset
        self._start_worker(
            lambda: self.client.search_popular(offset=offset, limit=PAGE_SIZE),
            lambda page: self._on_page(page),
        )

    def _load_more(self) -> None:
        if self._has_more and not self._busy:
            self._offset += PAGE_SIZE
            self._fetch(reset=False)

    def _on_scroll(self, value: int) -> None:
        bar = self.list_widget.verticalScrollBar()
        if self._has_more and not self._busy and value >= bar.maximum() - 40:
            self._load_more()

    def _append(self, stations: list[FmStation]) -> int:
        added = 0
        for s in stations:
            if s.url in self._urls:
                continue
            self._urls.add(s.url)
            self._stations.append(s)
            add_fm_row(self.list_widget, s, self._activate_station)
            added += 1
        return added

    def _on_page(self, page: FmSearchPage) -> None:
        self._busy = False
        self._has_more = page.has_more
        added = self._append(page.stations)
        self.hint.setText(
            f"热门电台 · 已显示 {len(self._stations)} 个，双击收听（Radio Browser）"
        )
        if added == 0 and self._has_more:
            self._offset += PAGE_SIZE
            self._fetch(reset=False)

    def _activate_station(self, station: FmStation) -> None:
        if not station.url:
            return
        self.play_live.emit(station.url, station.name)

    def _on_play_item(self, item: QListWidgetItem) -> None:
        if not item:
            return
        url = item.data(Qt.ItemDataRole.UserRole)
        title = item.data(Qt.ItemDataRole.UserRole + 1) or ""
        if not url:
            return
        self.play_live.emit(str(url), str(title))