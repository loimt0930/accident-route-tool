"""常用地點與路線快取位置（設計文件第 9 節）。

座標放在校門口或車站出入口外的道路上，讓 GraphHopper 吸附到外面的道路，
而不是校園或車站內部的通道。來源是 OSM 的出入口節點，見 docs/validation.md。
"""

from __future__ import annotations

import os
from pathlib import Path

from routerisk.routing import LonLat, cache_path

ROOT = Path(__file__).resolve().parents[2]

PLACES: dict[str, LonLat] = {
    "臺大正門": (121.53342, 25.01740),
    "臺北車站": (121.51502, 25.04500),     # 館前路北端；站前忠孝西路的引道車道禁行機車，不能放在那裡
    "松山車站": (121.57790, 25.04870),
    "板橋車站": (121.46371, 25.01510),
    "西門町": (121.50772, 25.04253),
    "市政府站": (121.56514, 25.04080),
    "南港車站": (121.60700, 25.05230),
    "內湖科學園區": (121.57510, 25.08020),
    "新莊副都心": (121.44579, 25.05921),
    "頂溪站": (121.51565, 25.01400),
}

DEMO_PAIRS: list[tuple[str, str]] = [("臺大正門", "臺北車站"), ("臺大正門", "松山車站"),
                                     ("板橋車站", "臺北車站")]


def cache_dir() -> Path:
    env = os.environ.get("ROUTERISK_CACHE_DIR")
    return Path(env) if env else ROOT / "data" / "route_cache"


def cached_destinations(start_name: str) -> list[str]:
    """從這個起點出發、已經有路線快取的終點，依 PLACES 的順序。"""
    start = PLACES[start_name]
    return [n for n, p in PLACES.items() if n != start_name and cache_path(cache_dir(), start, p).exists()]
