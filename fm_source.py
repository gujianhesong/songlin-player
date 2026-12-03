"""FM 广播数据源 — Radio Browser (https://www.radio-browser.info/)"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
import requests

API_ROOT = "https://de1.api.radio-browser.info/json"
USER_AGENT = "KuwoDesktopPlayer/1.0 (desktop; fm-live)"

@dataclass
class FmStation:
    name: str
    url: str
    state: str = ""
    tags: str = ""
    homepage: str = ""
    favicon: str = ""
    bitrate: int = 0
    votes: int = 0


@dataclass
class FmSearchPage:
    stations: list[FmStation]
    offset: int
    limit: int

    @property
    def has_more(self) -> bool:
        return len(self.stations) >= self.limit


class FmRadioClient:
    def __init__(self) -> None:
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": USER_AGENT})

    @staticmethod
    def _to_station(row: dict[str, Any]) -> FmStation | None:
        url = (row.get("url_resolved") or row.get("url") or "").strip()
        if not url or str(row.get("lastcheckok")) != "1":
            return None
        name = (row.get("name") or "未知电台").strip()
        if not name:
            return None
        try:
            bitrate = int(row.get("bitrate") or 0)
        except (TypeError, ValueError):
            bitrate = 0
        try:
            votes = int(row.get("votes") or 0)
        except (TypeError, ValueError):
            votes = 0
        return FmStation(
            name=name,
            url=url,
            state=(row.get("state") or "").strip(),
            tags=(row.get("tags") or "").strip(),
            homepage=(row.get("homepage") or "").strip(),
            favicon=(row.get("favicon") or "").strip(),
            bitrate=bitrate,
            votes=votes,
        )

    def search_popular(self, *, offset: int = 0, limit: int = 40) -> FmSearchPage:
        """中国区热门电台（按收听次数排序）。"""
        return self.search("", tag="", offset=offset, limit=limit)

    def search(
        self,
        keyword: str = "",
        *,
        tag: str = "",
        offset: int = 0,
        limit: int = 40,
    ) -> FmSearchPage:
        limit = max(1, min(limit, 100))
        params: dict[str, str | int] = {
            "countrycode": "cn",
            "limit": limit,
            "offset": offset,
            "hidebroken": "true",
        }
        keyword = keyword.strip()
        tag = tag.strip()
        if keyword:
            params["name"] = keyword
            params["order"] = "votes"
            params["reverse"] = "true"
        elif tag:
            params["tag"] = tag
            params["order"] = "votes"
            params["reverse"] = "true"
        else:
            params["order"] = "clickcount"
            params["reverse"] = "true"

        resp = self.session.get(
            f"{API_ROOT}/stations/search",
            params=params,
            timeout=25,
        )
        resp.raise_for_status()
        rows = resp.json()
        stations: list[FmStation] = []
        seen_urls: set[str] = set()
        for row in rows:
            station = self._to_station(row)
            if not station or station.url in seen_urls:
                continue
            seen_urls.add(station.url)
            stations.append(station)
        return FmSearchPage(stations, offset, limit)