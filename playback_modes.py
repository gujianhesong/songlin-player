"""播放模式常量。"""

from __future__ import annotations

import random

SEQUENTIAL = "sequential"
SHUFFLE = "shuffle"
SINGLE = "single"
LOOP = "loop"

MODE_LABELS: list[tuple[str, str]] = [
    (SEQUENTIAL, "顺序播放"),
    (SHUFFLE, "随机播放"),
    (SINGLE, "单曲循环"),
    (LOOP, "顺序循环"),
]


def next_index(current: int, count: int, mode: str) -> int | None:
    if count <= 0:
        return None
    if mode == SINGLE:
        return current if current >= 0 else 0
    if mode == SEQUENTIAL:
        if current < 0:
            return 0
        if current + 1 >= count:
            return None
        return current + 1
    if mode == LOOP:
        if current < 0:
            return 0
        return (current + 1) % count
    if mode == SHUFFLE:
        if count == 1:
            return 0
        if current < 0:
            return random.randrange(count)
        pool = [i for i in range(count) if i != current]
        return random.choice(pool)
    return None