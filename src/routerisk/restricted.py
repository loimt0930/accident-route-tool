"""OSM 禁行機車路段：判斷、取出，以及與候選路線比對（設計文件 5.2 節）。"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd
import shapely
from pyproj import Transformer

from routerisk.accidents import BBOX
from routerisk.routing import Route

MOTORWAY = {"motorway", "motorway_link"}
TRUNK = {"trunk", "trunk_link"}
MOTORCYCLE_ALLOWED = {"yes", "designated"}
MIN_OVERLAP_M = 50
MATCH_BUFFER_M = 10

ROOT = Path(__file__).resolve().parents[2]
OVERRIDES_PATH = ROOT / "data" / "restricted_overrides.csv"
OVERRIDE_COLS = ["osm_way_id", "action", "direction", "reason", "source", "checked"]
ACTIONS = {"ban", "allow"}
DIRECTIONS = {"both", "forward", "backward"}


def load_overrides(path: Path = OVERRIDES_PATH) -> pd.DataFrame:
    """讀禁行修正清單。action 為 ban 或 allow，direction 為 both、forward、backward（相對 way 的節點順序）。"""
    df = pd.read_csv(path, dtype={"osm_way_id": "int64"}, keep_default_na=False)
    missing = set(OVERRIDE_COLS) - set(df.columns)
    if missing:
        raise ValueError(f"修正清單缺少欄位：{sorted(missing)}")
    bad = set(df["action"]) - ACTIONS
    if bad:
        raise ValueError(f"修正清單的 action 只能是 ban 或 allow：{sorted(bad)}")
    bad = set(df["direction"]) - DIRECTIONS
    if bad:
        raise ValueError(f"修正清單的 direction 只能是 both、forward、backward：{sorted(bad)}")
    if not df["osm_way_id"].is_unique:
        raise ValueError("修正清單有重複的 osm_way_id")
    return df[OVERRIDE_COLS]


def empty_overrides() -> pd.DataFrame:
    return pd.DataFrame({c: pd.Series(dtype="int64" if c == "osm_way_id" else "object")
                         for c in OVERRIDE_COLS})


def apply_override(way_id: int, reason: str | None, overrides: pd.DataFrame) -> tuple[str | None, str]:
    """把修正清單套到一條 way 的禁行判斷上，回傳（禁行原因或 None, 禁行方向）。

    ban：不論原規則，這條 way 在指定方向禁行，原因記為 explicit（官方資料）。
    allow：這條 way 不禁行。沒有列在清單的 way 照原規則，方向為 both。
    """
    hit = overrides[overrides["osm_way_id"] == way_id]
    if hit.empty:
        return reason, "both"
    row = hit.iloc[0]
    if row["action"] == "allow":
        return None, "both"
    return "explicit", row["direction"]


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
      2. motorcycle:conditional 寫明 250 cc 以下禁行（"no @ <=250 cc"），
         或只准 250 cc 以上通行（"yes @ (displacement >= 250 cc)"，例如華翠大橋） → explicit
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


_BAN_BELOW = re.compile(r"^\s*no\s*@\s*\(?\s*(?:displacement\s*)?<=?\s*(\d+)\s*cc", re.I)
_ALLOW_ABOVE = re.compile(r"^\s*yes\s*@\s*\(?\s*(?:displacement\s*)?>=?\s*(\d+)\s*cc", re.I)


def _conditional_bans_small(value: str) -> bool:
    """motorcycle:conditional 是否表示一般機車（250 cc 以下）不能通行。

    兩種寫法都算：「no @ <=250 cc」（某排氣量以下禁行），以及「yes @ (displacement >= 250 cc)」
    （只准某排氣量以上通行，門檻以下自然不准）。門檻要至少 250 cc；多個條件以分號分隔，任一符合即可。
    """
    for part in value.split(";"):
        m = _BAN_BELOW.match(part) or _ALLOW_ABOVE.match(part)
        if m and int(m.group(1)) >= 250:
            return True
    return False


_TO_TWD97 = Transformer.from_crs("EPSG:4326", "EPSG:3826", always_xy=True)


def extract_restricted(osm_path: Path, bbox: dict = BBOX,
                       overrides: pd.DataFrame | None = None) -> pd.DataFrame:
    """從 OSM 檔取出 bbox 內（以第一個節點判斷）的禁行機車路段，座標為 EPSG:3826。

    overrides 為修正清單（見 load_overrides），direction 欄記錄禁行方向。

    osmium 只在這裡匯入，畫面程式匯入本模組時不需要它。
    """
    import osmium

    class _RestrictedHandler(osmium.SimpleHandler):
        def __init__(self, bbox: dict, overrides: pd.DataFrame):
            super().__init__()
            self.bbox = bbox
            self.overrides = overrides
            self.override_ids = set(overrides["osm_way_id"].tolist())
            self.rows: list[dict] = []

        def way(self, w):
            tags = {t.k: t.v for t in w.tags}
            if "highway" not in tags:
                return
            reason, direction = is_restricted(tags), "both"
            if w.id in self.override_ids:
                reason, direction = apply_override(w.id, reason, self.overrides)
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
                "direction": direction,
                "wkb": shapely.to_wkb(shapely.LineString(list(zip(xs, ys)))),
            })

    h = _RestrictedHandler(bbox, empty_overrides() if overrides is None else overrides)
    h.apply_file(str(osm_path), locations=True)
    cols = ["osm_id", "name", "highway", "structure", "reason", "direction", "wkb"]
    return pd.DataFrame(h.rows, columns=cols)


@dataclass
class Piece:
    line: shapely.LineString     # EPSG:3826
    street: str                  # 沒有名稱時是 ""
    structure: str               # "bridge" | "tunnel" | "road"


@dataclass
class RestrictedHit:
    overlap_m: float = 0.0
    lines: list = field(default_factory=list)      # 重疊部分，EPSG:3826 LineString
    names: list[str] = field(default_factory=list)  # 重疊到的禁行路段名稱，去重

    @property
    def flagged(self) -> bool:
        return self.overlap_m > MIN_OVERLAP_M


def _value_at(intervals: list[list], i: int, j: int, default):
    for a, b, v in intervals:
        if a <= i and j <= b:
            return v
    return default


def _structure_of_env(env) -> str:
    return env if env in ("bridge", "tunnel") else "road"


def route_pieces(route: Route) -> list[Piece]:
    """依 street_name 與 road_environment 的區間交集把路線切段，相鄰同屬性的段合併。"""
    streets = route.details.get("street_name", [])
    envs = route.details.get("road_environment", [])
    cuts = sorted({0, len(route.coords) - 1} | {k for a, b, _ in streets + envs for k in (a, b)})
    xs, ys = _TO_TWD97.transform(*zip(*route.coords))
    xy = list(zip(xs, ys))
    pieces: list[Piece] = []
    for i, j in zip(cuts, cuts[1:]):
        if j <= i:
            continue
        street = _value_at(streets, i, j, "") or ""
        structure = _structure_of_env(_value_at(envs, i, j, "road"))
        seg = xy[i:j + 1]
        if pieces and pieces[-1].street == street and pieces[-1].structure == structure:
            pieces[-1].line = shapely.LineString(list(pieces[-1].line.coords) + seg[1:])
        else:
            pieces.append(Piece(shapely.LineString(seg), street, structure))
    return pieces


def _names_compatible(a: str, b: str) -> bool:
    return not a or not b or a == b


def _parts(geom) -> list:
    if geom.is_empty:
        return []
    if geom.geom_type == "LineString":
        return [geom]
    return [g for g in getattr(geom, "geoms", []) if g.geom_type == "LineString" and not g.is_empty]


def match_restricted(route: Route, restricted: pd.DataFrame) -> RestrictedHit:
    """計算路線與禁行路段的重疊長度。結構相同且名稱不衝突（相同或一方為空）才計入。"""
    hit = RestrictedHit()
    if restricted.empty:
        return hit
    ways = shapely.from_wkb(restricted["wkb"].to_numpy())
    tree = shapely.STRtree(ways)
    names = restricted["name"].fillna("").to_numpy()
    structures = restricted["structure"].to_numpy()
    seen: list[str] = []
    for piece in route_pieces(route):
        cand = tree.query(piece.line.buffer(MATCH_BUFFER_M))
        ok = [k for k in cand
              if structures[k] == piece.structure and _names_compatible(piece.street, names[k])]
        if not ok:
            continue
        zone = shapely.union_all([ways[k].buffer(MATCH_BUFFER_M) for k in ok])
        overlap = piece.line.intersection(zone)
        if overlap.length == 0:
            continue
        hit.overlap_m += overlap.length
        hit.lines.extend(_parts(overlap))
        for k in ok:
            if names[k] and names[k] not in seen and piece.line.intersects(ways[k].buffer(MATCH_BUFFER_M)):
                seen.append(names[k])
    hit.names = seen
    return hit


def restricted_near(restricted: pd.DataFrame, lines: list, margin_m: float = 300) -> list:
    """路線（TWD97 LineString）兩側 margin_m 公尺內的禁行機車路段，給地圖畫出路線避開了哪些路。"""
    if not lines or restricted.empty:
        return []
    geoms = shapely.from_wkb(restricted["wkb"].to_numpy())
    area = shapely.union_all([ln.buffer(margin_m) for ln in lines])
    hit = shapely.STRtree(geoms).query(area, predicate="intersects")
    parts = []
    for g in geoms[np.sort(hit)]:
        parts.extend(_parts(g))
    return parts
