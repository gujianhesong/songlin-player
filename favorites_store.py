"""本机收藏列表（favorites.json）。"""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass
from pathlib import Path

from app_paths import app_data_dir


@dataclass
class FavoriteTrack:
    source: str
    mid: str
    name: str
    artist: str
    album: str = ""
    duration_sec: int = 0
    added_at: float = 0.0


SOURCE_LABELS: dict[str, str] = {
    "kuwo": "酷我",
    "netease": "网易",
    "fivesing": "5sing",
    "migu": "咪咕",
    "audius": "Audius",
}

ON_DEMAND_SOURCES = frozenset(SOURCE_LABELS)


def split_display_title(title: str) -> tuple[str, str]:
    title = (title or "").strip()
    if " — " in title:
        name, artist = title.split(" — ", 1)
        return name.strip(), artist.strip()
    return title, ""


class FavoritesStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or app_data_dir() / "favorites.json"
        self._items: list[FavoriteTrack] = []
        self.load()

    def load(self) -> None:
        self._items = []
        if not self.path.is_file():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return
        if not isinstance(raw, list):
            return
        for row in raw:
            if not isinstance(row, dict):
                continue
            source = str(row.get("source") or "").strip()
            mid = str(row.get("mid") or "").strip()
            if source not in ON_DEMAND_SOURCES or not mid:
                continue
            self._items.append(
                FavoriteTrack(
                    source=source,
                    mid=mid,
                    name=str(row.get("name") or "").strip() or "未知",
                    artist=str(row.get("artist") or "").strip() or "未知",
                    album=str(row.get("album") or "").strip(),
                    duration_sec=int(row.get("duration_sec") or 0),
                    added_at=float(row.get("added_at") or 0.0),
                )
            )

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = [asdict(t) for t in self._items]
        self.path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    def all_items(self) -> list[FavoriteTrack]:
        return sorted(self._items, key=lambda t: t.added_at, reverse=True)

    def is_favorite(self, source: str, mid: str) -> bool:
        return any(t.source == source and t.mid == mid for t in self._items)

    def add(self, track: FavoriteTrack) -> bool:
        if self.is_favorite(track.source, track.mid):
            return False
        if track.added_at <= 0:
            track.added_at = time.time()
        self._items.append(track)
        self.save()
        return True

    def remove(self, source: str, mid: str) -> bool:
        before = len(self._items)
        self._items = [
            t for t in self._items if not (t.source == source and t.mid == mid)
        ]
        if len(self._items) == before:
            return False
        self.save()
        return True

    def toggle(self, track: FavoriteTrack) -> bool:
        if self.is_favorite(track.source, track.mid):
            self.remove(track.source, track.mid)
            return False
        self.add(track)
        return True