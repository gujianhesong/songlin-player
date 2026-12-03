"""松林听歌 — 双击 run.bat 或 `python main.py` 启动。"""

from __future__ import annotations

import sys
import time
from pathlib import Path

from PySide6.QtCore import QThread, QUrl, Signal, Qt, Slot
from PySide6.QtGui import QGuiApplication, QIcon
from PySide6.QtMultimedia import QAudioOutput, QMediaDevices, QMediaPlayer
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStyle,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app_paths import app_data_dir, resource_dir
from play_mode_selector import PlayModeSelector
from playback_modes import SEQUENTIAL, SINGLE, next_index
from thin_slider import ThinTrackSlider
from ui_icons import icon_button

from fm_source import FmRadioClient
from fm_tab import FmTab
from kuwo_client import KuwoClient
from music_tab import MusicTab
from fivesing_client import FivesingClient, safe_cache_name as fivesing_cache_name
from fivesing_tab import FivesingTab
from audius_client import AudiusClient, safe_cache_name as audius_cache_name
from audius_tab import AudiusTab
from migu_client import MiguClient, safe_cache_name as migu_cache_name
from migu_tab import MiguTab
from netease_client import NeteaseClient
from netease_tab import NeteaseTab
from favorites_store import (
    FavoriteTrack,
    FavoritesStore,
    ON_DEMAND_SOURCES,
    split_display_title,
)
from favorites_tab import FavoritesTab
from track_list_ui import format_duration

APP_ROOT = app_data_dir()


def _load_app_icon() -> QIcon | None:
    res = resource_dir()
    for name in ("app.ico", "app_icon.png", "app_icon.svg"):
        path = res / name
        if path.is_file():
            icon = QIcon(str(path))
            if not icon.isNull():
                return icon
    return None


def _fmt_ms(ms: int) -> str:
    return format_duration(max(ms, 0) // 1000)


class Worker(QThread):
    finished = Signal(object)
    failed = Signal(str)

    def __init__(self, fn, *args, **kwargs):
        super().__init__()
        self._fn = fn
        self._args = args
        self._kwargs = kwargs

    def run(self) -> None:
        try:
            result = self._fn(*self._args, **self._kwargs)
            self.finished.emit(result)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("松林听歌")
        self.resize(900, 680)

        self.client = KuwoClient()
        self.netease_client = NeteaseClient()
        self.fivesing_client = FivesingClient()
        self.migu_client = MiguClient()
        self.audius_client = AudiusClient()
        self.fm_client = FmRadioClient()
        self.favorites = FavoritesStore()
        self._workers: list[Worker] = []
        self._pending_title: str | None = None
        self._is_live = False
        self._playback_source: str | None = None
        self._list_tab: QWidget | None = None
        self._progress_dragging = False
        self._current_mid: str | None = None
        self._current_title: str | None = None
        self._skip_guard = 0
        self._max_skip_burst = 50

        self.player = QMediaPlayer()
        self.audio = QAudioOutput()
        out = QMediaDevices.defaultAudioOutput()
        if not out.isNull():
            self.audio.setDevice(out)
        self.player.setAudioOutput(self.audio)
        self.audio.setMuted(False)
        self.audio.setVolume(0.7)
        self.player.errorOccurred.connect(self._on_player_error)
        self.player.mediaStatusChanged.connect(self._on_media_status)
        self.player.playbackStateChanged.connect(self._on_playback_state)
        self.player.durationChanged.connect(self._on_duration_changed)
        self.player.positionChanged.connect(self._on_position_changed)

        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        self.tabs = QTabWidget()
        self.music_tab = MusicTab(self.client)
        self.music_tab.bind_worker(Worker)
        self.netease_tab = NeteaseTab(self.netease_client)
        self.netease_tab.bind_worker(Worker)
        self.fivesing_tab = FivesingTab(self.fivesing_client)
        self.fivesing_tab.bind_worker(Worker)
        self.migu_tab = MiguTab(self.migu_client)
        self.migu_tab.bind_worker(Worker)
        self.audius_tab = AudiusTab(self.audius_client)
        self.audius_tab.bind_worker(Worker)
        self.fm_tab = FmTab(self.fm_client)
        self.fm_tab.bind_worker(Worker)
        self.tabs.addTab(self.fm_tab, "FM广播")
        self.tabs.addTab(self.migu_tab, "咪咕音乐")
        self.tabs.addTab(self.netease_tab, "网易云音乐")
        self.tabs.addTab(self.fivesing_tab, "5sing原创")
        self.tabs.addTab(self.audius_tab, "Audius")
        self.tabs.addTab(self.music_tab, "酷我听歌")
        self.favorites_tab = FavoritesTab(self.favorites)
        self.tabs.addTab(self.favorites_tab, "我的收藏")
        self.tabs.currentChanged.connect(self._on_tab_changed)
        layout.addWidget(self.tabs, stretch=2)

        player_bar = QFrame()
        player_bar.setObjectName("playerBar")
        bar_layout = QVBoxLayout(player_bar)
        bar_layout.setContentsMargins(14, 12, 14, 12)
        bar_layout.setSpacing(8)

        title_row = QHBoxLayout()
        self.now_playing = QLabel("未播放")
        self.now_playing.setObjectName("nowPlaying")
        title_row.addWidget(self.now_playing, stretch=1)
        self.favorite_btn = QPushButton("☆ 收藏")
        self.favorite_btn.setObjectName("favoriteBtn")
        self.favorite_btn.setCheckable(True)
        self.favorite_btn.setEnabled(False)
        self.favorite_btn.setToolTip("收藏 / 取消收藏当前歌曲（广播不可用）")
        self.favorite_btn.clicked.connect(self._on_favorite_toggle)
        title_row.addWidget(self.favorite_btn)
        bar_layout.addLayout(title_row)

        self.status = QLabel("正在初始化会话…")
        self.status.setObjectName("statusLabel")
        bar_layout.addWidget(self.status)

        progress_row = QHBoxLayout()
        self.time_current = QLabel("00:00")
        self.time_current.setMinimumWidth(44)
        self.progress_slider = ThinTrackSlider(Qt.Horizontal)
        self.progress_slider.setRange(0, 0)
        self.progress_slider.setEnabled(False)
        self.progress_slider.sliderPressed.connect(self._on_progress_pressed)
        self.progress_slider.sliderReleased.connect(self._on_progress_released)
        self.time_total = QLabel("00:00")
        self.time_total.setMinimumWidth(44)
        self.time_total.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        progress_row.addWidget(self.time_current)
        progress_row.addWidget(self.progress_slider, stretch=1)
        progress_row.addWidget(self.time_total)
        bar_layout.addLayout(progress_row)

        ctrl = QHBoxLayout()
        ctrl.setSpacing(6)
        self.play_pause_btn = icon_button(
            QStyle.StandardPixmap.SP_MediaPlay, "播放"
        )
        self.play_pause_btn.clicked.connect(self._on_play_pause)
        self.stop_btn = icon_button(QStyle.StandardPixmap.SP_MediaStop, "停止")
        self.stop_btn.clicked.connect(self.player.stop)
        vol_icon = QLabel()
        vol_icon.setPixmap(
            self.style()
            .standardIcon(QStyle.StandardPixmap.SP_MediaVolume)
            .pixmap(20, 20)
        )
        vol_icon.setFixedSize(24, 24)
        vol_icon.setAlignment(Qt.AlignCenter)
        self.vol_slider = ThinTrackSlider(Qt.Horizontal)
        self.vol_slider.setRange(0, 100)
        self.vol_slider.setValue(70)
        self.vol_slider.setFixedWidth(140)
        self.vol_slider.valueChanged.connect(
            lambda v: self.audio.setVolume(v / 100.0)
        )
        self.play_mode = PlayModeSelector()
        self.cookie_btn = QPushButton("粘贴 Cookie（会员账号）")
        self.cookie_btn.setObjectName("cookieBtn")
        self.cookie_btn.clicked.connect(self.on_paste_cookie)
        ctrl.addWidget(self.play_pause_btn)
        ctrl.addWidget(self.stop_btn)
        ctrl.addWidget(vol_icon)
        ctrl.addWidget(self.vol_slider)
        ctrl.addWidget(self.play_mode)
        ctrl.addStretch()
        ctrl.addWidget(self.cookie_btn)
        bar_layout.addLayout(ctrl)
        layout.addWidget(player_bar)

        self.music_tab.play_track.connect(self.play_kuwo_mid)
        self.netease_tab.play_track.connect(self.play_netease_mid)
        self.netease_tab.status_message.connect(self._set_status)
        self.fivesing_tab.play_track.connect(self.play_fivesing_mid)
        self.fivesing_tab.status_message.connect(self._set_status)
        self.migu_tab.play_track.connect(self.play_migu_mid)
        self.migu_tab.status_message.connect(self._set_status)
        self.audius_tab.play_track.connect(self.play_audius_mid)
        self.audius_tab.status_message.connect(self._set_status)
        self.fm_tab.play_live.connect(self.play_live)
        self.fm_tab.status_message.connect(self._set_status)
        self.favorites_tab.play_track.connect(self.play_favorite)
        self.favorites_tab.status_message.connect(self._set_status)

        self._refresh_favorite_button()
        self._on_tab_changed(self.tabs.currentIndex())
        self._run_bg(self.client.refresh_session, self._on_session_ready)

    def center_on_screen(self) -> None:
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return
        frame = self.frameGeometry()
        frame.moveCenter(screen.availableGeometry().center())
        self.move(frame.topLeft())

    def _on_tab_changed(self, index: int) -> None:
        # FM 广播不依赖酷我 Cookie，仅在「酷我听歌」页显示
        self.cookie_btn.setVisible(self.tabs.widget(index) is self.music_tab)
        if self.tabs.widget(index) is self.favorites_tab:
            self.favorites_tab.reload_from_store()

    def _run_bg(self, fn, on_ok, on_fail=None) -> None:
        worker = Worker(fn)
        worker.finished.connect(on_ok)
        worker.failed.connect(on_fail or self._on_error)
        worker.finished.connect(worker.deleteLater)
        worker.failed.connect(worker.deleteLater)
        self._workers.append(worker)
        worker.start()

    def _on_session_ready(self, _=None) -> None:
        self.status.setText(
            "就绪 — FM / 咪咕 / 网易 / 5sing / Audius / 酷我 / 收藏"
        )

    def _set_status(self, msg: str) -> None:
        self.status.setText(msg)

    def _on_error(self, msg: str) -> None:
        self.status.setText(f"错误：{msg}")
        QMessageBox.warning(self, "提示", msg)

    def play_live(self, stream_url: str, title: str) -> None:
        self._is_live = True
        self._list_tab = None
        self.player.stop()
        self._pending_title = title
        self.now_playing.setText(f"广播：{title}")
        self._playback_source = "fm"
        self._refresh_favorite_button()
        self.status.setText("连接电台流…")
        self._reset_progress(live=True)
        self.player.setSource(QUrl(stream_url))
        self.audio.setMuted(False)

    def play_kuwo_mid(self, mid: str, title: str) -> None:
        self._play_by_source("kuwo", mid, title, self.music_tab)

    def play_netease_mid(self, mid: str, title: str) -> None:
        self._play_by_source("netease", mid, title, self.netease_tab)

    def play_fivesing_mid(self, mid: str, title: str) -> None:
        self._play_by_source("fivesing", mid, title, self.fivesing_tab)

    def play_migu_mid(self, mid: str, title: str) -> None:
        self._play_by_source("migu", mid, title, self.migu_tab)

    def play_audius_mid(self, mid: str, title: str) -> None:
        self._play_by_source("audius", mid, title, self.audius_tab)

    @Slot(str, str, str)
    def play_favorite(self, source: str, mid: str, title: str) -> None:
        source = str(source or "").strip()
        mid = str(mid or "").strip()
        title = str(title or "").strip() or mid
        if source not in ON_DEMAND_SOURCES:
            self._on_error(f"不支持的收藏来源：{source}")
            return
        if not mid:
            self._on_error("无法播放：缺少曲目 ID")
            return
        self._play_by_source(source, mid, title, self.favorites_tab)

    def _play_by_source(
        self, source: str, mid: str, title: str, list_tab: QWidget
    ) -> None:
        if not self._is_live:
            self.player.stop()
        self._list_tab = list_tab
        self._playback_source = source
        self._current_mid = mid
        self._current_title = title
        self._highlight_track(source, mid)
        self._refresh_favorite_button()
        prepare_fn, dest = self._prepare_dest(source, mid)
        self._play_song_file(title, prepare_fn, mid, dest)

    def _highlight_track(self, source: str, mid: str) -> None:
        if self._list_tab is self.favorites_tab:
            self.favorites_tab.highlight(source, mid)
            return
        if source == "kuwo":
            self.music_tab.highlight_mid(mid)
        elif source == "netease":
            self.netease_tab.highlight_mid(mid)
        elif source == "fivesing":
            self.fivesing_tab.highlight_mid(mid)
        elif source == "migu":
            self.migu_tab.highlight_mid(mid)
        elif source == "audius":
            self.audius_tab.highlight_mid(mid)

    def _prepare_dest(self, source: str, mid: str) -> tuple:
        if source == "kuwo":
            return self._prepare_kuwo, APP_ROOT / "cache" / "kuwo" / f"{mid}.mp3"
        if source == "netease":
            return (
                self._prepare_netease,
                APP_ROOT / "cache" / "netease" / f"{mid}.mp3",
            )
        if source == "fivesing":
            safe = fivesing_cache_name(mid)
            return (
                self._prepare_fivesing,
                APP_ROOT / "cache" / "fivesing" / f"{safe}.mp3",
            )
        if source == "migu":
            safe = migu_cache_name(mid)
            return self._prepare_migu, APP_ROOT / "cache" / "migu" / f"{safe}.mp3"
        if source == "audius":
            safe = audius_cache_name(mid)
            return (
                self._prepare_audius,
                APP_ROOT / "cache" / "audius" / f"{safe}.mp3",
            )
        raise ValueError(f"unknown source: {source}")

    def _refresh_favorite_button(self) -> None:
        if self._is_live or self._playback_source not in ON_DEMAND_SOURCES:
            self.favorite_btn.setEnabled(False)
            self.favorite_btn.setChecked(False)
            self.favorite_btn.setText("☆ 收藏")
            return
        mid = self._current_mid or ""
        self.favorite_btn.setEnabled(bool(mid))
        fav = self.favorites.is_favorite(self._playback_source or "", mid)
        self.favorite_btn.blockSignals(True)
        self.favorite_btn.setChecked(fav)
        self.favorite_btn.blockSignals(False)
        self.favorite_btn.setText("★ 已收藏" if fav else "☆ 收藏")

    def _on_favorite_toggle(self, checked: bool) -> None:
        source = self._playback_source
        mid = self._current_mid
        if not source or not mid or source not in ON_DEMAND_SOURCES:
            return
        name, artist = split_display_title(self._current_title or "")
        item = FavoriteTrack(
            source=source,
            mid=mid,
            name=name or "未知",
            artist=artist or "未知",
            added_at=time.time(),
        )
        if checked:
            if self.favorites.add(item):
                self.status.setText("已加入收藏")
            else:
                self.favorite_btn.setChecked(True)
        else:
            if self.favorites.remove(source, mid):
                self.status.setText("已取消收藏")
            else:
                self.favorite_btn.setChecked(False)
        self.favorite_btn.setText(
            "★ 已收藏" if self.favorite_btn.isChecked() else "☆ 收藏"
        )
        self.favorites_tab.reload_from_store()

    def _play_song_file(
        self,
        title: str,
        prepare_fn,
        mid: str,
        dest: Path,
    ) -> None:
        self._is_live = False
        self._reset_progress(live=False)
        self.now_playing.setText(f"加载：{title}")
        self.status.setText("获取播放地址并缓冲…")
        dest.parent.mkdir(parents=True, exist_ok=True)
        worker = Worker(prepare_fn, mid, dest)
        worker.finished.connect(
            lambda res: self._start_play(title, res[0], res[1])
        )
        worker.failed.connect(self._on_song_failed)
        worker.finished.connect(worker.deleteLater)
        worker.failed.connect(worker.deleteLater)
        self._workers.append(worker)
        worker.start()

    def _list_tab_for_playback(self):
        if self._list_tab is not None:
            return self._list_tab
        if self._playback_source == "kuwo":
            return self.music_tab
        if self._playback_source == "netease":
            return self.netease_tab
        if self._playback_source == "fivesing":
            return self.fivesing_tab
        if self._playback_source == "migu":
            return self.migu_tab
        if self._playback_source == "audius":
            return self.audius_tab
        return None

    def _play_mode_key(self) -> str:
        return self.play_mode.current_key()

    def _prepare_kuwo(self, mid: str, dest: Path) -> tuple[Path, str]:
        url = self.client.get_play_url(mid)
        lrc = self.client.get_lyric_lrc(mid)
        path = self.client.download_media(url, dest)
        return path, lrc

    def _prepare_netease(self, mid: str, dest: Path) -> tuple[Path, str]:
        url = self.netease_client.get_play_url(mid)
        lrc = self.netease_client.get_lyric_lrc(mid)
        path = self.netease_client.download_media(url, dest)
        return path, lrc

    def _prepare_fivesing(self, mid: str, dest: Path) -> tuple[Path, str]:
        url = self.fivesing_client.get_play_url(mid)
        lrc = self.fivesing_client.get_lyric_lrc(mid)
        path = self.fivesing_client.download_media(url, dest)
        return path, lrc

    def _prepare_migu(self, mid: str, dest: Path) -> tuple[Path, str]:
        url = self.migu_client.get_play_url(mid)
        lrc = self.migu_client.get_lyric_lrc(mid)
        path = self.migu_client.download_media(url, dest)
        return path, lrc

    def _prepare_audius(self, mid: str, dest: Path) -> tuple[Path, str]:
        url = self.audius_client.get_play_url(mid)
        lrc = self.audius_client.get_lyric_lrc(mid)
        path = self.audius_client.download_media(url, dest)
        return path, lrc

    def _on_player_error(self, error: QMediaPlayer.Error, message: str) -> None:
        if error == QMediaPlayer.Error.NoError:
            return
        if self._is_live:
            self.status.setText(f"播放错误：{message or error.name}")
            return
        self._fail_and_maybe_skip(message or str(error))

    def _on_song_failed(self, msg: str) -> None:
        self._fail_and_maybe_skip(msg)

    def _fail_and_maybe_skip(self, msg: str) -> None:
        if self._playback_source in (
            "kuwo",
            "netease",
            "fivesing",
            "migu",
            "audius",
        ):
            self.status.setText(f"跳过无法播放：{msg[:48]}")
            self._advance_playlist(reason="skip")
            return
        self._on_error(msg)

    def _advance_playlist(self, *, reason: str = "next") -> None:
        if self._is_live or self._playback_source not in (
            "kuwo",
            "netease",
            "fivesing",
            "migu",
            "audius",
        ):
            return
        tab = self._list_tab_for_playback()
        if tab is None:
            return

        entries = tab.playlist_entries()
        if not entries:
            return

        mode = self._play_mode_key()
        if reason == "end" and mode == SINGLE:
            if self._current_mid and self._current_title:
                tab.request_play(self._current_mid, self._current_title)
            return

        self._skip_guard += 1
        if self._skip_guard > max(len(entries), self._max_skip_burst):
            self.status.setText("连续跳过过多，已停止")
            self._skip_guard = 0
            return

        if tab is self.favorites_tab:
            idx = self.favorites_tab.index_of_playing(
                self._playback_source or "", self._current_mid or ""
            )
        else:
            idx = tab.index_of_mid(self._current_mid or "")
        effective = mode
        if reason == "skip" and mode == SINGLE:
            effective = SEQUENTIAL
        target = next_index(idx, len(entries), effective)
        if target is None:
            self._skip_guard = 0
            self.status.setText("列表播放完毕")
            return
        mid, title = entries[target]
        tab.request_play(mid, title)

    def _on_media_status(self, status: QMediaPlayer.MediaStatus) -> None:
        if status in (
            QMediaPlayer.MediaStatus.LoadedMedia,
            QMediaPlayer.MediaStatus.BufferedMedia,
        ) and self._pending_title:
            self.player.play()
            self._pending_title = None
            self._skip_guard = 0
        elif (
            status == QMediaPlayer.MediaStatus.EndOfMedia
            and not self._is_live
            and self._playback_source
            in ("kuwo", "netease", "fivesing", "migu", "audius")
        ):
            self._advance_playlist(reason="end")

    def _on_play_pause(self) -> None:
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        else:
            self.player.play()

    def _sync_play_pause_icon(self) -> None:
        playing = (
            self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState
        )
        icon = (
            QStyle.StandardPixmap.SP_MediaPause
            if playing
            else QStyle.StandardPixmap.SP_MediaPlay
        )
        self.play_pause_btn.setIcon(self.style().standardIcon(icon))
        self.play_pause_btn.setToolTip("暂停" if playing else "播放")

    def _on_playback_state(self, state: QMediaPlayer.PlaybackState) -> None:
        self._sync_play_pause_icon()
        if state == QMediaPlayer.PlaybackState.PlayingState:
            self.status.setText("广播中" if self._is_live else "播放中")
        elif state == QMediaPlayer.PlaybackState.StoppedState:
            self.status.setText("已停止")
            if not self._is_live:
                self.progress_slider.setValue(0)
                self.time_current.setText("00:00")
                self.music_tab.clear_lyrics_playback()
                self.netease_tab.clear_lyrics_playback()
                self.fivesing_tab.clear_lyrics_playback()
                self.migu_tab.clear_lyrics_playback()
                self.audius_tab.clear_lyrics_playback()
                self.favorites_tab.clear_lyrics_playback()
        elif state == QMediaPlayer.PlaybackState.PausedState:
            self.status.setText("已暂停")

    def _reset_progress(self, *, live: bool) -> None:
        if live:
            self.progress_slider.setEnabled(False)
            self.progress_slider.setRange(0, 0)
            self.time_current.setText("--:--")
            self.time_total.setText("广播")
        else:
            self.progress_slider.setEnabled(False)
            self.progress_slider.setRange(0, 0)
            self.time_current.setText("00:00")
            self.time_total.setText("00:00")

    def _on_duration_changed(self, duration: int) -> None:
        if self._is_live or duration <= 0:
            return
        self.progress_slider.setEnabled(True)
        self.progress_slider.setRange(0, duration)
        self.time_total.setText(_fmt_ms(duration))

    def _on_position_changed(self, position: int) -> None:
        if self._is_live or self._progress_dragging:
            return
        self.progress_slider.setValue(position)
        self.time_current.setText(_fmt_ms(position))
        self._sync_lyrics_position(position)

    def _on_progress_pressed(self) -> None:
        if not self._is_live:
            self._progress_dragging = True

    def _on_progress_released(self) -> None:
        if self._is_live:
            return
        self._progress_dragging = False
        pos = self.progress_slider.value()
        self.player.setPosition(pos)
        self.time_current.setText(_fmt_ms(pos))
        self._sync_lyrics_position(pos)

    def _sync_lyrics_position(self, ms: int) -> None:
        if self._is_live or self._playback_source not in (
            "kuwo",
            "netease",
            "fivesing",
            "migu",
            "audius",
        ):
            return
        tab = self._list_tab_for_playback()
        if tab is not None and hasattr(tab, "update_lyrics_position"):
            tab.update_lyrics_position(ms)

    def _start_play(self, title: str, path: Path, lrc: str) -> None:
        if not path.is_file():
            self._fail_and_maybe_skip("未获取到本地音频")
            return
        self.player.stop()
        self._pending_title = title
        self.now_playing.setText(f"播放：{title}")
        self.status.setText("加载音频…")
        self._apply_lyrics(lrc)
        self.player.setSource(QUrl.fromLocalFile(str(path.resolve())))
        self.audio.setMuted(False)
        self._sync_lyrics_position(0)

    def _apply_lyrics(self, lrc: str) -> None:
        text = lrc or "（暂无歌词）"
        tab = self._list_tab_for_playback()
        if tab is not None and hasattr(tab, "set_lyrics"):
            tab.set_lyrics(text)

    def on_paste_cookie(self) -> None:
        text, ok = QInputDialog.getMultiLineText(
            self,
            "浏览器 Cookie",
            "在 kuwo.cn 登录后，从开发者工具复制 Cookie 整段粘贴到此处（仅保存在本机 config.json）：",
        )
        if not ok or not text.strip():
            return
        try:
            self.client.save_extra_cookie(text)
            self.status.setText("Cookie 已保存，会话已刷新")
        except Exception as exc:  # noqa: BLE001
            self._on_error(str(exc))


def main() -> int:
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    icon = _load_app_icon()
    if icon is not None:
        app.setWindowIcon(icon)
    qss_path = resource_dir() / "style_light.qss"
    if qss_path.is_file():
        app.setStyleSheet(qss_path.read_text(encoding="utf-8"))
    win = MainWindow()
    if icon is not None:
        win.setWindowIcon(icon)
    win.center_on_screen()
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())