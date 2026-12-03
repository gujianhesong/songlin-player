"""5sing 原创音乐接口（仅供个人学习使用）。"""

from __future__ import annotations

import html
import re
from pathlib import Path
from urllib.parse import urlparse

import requests

from kuwo_client import SearchPage, Track

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)
REFERER = "https://5sing.kugou.com/"
RECOMMEND_LIST_LABEL = "5sing 原创推荐"
SEARCH_PAGE_SIZE = 10
RECOMMEND_PAGE_SIZE = 20
_TYPE_ENAME = {1: "yc", 2: "fc", 3: "bz"}
_DL_BLOCK = re.compile(r"<dl>(.*?)</dl>", re.S)


def safe_cache_name(mid: str) -> str:
    return mid.replace(":", "_")


def parse_mid(mid: str) -> tuple[str, str]:
    if ":" in mid:
        song_id, song_type = mid.split(":", 1)
        return song_id.strip(), (song_type.strip() or "yc")
    return mid.strip(), "yc"


def make_mid(song_id: int | str, song_type: str) -> str:
    return f"{song_id}:{song_type}"


def _strip_tags(text: str) -> str:
    if not text:
        return ""
    text = re.sub(r"<[^>]+>", "", text)
    return html.unescape(text).strip()


class FivesingClient:
    def __init__(self) -> None:
        self.session = requests.Session()
        self.session.headers.update(
            {"User-Agent": USER_AGENT, "Referer": REFERER}
        )

    @staticmethod
    def _type_ename_from_item(item: dict) -> str:
        url = item.get("songurl") or ""
        m = re.search(r"/(yc|fc|bz)/", url)
        if m:
            return m.group(1)
        return _TYPE_ENAME.get(int(item.get("type") or 1), "yc")

    @staticmethod
    def _item_to_track(item: dict) -> Track | None:
        sid = item.get("songId")
        if sid is None:
            return None
        song_type = FivesingClient._type_ename_from_item(item)
        name = _strip_tags(item.get("songName") or "未知")
        artist = _strip_tags(
            item.get("nickName") or item.get("singer") or "未知"
        )
        return Track(
            mid=make_mid(sid, song_type),
            name=name,
            artist=artist,
            album=item.get("style") or "",
            vip=False,
            duration_sec=0,
        )

    @staticmethod
    def _parse_list_html(html_text: str) -> list[Track]:
        tracks: list[Track] = []
        for block in _DL_BLOCK.findall(html_text):
            m_id = re.search(r'href="/(yc|fc|bz)/(\d+)\.html"', block)
            m_name = re.search(r"<h3><a[^>]*>([^<]+)</a>", block)
            m_artist = re.search(
                r'class="m_z".*?<a[^>]*>(?:音乐人：)?([^<]+)', block, re.S
            )
            if not m_id or not m_name:
                continue
            song_type, sid = m_id.group(1), m_id.group(2)
            name = html.unescape(m_name.group(1).strip())
            artist = html.unescape(
                (m_artist.group(1).strip() if m_artist else "未知")
            )
            tracks.append(
                Track(
                    mid=make_mid(sid, song_type),
                    name=name,
                    artist=artist,
                    album="",
                    vip=False,
                )
            )
        return tracks

    def fetch_recommend(self, page: int = 1, size: int = RECOMMEND_PAGE_SIZE) -> SearchPage:
        size = max(1, min(size, 40))
        resp = self.session.get(
            "https://5sing.kugou.com/yc/list",
            params={"t": 1, "p": page},
            timeout=20,
        )
        resp.raise_for_status()
        tracks = self._parse_list_html(resp.text)
        tracks = tracks[:size]
        total = 0
        return SearchPage(tracks, RECOMMEND_LIST_LABEL, page, size, total)

    def search(
        self,
        keyword: str,
        page: int = 1,
        size: int = SEARCH_PAGE_SIZE,
        *,
        yc_only: bool = True,
    ) -> SearchPage:
        keyword = keyword.strip()
        if not keyword:
            return SearchPage([], keyword, page, size, 0)
        size = max(1, min(size, 30))
        filter_val = 1 if yc_only else 0
        resp = self.session.get(
            "http://search.5sing.kugou.com/home/json",
            params={
                "keyword": keyword,
                "page": page,
                "sort": 1,
                "filter": filter_val,
                "type": 0,
            },
            timeout=20,
        )
        resp.raise_for_status()
        data = resp.json()
        items = data.get("list") or []
        info = data.get("pageInfo") or {}
        total = int(info.get("totalCount") or 0)
        tracks = [t for s in items if (t := self._item_to_track(s))]
        return SearchPage(tracks, keyword, page, size, total)

    def get_play_url(self, mid: str) -> str:
        song_id, song_type = parse_mid(mid)
        resp = self.session.get(
            "http://mobileapi.5sing.kugou.com/song/getSongUrl",
            params={"songid": song_id, "songtype": song_type, "version": "6.0.3"},
            timeout=20,
        )
        resp.raise_for_status()
        body = resp.json()
        if not body.get("success"):
            raise RuntimeError(body.get("message") or "无法获取播放地址")
        data = body.get("data") or {}
        for key in ("squrl", "hqurl", "lqurl"):
            url = data.get(key)
            if url:
                return url
        raise RuntimeError("该曲目暂无可用音频地址")

    def get_lyric_lrc(self, mid: str) -> str:
        song_id, song_type = parse_mid(mid)
        try:
            resp = self.session.get(
                f"https://5sing.kugou.com/{song_type}/{song_id}.html",
                timeout=15,
            )
            resp.raise_for_status()
            text = resp.text
        except requests.RequestException:
            return ""
        lines = re.findall(r'class="lrc_word"[^>]*>([^<]+)', text)
        if not lines:
            return ""
        return "\n".join(html.unescape(x.strip()) for x in lines if x.strip())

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