"""网易云音乐接口（仅供个人学习使用）。"""

from __future__ import annotations

import base64
import json
import random
import string
from dataclasses import dataclass
from pathlib import Path

import requests
from Crypto.Cipher import AES

from kuwo_client import SearchPage, Track, _parse_duration_seconds

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)
AES_PRESET = "0CoJUm6Qyw8W8jud"
RSA_PUB = "010001"
RSA_MOD = (
    "00e0b509f6259df8642dbc35662901477df22677ec152b5ff68ace615bb7b725152b3ab17a876aea8a5aa76d2"
    "e417629ec4ee341f56135fccf695280104e0312ecbda92557c93870114af6c9d05c4f7f0c3685b7a46bee255932"
    "575cce10b424d813cfe4875d3e82047b97ddef52741d546b8e289dc6935b3ece0462db0a22b8e7"
)  # noqa: concatenated hex modulus
HOT_PLAYLIST_ID = 3778678
RECOMMEND_LIST_LABEL = "云音乐热歌榜"


@dataclass
class NeteaseTrack(Track):
    """与酷我 Track 字段一致，mid 为歌曲 id。"""


def _random_str(length: int = 16) -> str:
    chars = string.ascii_letters + string.digits
    return "".join(random.choices(chars, k=length))


def _aes_encrypt(text: str, key: str) -> str:
    pad = 16 - len(text) % 16
    text = text + chr(pad) * pad
    cipher = AES.new(key.encode("utf-8"), AES.MODE_CBC, b"0102030405060708")
    return base64.b64encode(cipher.encrypt(text.encode("utf-8"))).decode("utf-8")


def _rsa_encrypt(text: str) -> str:
    text = text[::-1]
    hex_text = text.encode("utf-8").hex()
    sec = pow(int(hex_text, 16), int(RSA_PUB, 16), int(RSA_MOD, 16))
    return format(sec, "x").zfill(256)


def weapi_encrypt(payload: str) -> dict[str, str]:
    nonce = _random_str(16)
    params = _aes_encrypt(_aes_encrypt(payload, AES_PRESET), nonce)
    enc_sec_key = _rsa_encrypt(nonce)
    return {"params": params, "encSecKey": enc_sec_key}


class NeteaseClient:
    def __init__(self) -> None:
        self.session = requests.Session()
        self.session.headers.update(
            {
                "User-Agent": USER_AGENT,
                "Referer": "https://music.163.com/",
            }
        )

    def _post_weapi(self, path: str, payload: dict) -> dict:
        msg = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
        data = weapi_encrypt(msg)
        url = f"https://music.163.com/weapi{path}?csrf_token="
        resp = self.session.post(url, data=data, timeout=20)
        resp.raise_for_status()
        return resp.json()

    @staticmethod
    def _song_to_track(song: dict) -> NeteaseTrack | None:
        sid = song.get("id")
        if sid is None:
            return None
        name = song.get("name") or "未知"
        artists = song.get("ar") or song.get("artists") or []
        artist = "/".join(a.get("name", "") for a in artists if a.get("name")) or "未知"
        album_obj = song.get("al") or song.get("album") or {}
        album = album_obj.get("name") or ""
        fee = song.get("fee", 0)
        vip = fee in (1, 4)
        raw = int(song.get("dt") or song.get("duration") or 0)
        duration = _parse_duration_seconds(raw // 1000 if raw > 1000 else raw)
        return NeteaseTrack(
            mid=str(sid),
            name=name,
            artist=artist,
            album=album,
            vip=vip,
            duration_sec=duration,
        )

    def search(self, keyword: str, page: int = 1, size: int = 30) -> SearchPage:
        keyword = keyword.strip()
        if not keyword:
            return SearchPage([], keyword, page, size, 0)
        size = max(1, min(size, 50))
        offset = (page - 1) * size
        resp = self.session.post(
            "https://music.163.com/api/cloudsearch/pc",
            data={
                "s": keyword,
                "type": 1,
                "limit": size,
                "offset": offset,
            },
            timeout=20,
        )
        resp.raise_for_status()
        result = resp.json().get("result") or {}
        songs = result.get("songs") or []
        total = int(result.get("songCount") or 0)
        tracks = [t for s in songs if (t := self._song_to_track(s))]
        return SearchPage(tracks, keyword, page, size, total)

    def fetch_recommend(self, page: int = 1, size: int = 30) -> SearchPage:
        size = max(1, min(size, 50))
        need = page * size
        resp = self.session.get(
            "https://music.163.com/api/v6/playlist/detail",
            params={"id": HOT_PLAYLIST_ID, "n": need},
            timeout=20,
        )
        resp.raise_for_status()
        playlist = resp.json().get("playlist") or {}
        all_tracks = playlist.get("tracks") or []
        total = int(playlist.get("trackCount") or len(all_tracks))
        start = (page - 1) * size
        chunk = all_tracks[start : start + size]
        tracks = [t for s in chunk if (t := self._song_to_track(s))]
        return SearchPage(tracks, RECOMMEND_LIST_LABEL, page, size, total)

    def get_play_url(self, song_id: str, *, level: str = "exhigh") -> str:
        payload = {
            "ids": f"[{song_id}]",
            "level": level,
            "encodeType": "mp3",
            "csrf_token": "",
        }
        data = self._post_weapi("/song/enhance/player/url/v1", payload)
        items = data.get("data") or []
        if not items:
            raise RuntimeError("无法获取播放地址")
        url = items[0].get("url")
        if not url:
            raise RuntimeError("该曲目可能需会员或暂无版权")
        return url

    def get_lyric_lrc(self, song_id: str) -> str:
        resp = self.session.get(
            "https://music.163.com/api/song/lyric",
            params={"id": song_id, "lv": 1, "kv": 1, "tv": -1},
            timeout=15,
        )
        resp.raise_for_status()
        lrc = (resp.json().get("lrc") or {}).get("lyric") or ""
        return lrc.strip()

    def download_media(self, stream_url: str, dest: Path) -> Path:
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