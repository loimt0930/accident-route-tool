"""地名與地址搜尋：Photon（photon.komoot.io，OpenStreetMap 資料，不需金鑰）。

search() 給搜尋框的建議清單用；網路失敗時丟 GeocodeError，介面再退回常用地點（suggest()）。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
import time
from functools import lru_cache
from typing import Callable

import requests

from routerisk.accidents import BBOX
from routerisk.places import PLACES
from routerisk.routing import LonLat

PHOTON_URL = "https://photon.komoot.io/api/"
USER_AGENT = "accident-route-tool (course project)"
TIMEOUT_S = 3
MAX_RESULTS = 8
FETCH_LIMIT = 15                      # 合併、去重之前多拿一些
COOLDOWN_S = 60                       # 查詢失敗後暫停的秒數，期間直接回報失敗，不再等逾時
_down_until = 0.0
LOW_PRIORITY = {"highway:bus_stop", "highway:platform", "public_transport:platform",
                "amenity:bicycle_rental"}   # 公車站與 YouBike 站排在地標與道路之後
HOUSE_NUMBER = re.compile(r"\d+(之\d+)?號.*$")
ADMIN_PREFIX = re.compile(r"^(臺北市|台北市|新北市)?(\S{1,3}?區)?")
COMMON_KIND = "常用地點"


class GeocodeError(Exception):
    """搜尋服務失敗、逾時或回傳格式不對。"""


@dataclass(frozen=True)
class Place:
    label: str          # 例如「臺大檔案館（中正區）」
    lonlat: LonLat
    kind: str           # OSM 的 key:value；常用地點是「常用地點」


def common_places() -> list[Place]:
    return [Place(name, lonlat, COMMON_KIND) for name, lonlat in PLACES.items()]


def _in_bbox(lon: float, lat: float) -> bool:
    return BBOX["lon"][0] <= lon <= BBOX["lon"][1] and BBOX["lat"][0] <= lat <= BBOX["lat"][1]


def _label(props: dict) -> str | None:
    name = props.get("name")
    if not name and props.get("street"):
        name = props["street"] + (f"{props['housenumber']}號" if props.get("housenumber") else "")
    if not name:
        return None
    area = props.get("district") or props.get("city") or props.get("county")
    return f"{name}（{area}）" if area else name


def _variants(query: str) -> list[str]:
    """OSM 名稱「台」「臺」都有，Photon 不會互通，兩種都查。"""
    out = [query]
    for a, b in (("台", "臺"), ("臺", "台")):
        if a in query:
            out.append(query.replace(a, b))
            break
    return out


def _fetch(query: str, get: Callable) -> list[tuple[int, str, Place]]:
    params = {"q": query, "limit": FETCH_LIMIT,
              "bbox": f"{BBOX['lon'][0]},{BBOX['lat'][0]},{BBOX['lon'][1]},{BBOX['lat'][1]}"}
    try:
        resp = get(PHOTON_URL, params=params, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT_S)
        resp.raise_for_status()
        features = resp.json()["features"]
    except (requests.RequestException, ValueError, KeyError, TypeError) as e:
        raise GeocodeError(str(e)) from e
    rows = []
    for f in features:
        try:
            lon, lat = (float(v) for v in f["geometry"]["coordinates"][:2])
            props = f["properties"]
        except (KeyError, TypeError, ValueError):
            continue
        label = _label(props)
        if label is None or not _in_bbox(lon, lat):
            continue
        kind = f"{props.get('osm_key', '')}:{props.get('osm_value', '')}"
        rows.append((1 if kind in LOW_PRIORITY else 0, label, Place(label, (lon, lat), kind)))
    return rows


def _fetch_all(queries: list[str], get: Callable) -> list[tuple[int, str, Place]]:
    """依序查每個寫法，其中一個失敗時保留其他的結果；全部失敗才丟 GeocodeError。"""
    rows, errors = [], []
    for q in queries:
        try:
            rows += _fetch(q, get)
        except GeocodeError as e:
            errors.append(e)
    if len(errors) == len(queries):
        raise errors[0]
    return rows


def _search(query: str, get: Callable) -> tuple[Place, ...]:
    rows = _fetch_all(_variants(query), get)
    if not rows and HOUSE_NUMBER.search(query):
        # 門牌常查不到：去掉門牌與行政區前綴，退一步找那條路
        road = ADMIN_PREFIX.sub("", HOUSE_NUMBER.sub("", query)).strip()
        if road and road != query:
            rows += _fetch_all(_variants(road), get)
    rows.sort(key=lambda r: r[0])            # 穩定排序：同優先順序保持 Photon 的相關度順序
    seen, out = set(), []
    for _, label, place in rows:
        if label not in seen:
            seen.add(label)
            out.append(place)
    return tuple(out[:MAX_RESULTS])


@lru_cache(maxsize=512)
def _search_cached(query: str) -> tuple[Place, ...]:
    return _search(query, requests.get)


def search(query: str, get: Callable = requests.get) -> list[Place]:
    """空字串回傳常用地點；否則查 Photon，限雙北範圍，最多 8 筆。失敗丟 GeocodeError（不快取），之後 COOLDOWN_S 秒內不再查。"""
    global _down_until
    query = query.strip()
    if not query:
        return common_places()
    if time.monotonic() < _down_until:
        raise GeocodeError("地址搜尋暫停中")
    try:
        if get is requests.get:
            return list(_search_cached(query))
        return list(_search(query, get))
    except GeocodeError:
        _down_until = time.monotonic() + COOLDOWN_S   # 全站共用：一個人遇到失敗，其他人也先不查
        raise


def suggest(query: str, search_fn: Callable[[str], list[Place]] = search) -> tuple[list[Place], str]:
    """搜尋框用：回傳（建議清單, 狀態）。狀態是 ok、empty（查無結果）或 failed（服務失敗）；
    後兩種退回常用地點，頁面不出錯。"""
    try:
        places = search_fn(query)
    except GeocodeError:
        return common_places(), "failed"
    if not places:
        return common_places(), "empty"
    return places, "ok"
