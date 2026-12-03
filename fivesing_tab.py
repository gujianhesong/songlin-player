"""5sing 原创 Tab（界面与网易云 Tab 一致）。"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from fivesing_client import (
    RECOMMEND_LIST_LABEL,
    SEARCH_PAGE_SIZE,
    FivesingClient,
)
from kuwo_client import SearchPage, Track
from lyrics_panel import LyricsPanel
from track_list_ui import add_track_row

PAGE_SIZE = 20


class FivesingTab(QWidget):
    play_track = Signal(str, str)
    status_message = Signal(str)

    def __init__(self, client: FivesingClient, parent=None) -> None:
        super().__init__(parent)
        self.client = client
        self.tracks: list[Track] = []
        self._workers: list = []
        self._Worker = None
        self._mode = "recommend"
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
            "搜索 5sing 原创作品；留空点搜索可回到「5sing 原创推荐」"
        )
        self.search_btn = QPushButton("搜索")
        self.search_btn.clicked.connect(self.on_search)
        self.search_input.returnPressed.connect(self.on_search)
        search_row.addWidget(self.search_input)
        search_row.addWidget(self.search_btn)
        layout.addLayout(search_row)

        self.lyrics_panel = LyricsPanel()
        self.hint = QLabel("加载推荐中…")
        self.hint.setObjectName("hintLabel")
        self.hint.setMinimumHeight(self.lyrics_panel.header.sizeHint().height())

        head_row = QHBoxLayout()
        head_row.setSpacing(12)
        head_row.addWidget(self.hint, 3)
        head_row.addWidget(self.lyrics_panel.header, 2, Qt.AlignmentFlag.AlignVCenter)
        layout.addLayout(head_row)

        self.list_widget = QListWidget()
        self.list_widget.itemDoubleClicked.connect(self._on_play_item)
        self.list_widget.verticalScrollBar().valueChanged.connect(self._on_scroll)

        content_row = QHBoxLayout()
        content_row.setSpacing(12)
        content_row.addWidget(self.list_widget, 3)
        content_row.addWidget(self.lyrics_panel, 2)
        layout.addLayout(content_row, stretch=1)

    def set_lyrics(self, text: str) -> None:
        self.lyrics_panel.set_lrc(text)

    def set_lyrics_loading(self) -> None:
        self.lyrics_panel.set_loading()

    def update_lyrics_position(self, ms: int) -> None:
        self.lyrics_panel.set_playback_position(ms)

    def clear_lyrics_playback(self) -> None:
        self.lyrics_panel.clear_playback()

    def playlist_entries(self) -> list[tuple[str, str]]:
        return [(t.mid, f"{t.name} — {t.artist}") for t in self.tracks]

    def index_of_mid(self, mid: str) -> int:
        for i, t in enumerate(self.tracks):
            if t.mid == mid:
                return i
        return -1

    def highlight_mid(self, mid: str) -> None:
        for i in range(self.list_widget.count()):
            item = self.list_widget.item(i)
            if item and item.data(Qt.UserRole) == mid:
                self.list_widget.setCurrentItem(item)
                self.list_widget.scrollToItem(item)
                break

    def request_play(self, mid: str, title: str) -> None:
        self.highlight_mid(mid)
        self.set_lyrics_loading()
        self.play_track.emit(mid, title)

    def bind_worker(self, worker_cls) -> None:
        self._Worker = worker_cls

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._recommend_loaded and not self._search_busy:
            self._load_recommend(reset=True)

    def _start_worker(self, fn, on_ok) -> None:
        worker = self._Worker(fn)
        worker.finished.connect(on_ok)
        worker.failed.connect(self._on_fail)
        worker.finished.connect(worker.deleteLater)
        worker.failed.connect(worker.deleteLater)
        self._workers.append(worker)
        worker.start()

    def _on_fail(self, msg: str) -> None:
        self._search_busy = False
        self.search_btn.setEnabled(True)
        self.hint.setText(f"错误：{msg}")
        self.status_message.emit(msg)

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
        if not self._has_more or self._search_busy:
            return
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
        self._start_worker(
            lambda: self.client.fetch_recommend(page, PAGE_SIZE),
            lambda result: self._on_page(result, reset, recommend=True),
        )

    def _fetch_search_page(self, page: int, *, reset: bool) -> None:
        self._search_busy = True
        self.hint.setText("搜索中…" if reset else "加载更多…")
        self.search_btn.setEnabled(False)
        self._start_worker(
            lambda: self.client.search(
                self._search_keyword, page, SEARCH_PAGE_SIZE
            ),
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
        if recommend and page.total <= 0:
            self._has_more = len(page.tracks) >= page.page_size
        else:
            self._has_more = page.has_more

        if reset and not page.tracks:
            self.hint.setText("无结果" if not recommend else "推荐列表为空")
            return

        added = self._append_tracks(page.tracks)
        if recommend:
            self._recommend_loaded = True
            self.hint.setText(
                f"「{RECOMMEND_LIST_LABEL}」"
                f"已显示 {len(self.tracks)} 首，双击播放"
            )
        else:
            total_label = self._search_total or len(self.tracks)
            self.hint.setText(
                f"已显示 {len(self.tracks)} / 约 {total_label} 首，双击播放"
            )
        if added == 0 and self._has_more:
            self.on_load_more()

    def _activate_track(self, track: Track) -> None:
        title = f"{track.name} — {track.artist}"
        self.set_lyrics_loading()
        self.play_track.emit(track.mid, title)

    def _on_play_item(self, item: QListWidgetItem) -> None:
        if not item:
            return
        mid = item.data(Qt.UserRole)
        title = item.data(Qt.UserRole + 1)
        if not mid:
            return
        self.set_lyrics_loading()
        self.play_track.emit(mid, title)