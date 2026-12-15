"""雙北機車路網：哪些路可以騎、行車時間怎麼估，以及從 OSM 建出路網（設計文件 6.1 節）。

路網以路口為節點，每條邊是一段可騎的路（只有一個方向），邊上存折線幾何，座標為 TWD97（EPSG:3826）。
osmium 只在 build_graph 內匯入，線上版只需要 load_graph。
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, fields
from pathlib import Path

import numpy as np
import pandas as pd

from routerisk.accidents import BBOX
from routerisk.restricted import apply_override, empty_overrides, is_restricted, structure_of

# ---- 設定：可騎的道路種類與行車時間 ----
SPEED_KMH: dict[str, float] = {          # 沒有 maxspeed 時的預設速度，_link 同主類別
    "trunk": 60, "primary": 50, "secondary": 45, "tertiary": 40,
    "unclassified": 30, "residential": 30, "living_street": 20, "service": 20,
}
URBAN_FACTOR = 0.8                       # 機車市區行駛的折減係數
SIGNAL_DELAY_S = 15                      # 每經過一個號誌節點加的秒數

BLOCKING_ACCESS = {"no", "private"}
MOTORCYCLE_OK = {"yes", "designated"}
ONEWAY_YES = {"yes", "1", "true"}
STRUCTURE_CODE = {"road": 0, "bridge": 1, "tunnel": 2}


def _base_kind(highway: str) -> str:
    return highway[:-5] if highway.endswith("_link") else highway


def _overridden(way_id: int, overrides: pd.DataFrame) -> bool:
    return bool((overrides["osm_way_id"].to_numpy() == way_id).any())


def allowed_directions(tags: Mapping[str, str], way_id: int,
                       overrides: pd.DataFrame) -> tuple[bool, bool]:
    """一條 OSM way 的（順向可騎, 逆向可騎），順向指 way 的節點順序。"""
    highway = tags.get("highway", "")
    kind = _base_kind(highway)
    if kind not in SPEED_KMH or (highway == "service" and not tags.get("name")):
        return False, False
    if tags.get("motorcycle") not in MOTORCYCLE_OK and any(
            tags.get(k) in BLOCKING_ACCESS for k in ("access", "vehicle", "motor_vehicle")):
        return False, False

    reason, direction = is_restricted(tags), "both"
    if _overridden(way_id, overrides):
        reason, direction = apply_override(way_id, reason, overrides)

    oneway = tags.get("oneway", "")
    if oneway == "-1":
        fwd, back = False, True
    elif oneway in ONEWAY_YES or tags.get("junction") in ("roundabout", "circular"):
        fwd, back = True, False
    elif oneway == "reversible":
        fwd, back = False, False
    else:
        fwd, back = True, True

    if reason is not None:
        if direction in ("both", "forward"):
            fwd = False
        if direction in ("both", "backward"):
            back = False
    return fwd, back


_MAXSPEED = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*(?:km/h|kmh)?\s*$")


def speed_kmh(tags: Mapping[str, str]) -> float:
    """機車在這條路的估計速度：有 maxspeed 用它，否則用 SPEED_KMH，再乘 URBAN_FACTOR。"""
    base = SPEED_KMH.get(_base_kind(tags.get("highway", "")), 30.0)
    m = _MAXSPEED.match(tags.get("maxspeed", ""))
    if m and float(m.group(1)) > 0:
        base = float(m.group(1))
    return float(base) * URBAN_FACTOR


@dataclass
class Graph:
    node_xy: np.ndarray      # (n, 2) float64，TWD97
    u: np.ndarray            # (m,) int32，起點節點
    v: np.ndarray            # (m,) int32，終點節點
    length_m: np.ndarray     # (m,) float32
    time_s: np.ndarray       # (m,) float32，含號誌延滯
    way_id: np.ndarray       # (m,) int64
    forward: np.ndarray      # (m,) bool，邊方向與 way 節點順序相同
    name_idx: np.ndarray     # (m,) int32，指向 names
    names: np.ndarray        # (k,) str，"" 表示沒有名稱
    structure: np.ndarray    # (m,) int8，0 road、1 bridge、2 tunnel
    geom_ptr: np.ndarray     # (m+1,) int32
    geom_xy: np.ndarray      # (p, 2) float64，每條邊的折線，從 u 到 v（float32 在 TWD97 只有約 0.25 公尺精度）


def save_graph(g: Graph, path: Path) -> None:
    np.savez_compressed(path, **{f.name: getattr(g, f.name) for f in fields(Graph)})


def load_graph(path: Path) -> Graph:
    with np.load(path, allow_pickle=False) as z:
        return Graph(**{f.name: z[f.name] for f in fields(Graph)})


def build_graph(osm_path: Path, bbox: dict = BBOX, overrides: pd.DataFrame | None = None) -> Graph:
    """從 OSM 檔建出機車路網，只保留最大的強連通分量。"""
    import osmium
    from pyproj import Transformer
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    overrides = empty_overrides() if overrides is None else overrides
    lon0, lon1 = bbox["lon"]
    lat0, lat1 = bbox["lat"]

    class _Handler(osmium.SimpleHandler):
        def __init__(self):
            super().__init__()
            self.signals: set[int] = set()
            self.ways: list[tuple] = []        # (way_id, refs, lonlat, fwd, back, speed, name, structure)
            self.use: dict[int, int] = {}

        def node(self, n):
            if n.tags.get("highway") == "traffic_signals":
                self.signals.add(n.id)

        def way(self, w):
            tags = {t.k: t.v for t in w.tags}
            if "highway" not in tags:
                return
            fwd, back = allowed_directions(tags, w.id, overrides)
            if not (fwd or back):
                return
            try:
                refs = [n.ref for n in w.nodes]
                lonlat = [(n.lon, n.lat) for n in w.nodes]
            except osmium.InvalidLocationError:
                return
            if len(refs) < 2 or not any(lon0 <= x <= lon1 and lat0 <= y <= lat1 for x, y in lonlat):
                return
            self.ways.append((w.id, refs, lonlat, fwd, back, speed_kmh(tags),
                              tags.get("name", ""), STRUCTURE_CODE[structure_of(tags)]))
            for i, r in enumerate(refs):
                # 端點算兩次，確保一定成為節點
                self.use[r] = self.use.get(r, 0) + (2 if i in (0, len(refs) - 1) else 1)

    h = _Handler()
    h.apply_file(str(osm_path), locations=True)
    to_twd97 = Transformer.from_crs("EPSG:4326", "EPSG:3826", always_xy=True)

    node_index: dict[int, int] = {}
    node_xy: list[tuple[float, float]] = []
    names: dict[str, int] = {}
    e_u, e_v, e_len, e_time, e_way, e_fwd, e_name, e_struct = ([] for _ in range(8))
    geoms: list[np.ndarray] = []

    def nid(ref: int, xy) -> int:
        if ref not in node_index:
            node_index[ref] = len(node_xy)
            node_xy.append(xy)
        return node_index[ref]

    for way_id, refs, lonlat, fwd, back, spd, name, struct in h.ways:
        xs, ys = to_twd97.transform(*zip(*lonlat))
        pts = np.column_stack([xs, ys])
        name_i = names.setdefault(name, len(names))
        start = 0
        for i in range(1, len(refs)):
            if h.use[refs[i]] < 2 and i != len(refs) - 1:
                continue
            seg = pts[start:i + 1]
            seg_refs = refs[start:i + 1]
            length = float(np.hypot(*np.diff(seg, axis=0).T).sum())
            if length > 0:
                a, b = nid(seg_refs[0], tuple(seg[0])), nid(seg_refs[-1], tuple(seg[-1]))
                travel = length / (spd / 3.6)
                for ok, is_fwd in ((fwd, True), (back, False)):
                    if not ok:
                        continue
                    passed = seg_refs[1:] if is_fwd else seg_refs[:-1]
                    delay = SIGNAL_DELAY_S * sum(r in h.signals for r in passed)
                    e_u.append(a if is_fwd else b)
                    e_v.append(b if is_fwd else a)
                    e_len.append(length)
                    e_time.append(travel + delay)
                    e_way.append(way_id)
                    e_fwd.append(is_fwd)
                    e_name.append(name_i)
                    e_struct.append(struct)
                    geoms.append(seg if is_fwd else seg[::-1])
            start = i

    n = len(node_xy)
    u = np.asarray(e_u, dtype=np.int32)
    v = np.asarray(e_v, dtype=np.int32)
    adj = coo_matrix((np.ones(len(u)), (u, v)), shape=(n, n)).tocsr()
    _, labels = connected_components(adj, directed=True, connection="strong")
    keep_label = np.bincount(labels).argmax()
    keep_node = labels == keep_label
    keep_edge = keep_node[u] & keep_node[v]
    new_id = np.cumsum(keep_node) - 1

    kept_geoms = [geoms[i] for i in np.flatnonzero(keep_edge)]
    ptr = np.zeros(len(kept_geoms) + 1, dtype=np.int32)
    ptr[1:] = np.cumsum([len(gm) for gm in kept_geoms])
    name_list = np.array(sorted(names, key=names.get), dtype=str)
    return Graph(
        node_xy=np.asarray(node_xy, dtype=np.float64)[keep_node],
        u=new_id[u[keep_edge]].astype(np.int32),
        v=new_id[v[keep_edge]].astype(np.int32),
        length_m=np.asarray(e_len, dtype=np.float32)[keep_edge],
        time_s=np.asarray(e_time, dtype=np.float32)[keep_edge],
        way_id=np.asarray(e_way, dtype=np.int64)[keep_edge],
        forward=np.asarray(e_fwd, dtype=bool)[keep_edge],
        name_idx=np.asarray(e_name, dtype=np.int32)[keep_edge],
        names=name_list,
        structure=np.asarray(e_struct, dtype=np.int8)[keep_edge],
        geom_ptr=ptr,
        geom_xy=(np.concatenate(kept_geoms).astype(np.float64) if kept_geoms
                 else np.zeros((0, 2), np.float64)),
    )
