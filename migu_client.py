"""咪咕音乐客户端网关（仅供个人学习使用）。"""

from __future__ import annotations

from pathlib import Path
from urllib.parse import urlparse

import requests

from kuwo_client import SearchPage, Track

USER_AGENT = "okhttp/3.4.1"
CHANNEL = "0146951"
SEARCH_URL = "https://pd.musicapp.migu.cn/MIGUM2.0/v1.0/content/search_all.do"
LISTEN_URL = (
    "https://app.pd.nf.migu.cn/MIGUM2.0/v1.0/content/sub/listenSong.do"
)
RECOMMEND_LIST_LABEL = "咪咕流行推荐"
RECOMMEND_SEARCH_KEYWORD = "流行"
SEARCH_PAGE_SIZE = 20
# 咪咕各档 size 对应典型码率（bps）；用错码率会把 LQ 体积算成约一半时长
_FORMAT_BITRATE_BPS = {
    "LQ": 64_000,
    "PQ": 128_000,
    "HQ": 320_000,
}
_TONE_FLAGS = ("LQ", "PQ", "HQ")


def safe_cache_name(mid: str) -> str:
    return mid.replace(":", "_")


def parse_mid(mid: str) -> tuple[str, str]:
    if ":" in mid:
        cpid, cid = mid.split(":", 1)
        return cpid.strip() or "0", cid.strip()
    return "0", mid.strip()


def make_mid(copyright_id: str, content_id: str) -> str:
    return f"{copyright_id}:{content_id}"


def _join_names(items: list | None) -> str:
    if not isinstance(items, list):
        return ""
    names = [x.get("name", "") for x in items if isinstance(x, dict) and x.get("name")]
    return "、".join(names)


def _guess_vip(item: dict) -> bool:
    if str(item.get("chargeAuditions") or "") == "1":
        return True
    for fmt in item.get("rateFormats") or []:
        if not isinstance(fmt, dict):
            continue
        tags = fmt.get("showTag") or []
        if isinstance(tags, list) and any(str(t).lower() == "vip" for t in tags):
            return True
    return False


def _duration_from_formats(formats: list | None) -> int:
    if not isinstance(formats, list):
        return 0
    estimates: list[int] = []
    for fmt in formats:
        if not isinstance(fmt, dict):
            continue
        ft = str(fmt.get("formatType") or "").upper()
        br = _FORMAT_BITRATE_BPS.get(ft)
        if not br:
            continue
        try:
            size = int(fmt.get("size") or 0)
        except (TypeError, ValueError):
            continue
        if size <= 0:
            continue
        estimates.append(max(1, int(size * 8 / br)))
    if not estimates:
        return 0
    estimates.sort()
    return estimates[len(estimates) // 2]


class MiguClient:
    def __init__(self) -> None:
        self.session = requests.Session()
        self.session.headers.update(
            {"User-Agent": USER_AGENT, "channel": CHANNEL}
        )
        self._lyric_urls: dict[str, str] = {}

    def _search_raw(self, keyword: str, page: int, size: int) -> dict:
        resp = self.session.get(
            SEARCH_URL,
            params={
                "ua": "Android_migu",
                "version": "6.10.0",
                "text": keyword,
                "pageNo": str(page),
                "pageSize": str(size),
                "searchSwitch": '{"song":1}',
            },
            timeout=20,
        )
        resp.raise_for_status()
        return resp.json()

    def _item_to_track(self, item: dict) -> Track | None:
        cid = item.get("contentId")
        cpid = item.get("copyrightId")
        if not cid or not cpid:
            return None
        mid = make_mid(str(cpid), str(cid))
        lyric = item.get("lyricUrl") or item.get("mrcurl")
        if lyric:
            self._lyric_urls[mid] = str(lyric)
        name = item.get("name") or item.get("songName") or "未知"
        artist = _join_names(item.get("singers")) or "未知"
        album = _join_names(item.get("albums"))
        duration = _duration_from_formats(item.get("rateFormats"))
        return Track(
            mid=mid,
            name=name,
            artist=artist,
            album=album,
            vip=_guess_vip(item),
            duration_sec=duration,
        )

    def search(self, keyword: str, page: int = 1, size: int = SEARCH_PAGE_SIZE) -> SearchPage:
        keyword = keyword.strip()
        if not keyword:
            return SearchPage([], keyword, page, size, 0)
        size = max(1, min(size, 30))
        data = self._search_raw(keyword, page, size)
        block = data.get("songResultData") or {}
        items = block.get("result") or []
        try:
            total = int(block.get("totalCount") or 0)
        except (TypeError, ValueError):
            total = 0
        tracks = [t for s in items if (t := self._item_to_track(s))]
        return SearchPage(tracks, keyword, page, size, total)

    def fetch_recommend(self, page: int = 1, size: int = SEARCH_PAGE_SIZE) -> SearchPage:
        page_data = self.search(RECOMMEND_SEARCH_KEYWORD, page, size)
        return SearchPage(
            page_data.tracks,
            RECOMMEND_LIST_LABEL,
            page,
            size,
            page_data.total,
        )

    def get_play_url(self, mid: str) -> str:
        cpid, cid = parse_mid(mid)
        last_info = ""
        for tone in _TONE_FLAGS:
            resp = self.session.get(
                LISTEN_URL,
                params={
                    "toneFlag": tone,
                    "netType": "01",
                    "ua": "Android_migu",
                    "version": "6.10.0",
                    "copyrightId": cpid if cpid != "0" else "0",
                    "contentId": cid,
                    "resourceType": "2",
                    "channel": CHANNEL,
                },
                allow_redirects=False,
                timeout=20,
            )
            loc = resp.headers.get("Location") or ""
            if loc.startswith("http"):
                return loc
            try:
                body = resp.json()
                last_info = str(body.get("info") or body.get("code") or "")
            except ValueError:
                last_info = resp.text[:80]
        msg = last_info or "暂不提供试听地址"
        raise RuntimeError(msg)

    def get_lyric_lrc(self, mid: str) -> str:
        url = self._lyric_urls.get(mid)
        if not url:
            return ""
        try:
            resp = self.session.get(url, timeout=15)
            resp.raise_for_status()
            return resp.text.strip()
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