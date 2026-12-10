"""OSM 禁行機車路段：判斷、取出，以及與候選路線比對（設計文件 5.2 節）。"""

from __future__ import annotations

import re
from collections.abc import Mapping
from pathlib import Path

import pandas as pd
import shapely
from pyproj import Transformer

from routerisk.accidents import BBOX

MOTORWAY = {"motorway", "motorway_link"}
TRUNK = {"trunk", "trunk_link"}
MOTORCYCLE_ALLOWED = {"yes", "designated"}


def structure_of(tags: Mapping[str, str]) -> str:
    """路段結構：bridge、tunnel 或 road。標記值存在且不是 no 就算數（viaduct 算 bridge）。"""
    if tags.get("bridge", "no") != "no":
        return "bridge"
    if tags.get("tunnel", "no") != "no":
        return "tunnel"
    return "road"


def is_restricted(tags: Mapping[str, str]) -> str | None:
    """判斷一條 OSM 道路是否禁行機車。

    回傳 "explicit"（OSM 明確標示）、"inferred"（依規則推論）或 None（可通行）。
    符合任一條就算禁行：
      1. motorcycle=no                                   → explicit
      2. motorcycle:conditional 寫明 250 cc 以下禁行，例如 "no @ <=250 cc" → explicit
      3. highway 為 motorway 或 motorway_link           → explicit
      4. highway 為 trunk 或 trunk_link，且 structure_of 不是 road，
         除非 motorcycle 為 yes 或 designated           → inferred
    前三條優先於第四條；motorcycle=yes/designated 只用來排除第四條的推論。
    """
    if tags.get("motorcycle") == "no":
        return "explicit"
    if _conditional_bans_small(tags.get("motorcycle:conditional", "")):
        return "explicit"
    highway = tags.get("highway", "")
    if highway in MOTORWAY:
        return "explicit"
    if (highway in TRUNK and structure_of(tags) != "road"
            and tags.get("motorcycle") not in MOTORCYCLE_ALLOWED):
        return "inferred"
    return None


_CONDITION = re.compile(r"^\s*no\s*@\s*\(?\s*(?:displacement\s*)?(<=?)\s*(\d+)\s*cc", re.I)


def _conditional_bans_small(value: str) -> bool:
    """motorcycle:conditional 是否表示「某排氣量以下禁行」，且門檻至少 250 cc。

    例：「no @ <=250 cc」「no @ (displacement <= 250 cc)」為 True；
    「yes @ (displacement >= 250 cc)」為 False。多個條件以分號分隔，任一符合即可。
    """
    for part in value.split(";"):
        m = _CONDITION.match(part)
        if m and int(m.group(2)) >= 250:
            return True
    return False


_TO_TWD97 = Transformer.from_crs("EPSG:4326", "EPSG:3826", always_xy=True)


def extract_restricted(osm_path: Path, bbox: dict = BBOX) -> pd.DataFrame:
    """從 OSM 檔取出 bbox 內（以第一個節點判斷）的禁行機車路段，座標為 EPSG:3826。

    osmium 只在這裡匯入，畫面程式匯入本模組時不需要它。
    """
    import osmium

    class _RestrictedHandler(osmium.SimpleHandler):
        def __init__(self, bbox: dict):
            super().__init__()
            self.bbox = bbox
            self.rows: list[dict] = []

        def way(self, w):
            tags = {t.k: t.v for t in w.tags}
            if "highway" not in tags:
                return
            reason = is_restricted(tags)
            if reason is None:
                return
            try:
                lonlat = [(n.lon, n.lat) for n in w.nodes]
            except osmium.InvalidLocationError:
                return
            lon0, lat0 = lonlat[0]
            if not (self.bbox["lon"][0] <= lon0 <= self.bbox["lon"][1]
                    and self.bbox["lat"][0] <= lat0 <= self.bbox["lat"][1]):
                return
            if len(lonlat) < 2:
                return
            xs, ys = _TO_TWD97.transform(*zip(*lonlat))
            self.rows.append({
                "osm_id": w.id,
                "name": tags.get("name", ""),
                "highway": tags["highway"],
                "structure": structure_of(tags),
                "reason": reason,
                "wkb": shapely.to_wkb(shapely.LineString(list(zip(xs, ys)))),
            })

    h = _RestrictedHandler(bbox)
    h.apply_file(str(osm_path), locations=True)
    cols = ["osm_id", "name", "highway", "structure", "reason", "wkb"]
    return pd.DataFrame(h.rows, columns=cols)
