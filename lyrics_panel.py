"""歌词区：默认跟随播放，可切换全文显示。"""

from __future__ import annotations

from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from lrc_parse import index_at_ms, parse_lrc


class LyricsPanel(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._raw = ""
        self._timed: list[tuple[int, str]] = []
        self._position_ms = 0
        self._has_timing = False

        self.header = QWidget()
        head = QHBoxLayout(self.header)
        head.setContentsMargins(0, 0, 0, 0)
        title = QLabel("歌词")
        title.setObjectName("sectionTitle")
        self.full_mode_cb = QCheckBox("全文歌词")
        self.full_mode_cb.setToolTip("勾选后显示完整歌词；默认仅跟随播放显示当前行")
        self.full_mode_cb.toggled.connect(self._refresh_view)
        head.addWidget(title)
        head.addStretch()
        head.addWidget(self.full_mode_cb)

        self.view = QTextEdit()
        self.view.setObjectName("lyricsPanel")
        self.view.setReadOnly(True)
        self.view.setPlaceholderText("双击歌曲后歌词显示在这里")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.view, stretch=1)

    def set_loading(self) -> None:
        """加载中：不改跟随/全文模式开关。"""
        self.view.setPlainText("歌词加载中…")

    def set_lrc(self, text: str) -> None:
        self._raw = (text or "").strip() or "（暂无歌词）"
        self._timed = parse_lrc(self._raw)
        self._has_timing = len(self._timed) > 0
        self._position_ms = 0
        self.full_mode_cb.blockSignals(True)
        if self._has_timing:
            self.full_mode_cb.setEnabled(True)
            self.full_mode_cb.setChecked(False)
        else:
            self.full_mode_cb.setEnabled(False)
            self.full_mode_cb.setChecked(True)
        self.full_mode_cb.blockSignals(False)
        self._refresh_view()

    def set_playback_position(self, ms: int) -> None:
        if self.full_mode_cb.isChecked() or not self._has_timing:
            return
        if ms == self._position_ms:
            return
        self._position_ms = max(ms, 0)
        self._show_follow()

    def clear_playback(self) -> None:
        self._position_ms = 0
        if not self.full_mode_cb.isChecked() and self._has_timing:
            self._show_follow()

    def _refresh_view(self) -> None:
        if self.full_mode_cb.isChecked() or not self._has_timing:
            self.view.setPlainText(self._raw)
            return
        self._show_follow()

    def _show_follow(self) -> None:
        idx = index_at_ms(self._timed, self._position_ms)
        blocks: list[str] = []
        for i, (_, text) in enumerate(self._timed):
            safe = _html_escape(text)
            line_id = f"lyric-line-{i}"
            if i == idx:
                blocks.append(
                    f"<p id='{line_id}' style='text-align:center;margin:5px 0;"
                    f"font-size:15px;font-weight:600;color:#1d4ed8;'>"
                    f"{safe}</p>"
                )
            elif idx >= 0 and i < idx:
                blocks.append(
                    f"<p id='{line_id}' style='text-align:center;margin:4px 0;"
                    f"font-size:13px;color:#9ca3af;'>{safe}</p>"
                )
            else:
                blocks.append(
                    f"<p id='{line_id}' style='text-align:center;margin:4px 0;"
                    f"font-size:13px;color:#4b5563;'>{safe}</p>"
                )

        if not blocks:
            self.view.setHtml(
                "<p style='text-align:center;color:#9ca3af;margin:12px 0;'>…</p>"
            )
            return

        self.view.setHtml("".join(blocks))
        if idx >= 0:
            self._scroll_to_line(idx)

    def _scroll_to_line(self, idx: int) -> None:
        doc = self.view.document()
        cursor = QTextCursor(doc)
        cursor.movePosition(QTextCursor.MoveOperation.Start)
        for _ in range(idx):
            if not cursor.movePosition(QTextCursor.MoveOperation.NextBlock):
                break
        self.view.setTextCursor(cursor)
        self.view.ensureCursorVisible()
        bar = self.view.verticalScrollBar()
        line_y = self.view.cursorRect(cursor).y()
        viewport_h = self.view.viewport().height()
        target = bar.value() + line_y - viewport_h // 3
        bar.setValue(max(bar.minimum(), min(target, bar.maximum())))


def _html_escape(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )