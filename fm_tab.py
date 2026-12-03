"""FM 直播 Tab（Radio Browser 热门电台）。"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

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
        title = QLabel("热门电台")
        title.setStyleSheet("font-weight: bold; font-size: 14px;")
        layout.addWidget(title)
        note = QLabel("数据来源：Radio Browser · 中国区收听量靠前")
        note.setStyleSheet("color: gray;")
        layout.addWidget(note)

        self.hint = QLabel("双击电台开始直播收听")
        layout.addWidget(self.hint)

        self.list_widget = QListWidget()
        self.list_widget.itemDoubleClicked.connect(self._on_play)
        self.list_widget.verticalScrollBar().valueChanged.connect(self._on_scroll)
        layout.addWidget(self.list_widget, stretch=1)

        load_row = QHBoxLayout()
        self.load_more_btn = QPushButton("加载更多")
        self.load_more_btn.setEnabled(False)
        self.load_more_btn.clicked.connect(self._load_more)
        load_row.addStretch()
        load_row.addWidget(self.load_more_btn)
        load_row.addStretch()
        layout.addLayout(load_row)

    def bind_worker(self, worker_cls) -> None:
        self._Worker = worker_cls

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
        self.load_more_btn.setEnabled(self._has_more)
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
        self.load_more_btn.setEnabled(False)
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
            region = f" · {s.state}" if s.state else ""
            br = f" · {s.bitrate}k" if s.bitrate else ""
            meta = f"{region}{br}"
            if s.tags:
                tags = s.tags.replace(",", " / ")[:40]
                meta += f" · {tags}"
            item = QListWidgetItem(f"{s.name}{meta}")
            item.setData(Qt.UserRole, s.url)
            item.setData(Qt.UserRole + 1, s.name)
            item.setToolTip(s.url)
            self.list_widget.addItem(item)
            added += 1
        return added

    def _on_page(self, page: FmSearchPage) -> None:
        self._busy = False
        self._has_more = page.has_more
        added = self._append(page.stations)
        self.hint.setText(
            f"热门电台已加载 {len(self._stations)} 个，双击收听"
        )
        self.load_more_btn.setEnabled(self._has_more)
        self.load_more_btn.setText("加载更多" if self._has_more else "没有更多了")
        if added == 0 and self._has_more:
            self._offset += PAGE_SIZE
            self._fetch(reset=False)

    def _on_play(self) -> None:
        item = self.list_widget.currentItem()
        if not item:
            return
        url = item.data(Qt.UserRole)
        title = item.data(Qt.UserRole + 1) or item.text()
        if not url:
            return
        self.play_live.emit(url, title)