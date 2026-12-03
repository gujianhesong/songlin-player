"""LRC 时间轴解析。"""

from __future__ import annotations

import re

_TIME = re.compile(r"\[(\d{1,2}):(\d{2})(?:\.(\d{1,3}))?\]")


def _fraction_ms(frac: str | None) -> int:
    if not frac:
        return 0
    if len(frac) == 1:
        return int(frac) * 100
    if len(frac) == 2:
        return int(frac) * 10
    return int(frac[:3])


def parse_lrc(text: str) -> list[tuple[int, str]]:
    """返回 [(毫秒, 歌词行), ...] 按时间升序。"""
    rows: list[tuple[int, str]] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.lower().startswith("[offset:"):
            continue
        tags = list(_TIME.finditer(line))
        if not tags:
            continue
        lyric = _TIME.sub("", line).strip()
        if not lyric:
            continue
        for m in tags:
            minutes = int(m.group(1))
            seconds = int(m.group(2))
            ms = (minutes * 60 + seconds) * 1000 + _fraction_ms(m.group(3))
            rows.append((ms, lyric))
    rows.sort(key=lambda x: x[0])
    return rows


def index_at_ms(rows: list[tuple[int, str]], ms: int) -> int:
    if not rows:
        return -1
    idx = -1
    for i, (t, _) in enumerate(rows):
        if t <= ms:
            idx = i
        else:
            break
    return idx