"""酷我听歌 Tab。"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from kuwo_client import KuwoClient, RECOMMEND_LIST_LABEL, SearchPage, Track
from track_list_ui import add_track_row

PAGE_SIZE = 30


class WorkerThread:
    """由 MainWindow 注入同名 Worker 类。"""

    _Worker = None  # type: ignore

    @classmethod
    def set_worker_class(cls, worker_cls) -> None:
        cls._Worker = worker_cls


class MusicTab(QWidget):
    play_track = Signal(str, str)

    def __init__(self, client: KuwoClient, parent=None) -> None:
        super().__init__(parent)
        self.client = client
        self.tracks: list[Track] = []
        self._workers: list = []
        self._mode = "recommend"  # recommend | search
        self._search_keyword = ""
        self._search_page = 0
        self._search_total = 0
        self._has_more = False
        self._search_busy = False
        self._track_mids: set[str] = set()
        self._recommend_loaded = False

        layout = QVBoxLayout(self)
        search_row = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText(
            "搜索歌曲；留空点搜索可回到「酷我热歌榜」推荐"
        )
        self.search_btn = QPushButton("搜索")
        self.search_btn.clicked.connect(self.on_search)
        self.search_input.returnPressed.connect(self.on_search)
        search_row.addWidget(self.search_input)
        search_row.addWidget(self.search_btn)
        layout.addLayout(search_row)

        body = QHBoxLayout()
        left = QVBoxLayout()
        self.hint = QLabel("加载推荐中…")
        left.addWidget(self.hint)

        self.list_widget = QListWidget()
        self.list_widget.itemDoubleClicked.connect(self._on_play_item)
        self.list_widget.verticalScrollBar().valueChanged.connect(self._on_scroll)
        left.addWidget(self.list_widget, stretch=1)

        load_row = QHBoxLayout()
        self.load_more_btn = QPushButton("加载更多")
        self.load_more_btn.setEnabled(False)
        self.load_more_btn.clicked.connect(self.on_load_more)
        load_row.addStretch()
        load_row.addWidget(self.load_more_btn)
        load_row.addStretch()
        left.addLayout(load_row)
        body.addLayout(left, 3)

        right = QVBoxLayout()
        right.addWidget(QLabel("歌词"))
        self.lyrics_edit = QTextEdit()
        self.lyrics_edit.setReadOnly(True)
        self.lyrics_edit.setPlaceholderText("双击歌曲后歌词显示在这里")
        right.addWidget(self.lyrics_edit, stretch=1)
        body.addLayout(right, 2)

        layout.addLayout(body, stretch=1)

    def set_lyrics(self, text: str) -> None:
        self.lyrics_edit.setPlainText(text or "（暂无歌词）")

    def bind_worker(self, worker_cls) -> None:
        WorkerThread.set_worker_class(worker_cls)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._recommend_loaded and not self._search_busy:
            self._load_recommend(reset=True)

    def _start_worker(self, fn, on_ok, on_fail=None) -> None:
        worker = WorkerThread._Worker(fn)
        worker.finished.connect(on_ok)
        worker.failed.connect(on_fail or self._on_fail)
        worker.finished.connect(worker.deleteLater)
        worker.failed.connect(worker.deleteLater)
        self._workers.append(worker)
        worker.start()

    def _on_fail(self, msg: str) -> None:
        self._search_busy = False
        self.search_btn.setEnabled(True)
        self.load_more_btn.setEnabled(self._has_more)
        self.hint.setText(f"错误：{msg}")

    def on_search(self) -> None:
        q = self.search_input.text().strip()
        if not q:
            self._mode = "recommend"
            self._search_keyword = ""
            self._track_mids.clear()
            self.tracks.clear()
            self.list_widget.clear()
            self._load_recommend(reset=True)
            return
        self._mode = "search"
        self._search_keyword = q
        self._search_page = 0
        self._track_mids.clear()
        self.tracks.clear()
        self.list_widget.clear()
        self._fetch_search_page(1, reset=True)

    def on_load_more(self) -> None:
        if self._has_more and not self._search_busy:
            next_page = self._search_page + 1
            if self._mode == "recommend":
                self._load_recommend_page(next_page, reset=False)
            else:
                self._fetch_search_page(next_page, reset=False)

    def _on_scroll(self, value: int) -> None:
        bar = self.list_widget.verticalScrollBar()
        if self._has_more and not self._search_busy and value >= bar.maximum() - 40:
            self.on_load_more()

    def _load_recommend(self, *, reset: bool) -> None:
        self._mode = "recommend"
        self._load_recommend_page(1, reset=reset)

    def _load_recommend_page(self, page: int, *, reset: bool) -> None:
        self._search_busy = True
        self.hint.setText(
            f"加载「{RECOMMEND_LIST_LABEL}」…" if reset else "加载更多推荐…"
        )
        self.search_btn.setEnabled(False)
        self.load_more_btn.setEnabled(False)
        self._start_worker(
            lambda: self.client.fetch_recommend(page, PAGE_SIZE),
            lambda result: self._on_page(result, reset, recommend=True),
        )

    def _fetch_search_page(self, page: int, *, reset: bool) -> None:
        self._search_busy = True
        self.hint.setText("搜索中…" if reset else "加载更多…")
        self.search_btn.setEnabled(False)
        self.load_more_btn.setEnabled(False)
        self._start_worker(
            lambda: self.client.search(self._search_keyword, page, PAGE_SIZE),
            lambda result: self._on_page(result, reset, recommend=False),
        )

    def _append_tracks(self, tracks: list[Track]) -> int:
        added = 0
        for t in tracks:
            if t.mid in self._track_mids:
                continue
            self._track_mids.add(t.mid)
            self.tracks.append(t)
            add_track_row(self.list_widget, t, self._activate_track)
            added += 1
        return added

    def _on_page(self, page: SearchPage, reset: bool, *, recommend: bool) -> None:
        self._search_busy = False
        self.search_btn.setEnabled(True)
        self._search_page = page.page
        self._search_total = page.total
        self._has_more = page.has_more

        if reset and not page.tracks:
            self.hint.setText("无结果" if not recommend else "推荐列表为空")
            self.load_more_btn.setEnabled(False)
            return

        added = self._append_tracks(page.tracks)
        if recommend:
            self._recommend_loaded = True
            total_label = self._search_total or len(self.tracks)
            self.hint.setText(
                f"「{RECOMMEND_LIST_LABEL}」"
                f"已显示 {len(self.tracks)} / 约 {total_label} 首，双击播放"
            )
        else:
            total_label = self._search_total or len(self.tracks)
            self.hint.setText(
                f"已显示 {len(self.tracks)} / 约 {total_label} 首，双击播放"
            )
        self.load_more_btn.setEnabled(self._has_more)
        self.load_more_btn.setText("加载更多" if self._has_more else "没有更多了")
        if added == 0 and self._has_more:
            self.on_load_more()

    def _activate_track(self, track: Track) -> None:
        title = f"{track.name} — {track.artist}"
        self.set_lyrics("歌词加载中…")
        self.play_track.emit(track.mid, title)

    def _on_play_item(self, item: QListWidgetItem) -> None:
        if not item:
            return
        mid = item.data(Qt.UserRole)
        title = item.data(Qt.UserRole + 1)
        if not mid:
            return
        self.set_lyrics("歌词加载中…")
        self.play_track.emit(mid, title)