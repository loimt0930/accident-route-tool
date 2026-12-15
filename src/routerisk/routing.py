"""GraphHopper 路線：呼叫、回應解析、途經點補路線、JSON 快取（設計文件 5.2、9 節）。"""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field
from pathlib import Path

import requests
from pyproj import Transformer

URL = "https://graphhopper.com/api/1/route"
DETAILS = ["road_class", "street_name", "road_environment"]
MAX_ROUTES = 3
OFFSET_M = 500
DUPLICATE_TOLERANCE = 0.01     # 距離相差 1% 以內視為同一條路線
TIMEOUT_S = 30
# 起訖點與途經點不吸附到這些路段上，途經點才會落在高架正下方的平面道路
SNAP_PREVENTIONS = ["motorway", "trunk", "tunnel", "bridge", "ferry"]

LonLat = tuple[float, float]

# 最近一次回應的 X-RateLimit-Remaining，給建置快取的腳本判斷何時停下
last_remaining: int | None = None

_TO_TWD97 = Transformer.from_crs("EPSG:4326", "EPSG:3826", always_xy=True)
_TO_WGS84 = Transformer.from_crs("EPSG:3826", "EPSG:4326", always_xy=True)


@dataclass
class Route:
    coords: list[LonLat]              # GraphHopper 原始座標，[lon, lat]
    distance_m: float
    time_s: float
    details: dict[str, list[list]]    # 各 detail 為 [from_idx, to_idx, value]
    ways: list[tuple[int, bool]] = field(default_factory=list)   # 經過的 OSM way 與是否順向


class GraphHopperError(Exception):
    """路線服務失敗：HTTP 錯誤、逾時或連線錯誤。"""


def parse_paths(resp_json: dict) -> list[Route]:
    return [
        Route(
            coords=[(c[0], c[1]) for c in p["points"]["coordinates"]],
            distance_m=float(p["distance"]),
            time_s=p["time"] / 1000,
            details=p.get("details", {}),
        )
        for p in resp_json.get("paths", [])
    ]


def offset_waypoints(start: LonLat, end: LonLat, offset_m: float = OFFSET_M) -> tuple[LonLat, LonLat]:
    """起訖連線中點兩側、沿垂直方向各偏移 offset_m 的兩個點。"""
    (x1, y1), (x2, y2) = _TO_TWD97.transform(*start), _TO_TWD97.transform(*end)
    mx, my = (x1 + x2) / 2, (y1 + y2) / 2
    dx, dy = x2 - x1, y2 - y1
    length = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / length, dx / length
    return (_TO_WGS84.transform(mx + nx * offset_m, my + ny * offset_m),
            _TO_WGS84.transform(mx - nx * offset_m, my - ny * offset_m))


def _request(points: list[LonLat], key: str, post, alternatives: bool) -> list[Route]:
    global last_remaining
    body = {"points": [list(p) for p in points], "profile": "car",
            "points_encoded": False, "details": DETAILS, "snap_preventions": SNAP_PREVENTIONS}
    if alternatives:
        body["algorithm"] = "alternative_route"
        body["alternative_route.max_paths"] = MAX_ROUTES
    try:
        r = post(URL, params={"key": key}, json=body, timeout=TIMEOUT_S)
    except requests.RequestException as e:
        raise GraphHopperError(f"連線失敗：{type(e).__name__}") from e
    remaining = r.headers.get("X-RateLimit-Remaining")
    if remaining is not None and str(remaining).isdigit():
        last_remaining = int(remaining)
    if r.status_code != 200:
        try:
            message = r.json().get("message", "")
        except ValueError:
            message = ""
        raise GraphHopperError(f"HTTP {r.status_code}：{message}")
    return parse_paths(r.json())


def _is_duplicate(route: Route, kept: list[Route]) -> bool:
    return any(abs(route.distance_m - k.distance_m) <= DUPLICATE_TOLERANCE * k.distance_m for k in kept)


def fetch_routes(start: LonLat, end: LonLat, key: str, post=requests.post) -> list[Route]:
    """要最多三條替代路線；少於兩條時，用中點兩側的途經點各補一條。"""
    routes = _request([start, end], key, post, alternatives=True)[:MAX_ROUTES]
    if len(routes) < 2:
        for wp in offset_waypoints(start, end):
            for r in _request([start, wp, end], key, post, alternatives=False)[:1]:
                if not _is_duplicate(r, routes) and len(routes) < MAX_ROUTES:
                    routes.append(r)
    return routes


def cache_path(cache_dir: Path, start: LonLat, end: LonLat) -> Path:
    (lon1, lat1), (lon2, lat2) = start, end
    return Path(cache_dir) / f"{lon1:.5f}_{lat1:.5f}__{lon2:.5f}_{lat2:.5f}.json"


def load_cached(cache_dir: Path, start: LonLat, end: LonLat) -> list[Route] | None:
    path = cache_path(cache_dir, start, end)
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    return [Route([tuple(c) for c in d["coords"]], d["distance_m"], d["time_s"], d["details"]) for d in data]


def save_cached(cache_dir: Path, start: LonLat, end: LonLat, routes: list[Route]) -> None:
    path = cache_path(cache_dir, start, end)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps([asdict(r) for r in routes], ensure_ascii=False), encoding="utf-8")
