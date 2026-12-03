"""酷我音乐 Web 接口客户端（仅供个人学习使用）。"""

from __future__ import annotations

import ast
import html
import json
import math
import random
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any
import requests

HM_COOKIE_PREFIX = "Hm_Iuvt_"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)
# 酷我官方热歌榜（wapi，无需登录）
HOT_BANG_ID = 16
RECOMMEND_LIST_LABEL = "酷我热歌榜"


def _config_path() -> Path:
    from app_paths import app_data_dir

    return app_data_dir() / "config.json"


@dataclass
class Track:
    mid: str
    name: str
    artist: str
    album: str
    vip: bool
    duration_sec: int = 0


def _parse_duration_seconds(value: Any) -> int:
    if value is None:
        return 0
    try:
        sec = int(float(value))
        return max(sec, 0)
    except (TypeError, ValueError):
        return 0


@dataclass
class SearchPage:
    tracks: list[Track]
    keyword: str
    page: int
    page_size: int
    total: int

    @property
    def loaded(self) -> int:
        return (self.page - 1) * self.page_size + len(self.tracks)

    @property
    def has_more(self) -> bool:
        if not self.tracks:
            return False
        if self.total <= 0:
            return len(self.tracks) >= self.page_size
        return self.loaded < self.total


def _parse_int_digits(value: str) -> int:
    num = ""
    for ch in value:
        if ch.isdigit():
            num += ch
        else:
            break
    return int(num) if num else 0


def _fold_long_number(value: int) -> str:
    s = str(value)
    if len(s) > 20:
        return f"{value:.16e}"
    return s


def calc_secret(cookie_value: str, cookie_key: str) -> str | None:
    if not cookie_key:
        return None

    n = "".join(str(ord(c)) for c in cookie_key)
    o = len(n) // 5

    def at(pos: int) -> str:
        return n[pos] if 0 <= pos < len(n) else ""

    r = int("".join(at(i * o) for i in range(1, 6)))
    c = len(cookie_key) // 2 + 1
    l = 2**31 - 1
    if r < 2:
        return None

    d = random.randint(0, 99_999_999)
    n += str(d)
    while len(n) > 10:
        n = _fold_long_number(_parse_int_digits(n[:10]) + _parse_int_digits(n[10:]))
    n_val = (r * int(n) + c) % l

    out = ""
    for ch in cookie_value:
        x = ord(ch) ^ math.floor((n_val / l) * 255)
        out += f"{x:02x}"
        n_val = (r * n_val + c) % l

    d_hex = f"{d:08x}"
    return out + d_hex


def normalize_mid(mid: str) -> str:
    mid = str(mid).strip()
    if mid.upper().startswith("MUSIC_"):
        return mid.split("_", 1)[1]
    return mid


class KuwoClient:
    def __init__(self) -> None:
        self.session = requests.Session()
        self.session.headers.update(
            {
                "User-Agent": USER_AGENT,
                "Referer": "https://www.kuwo.cn/",
            }
        )
        self.hm_cookie_name: str | None = None
        self.hm_cookie_value: str | None = None
        self._req_id = self._new_req_id()
        self._load_config()

    def _load_config(self) -> None:
        path = _config_path()
        if not path.exists():
            return
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return
        extra = (data.get("extra_cookie") or "").strip()
        if extra:
            for part in extra.split(";"):
                part = part.strip()
                if "=" in part:
                    k, v = part.split("=", 1)
                    self.session.cookies.set(k.strip(), v.strip(), domain=".kuwo.cn")

    def save_extra_cookie(self, cookie: str) -> None:
        _config_path().write_text(
            json.dumps({"extra_cookie": cookie.strip()}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        self._load_config()
        self.refresh_session()

    def _new_req_id(self) -> str:
        return str(uuid.uuid4())

    def refresh_session(self) -> None:
        urls = (
            "https://www.kuwo.cn/",
            "https://www.kuwo.cn/play_detail/1",
        )
        for url in urls:
            try:
                self.session.get(url, timeout=15)
            except requests.RequestException:
                continue

        for cookie in self.session.cookies:
            if cookie.name.startswith(HM_COOKIE_PREFIX):
                self.hm_cookie_name = cookie.name
                self.hm_cookie_value = cookie.value
                return

        raise RuntimeError(
            "无法从酷我获取会话 Cookie，请检查网络或在设置中粘贴浏览器 Cookie"
        )

    def _auth_headers(self) -> dict[str, str]:
        if not self.hm_cookie_name or not self.hm_cookie_value:
            self.refresh_session()
        secret = calc_secret(self.hm_cookie_value or "", self.hm_cookie_name or "")
        if not secret:
            raise RuntimeError("Secret 计算失败，请刷新会话或更新 Cookie")
        return {
            "Secret": secret,
            "Content-Type": "application/json",
        }

    def _signed_get(self, url: str, *, params: dict[str, Any] | None = None) -> Any:
        if params is None:
            params = {}
        params.setdefault("httpsStatus", "1")
        params["reqId"] = self._req_id
        resp = self.session.get(
            url,
            params=params,
            headers=self._auth_headers(),
            timeout=20,
        )
        resp.raise_for_status()
        return resp.json()

    @staticmethod
    def _parse_legacy_payload(text: str) -> dict:
        text = text.strip()
        if not text:
            return {}
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return ast.literal_eval(text)

    def search(self, keyword: str, page: int = 1, size: int = 30) -> SearchPage:
        keyword = keyword.strip()
        if not keyword:
            return SearchPage([], keyword, page, size, 0)

        pn = max(page - 1, 0)
        resp = self.session.get(
            "https://search.kuwo.cn/r.s",
            params={
                "all": keyword,
                "ft": "music",
                "itemset": "web_2013",
                "client": "kt",
                "pn": pn,
                "rn": size,
                "rformat": "json",
                "encoding": "utf8",
            },
            timeout=20,
        )
        resp.raise_for_status()
        data = self._parse_legacy_payload(resp.text)
        items = data.get("abslist") or []
        try:
            total = int(data.get("TOTAL") or data.get("total") or 0)
        except (TypeError, ValueError):
            total = 0
        tracks: list[Track] = []
        for item in items:
            mid = str(
                item.get("DC_TARGETID")
                or item.get("MUSICRID")
                or item.get("rid")
                or ""
            )
            mid = normalize_mid(mid)
            if not mid:
                continue
            name = html.unescape(
                item.get("SONGNAME") or item.get("NAME") or "未知"
            ).replace("\xa0", " ")
            artist = html.unescape(item.get("ARTIST") or "未知").replace("\xa0", " ")
            album = html.unescape(item.get("ALBUM") or "").replace("\xa0", " ")
            pay_flag = item.get("PAY") or item.get("pay") or item.get("tpay") or 0
            vip = str(pay_flag) not in ("0", "", "false", "False")
            duration = _parse_duration_seconds(
                item.get("DURATION") or item.get("duration")
            )
            tracks.append(
                Track(
                    mid=mid,
                    name=name,
                    artist=artist,
                    album=album,
                    vip=vip,
                    duration_sec=duration,
                )
            )
        return SearchPage(tracks, keyword, page, size, total)

    @staticmethod
    def _track_from_bang_item(item: dict) -> Track | None:
        mid = str(item.get("rid") or item.get("musicrid") or "")
        mid = normalize_mid(mid)
        if not mid:
            return None
        name = html.unescape(item.get("name") or "未知").replace("\xa0", " ")
        artist = html.unescape(item.get("artist") or "未知").replace("\xa0", " ")
        album = html.unescape(item.get("album") or "").replace("\xa0", " ")
        pay_flag = item.get("pay")
        pay_info = item.get("payInfo") or {}
        cannot_play = pay_info.get("cannotOnlinePlay")
        vip = str(pay_flag) not in ("0", "", "false", "False") or bool(
            cannot_play
        )
        duration = _parse_duration_seconds(
            item.get("duration") or item.get("songTimeMinutes")
        )
        return Track(
            mid=mid,
            name=name,
            artist=artist,
            album=album,
            vip=vip,
            duration_sec=duration,
        )

    def fetch_recommend(self, page: int = 1, size: int = 30) -> SearchPage:
        """酷我热歌榜推荐（空搜索时的默认列表）。"""
        size = max(1, min(size, 30))
        resp = self.session.get(
            "https://wapi.kuwo.cn/api/www/bang/bang/musicList",
            params={
                "bangId": HOT_BANG_ID,
                "pn": page,
                "rn": size,
                "httpsStatus": 1,
                "plat": "web_www",
                "reqId": self._new_req_id(),
                "from": "",
            },
            timeout=20,
        )
        resp.raise_for_status()
        payload = resp.json()
        block = payload.get("data") or {}
        items = block.get("musicList") or []
        try:
            total = int(block.get("num") or 300)
        except (TypeError, ValueError):
            total = 300
        tracks: list[Track] = []
        for item in items:
            track = self._track_from_bang_item(item)
            if track:
                tracks.append(track)
        return SearchPage(tracks, RECOMMEND_LIST_LABEL, page, size, total)

    def get_play_url(self, mid: str, br: str = "128kmp3") -> str:
        mid = normalize_mid(mid)
        url = "https://www.kuwo.cn/api/v1/www/music/playUrl"
        data = self._signed_get(
            url,
            params={
                "mid": mid,
                "type": "music",
                "plat": "web_www",
                "br": br,
            },
        )
        stream = (data.get("data") or {}).get("url")
        if stream:
            return stream

        # 备用接口（部分曲目 / 低码率）
        anti = self.session.get(
            "https://antiserver.kuwo.cn/anti.s",
            params={
                "type": "convert_url3",
                "rid": mid,
                "format": "mp3",
            },
            timeout=15,
        )
        anti.raise_for_status()
        anti_data = anti.json()
        if str(anti_data.get("code")) == "200" and anti_data.get("url"):
            return anti_data["url"]

        msg = data.get("msg") or data.get("message") or "该曲目可能需 VIP 或已下架"
        raise RuntimeError(msg)

    def get_lyric_lrc(self, mid: str) -> str:
        mid = normalize_mid(mid)
        url = "https://kuwo.cn/openapi/v1/www/lyric/getlyric"
        data = self._signed_get(url, params={"musicId": mid})
        lyric = (data.get("data") or {}).get("lrclist")
        if isinstance(lyric, list):
            lines = []
            for row in lyric:
                t = float(row.get("time", 0))
                m = int(t // 60)
                s = t % 60
                lines.append(f"[{m:02d}:{s:05.2f}]{row.get('lineLyric', '')}")
            return "\n".join(lines)
        if isinstance(lyric, str):
            return lyric
        return ""

    def download_media(self, stream_url: str, dest: Path) -> Path:
        """将音频拉到本地再播放，避免 Qt 直接播 HTTPS 流时无声。"""
        dest.parent.mkdir(parents=True, exist_ok=True)
        headers = {
            "User-Agent": USER_AGENT,
            "Referer": "https://www.kuwo.cn/",
        }
        with self.session.get(
            stream_url, headers=headers, stream=True, timeout=120
        ) as resp:
            resp.raise_for_status()
            ct = (resp.headers.get("content-type") or "").lower()
            if "text" in ct or "json" in ct:
                raise RuntimeError("下载到的不是音频文件，请换一首或更新 Cookie")
            with dest.open("wb") as f:
                for chunk in resp.iter_content(chunk_size=256 * 1024):
                    if chunk:
                        f.write(chunk)
        if dest.stat().st_size < 1024:
            raise RuntimeError("音频文件过小，下载可能失败")
        return dest