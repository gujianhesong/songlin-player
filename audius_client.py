"""Audius 开放曲库 API（仅供个人学习使用）。"""

from __future__ import annotations

from pathlib import Path
from urllib.parse import urlparse

import requests

from kuwo_client import SearchPage, Track, _parse_duration_seconds

API_BASE = "https://discoveryprovider.audius.co/v1"
APP_NAME = "songlin"
RECOMMEND_LIST_LABEL = "Audius 热门"
PAGE_SIZE = 20


def safe_cache_name(mid: str) -> str:
    out = []
    for ch in mid:
        if ch.isalnum() or ch in "-_":
            out.append(ch)
    return "".join(out) or "track"


class AudiusClient:
    def __init__(self) -> None:
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": f"{APP_NAME}-player/1.0"})

    @staticmethod
    def _artist_name(item: dict) -> str:
        user = item.get("user") or {}
        if user.get("name"):
            return str(user["name"])
        artists = item.get("artists") or []
        if artists and isinstance(artists[0], dict):
            return str(artists[0].get("name") or "未知")
        return "未知"

    @staticmethod
    def _item_to_track(item: dict) -> Track | None:
        mid = item.get("id")
        if not mid:
            return None
        title = item.get("title") or "未知"
        artist = AudiusClient._artist_name(item)
        album = ""
        back = item.get("album_backlink") or {}
        if isinstance(back, dict) and back.get("playlist_name"):
            album = str(back["playlist_name"])
        duration = _parse_duration_seconds(item.get("duration"))
        gated = bool(item.get("is_stream_gated"))
        return Track(
            mid=str(mid),
            name=title,
            artist=artist,
            album=album,
            vip=gated,
            duration_sec=duration,
        )

    def _get_json(self, path: str, params: dict | None = None) -> dict:
        url = f"{API_BASE}{path}"
        resp = self.session.get(url, params=params or {}, timeout=25)
        resp.raise_for_status()
        return resp.json()

    def search(self, keyword: str, page: int = 1, size: int = PAGE_SIZE) -> SearchPage:
        keyword = keyword.strip()
        if not keyword:
            return SearchPage([], keyword, page, size, 0)
        size = max(1, min(size, 50))
        offset = (page - 1) * size
        data = self._get_json(
            "/tracks/search",
            {"query": keyword, "limit": size, "offset": offset},
        )
        items = data.get("data") or []
        tracks = [t for s in items if (t := self._item_to_track(s))]
        total = offset + len(items) + (1 if len(items) >= size else 0)
        return SearchPage(tracks, keyword, page, size, total)

    def fetch_recommend(self, page: int = 1, size: int = PAGE_SIZE) -> SearchPage:
        size = max(1, min(size, 50))
        offset = (page - 1) * size
        data = self._get_json(
            "/tracks/trending",
            {"limit": size, "offset": offset},
        )
        items = data.get("data") or []
        tracks = [t for s in items if (t := self._item_to_track(s))]
        total = offset + len(items) + (1 if len(items) >= size else 0)
        return SearchPage(tracks, RECOMMEND_LIST_LABEL, page, size, total)

    def get_play_url(self, mid: str) -> str:
        data = self._get_json(
            f"/tracks/{mid}/stream",
            {"no_redirect": "true", "app_name": APP_NAME},
        )
        payload = data.get("data")
        if isinstance(payload, str) and payload.startswith("http"):
            return payload
        if isinstance(payload, dict):
            url = payload.get("url")
            if url:
                return str(url)
        raise RuntimeError("无法获取 Audius 播放地址（曲目可能受限）")

    def get_lyric_lrc(self, mid: str) -> str:
        try:
            data = self._get_json(f"/tracks/{mid}")
            item = data.get("data") or {}
            desc = (item.get("description") or "").strip()
            return desc
        except requests.RequestException:
            return ""

    @staticmethod
    def _ext_from_url(url: str) -> str:
        path = urlparse(url).path
        if "." in path:
            ext = path.rsplit(".", 1)[-1].lower()
            if ext in ("mp3", "m4a", "wav", "flac"):
                return f".{ext}"
        return ".mp3"

    def download_media(self, stream_url: str, dest: Path) -> Path:
        dest = dest.with_suffix(self._ext_from_url(stream_url))
        dest.parent.mkdir(parents=True, exist_ok=True)
        with self.session.get(stream_url, stream=True, timeout=120) as resp:
            resp.raise_for_status()
            with dest.open("wb") as f:
                for chunk in resp.iter_content(chunk_size=256 * 1024):
                    if chunk:
                        f.write(chunk)
        if dest.stat().st_size < 1024:
            raise RuntimeError("音频文件过小，下载可能失败")
        return dest