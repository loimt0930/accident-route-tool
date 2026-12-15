"""在機車路網上算候選路線（設計文件 6.3 節）。

起訖點先吸附到最近的路段上，再用最短時間路徑找最快路線，接著用懲罰法（把用過的路段時間乘上
PENALTY 再找一次）找出最多 MAX_ROUTES 條彼此不太重疊的路線。路網本身已排除禁行路段，
所以這裡找到的每條路線都可以騎。
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
from pyproj import Transformer
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree

from routerisk.graph import Graph, load_graph
from routerisk.routing import LonLat, Route

ROOT = Path(__file__).resolve().parents[2]
GRAPH_PATH = ROOT / "data" / "processed" / "moto_graph.npz"

PENALTY = 1.4            # 選定或捨棄一條路線後，它用到的路段時間乘上這個係數
MAX_OVERLAP = 0.8        # 與已選路線重疊超過這個比例（長度）就捨棄
MAX_TIME_RATIO = 1.5     # 時間超過最快路線這個倍數就捨棄
MAX_TRIES = 6            # 最多找幾次最短路徑
MAX_ROUTES = 3
FAR_SNAP_M = 300         # 吸附距離超過這個值時提示使用者
SAME_POINT_M = 10.0      # 起訖吸附點距離小於這個值視為同一點（這麼短的行程不必比較）
SNAP_CANDIDATES = 32     # 吸附時檢查最近的幾個折線頂點所屬的路段
ENVIRONMENT = {0: "road", 1: "bridge", 2: "tunnel"}

_TO_TWD97 = Transformer.from_crs("EPSG:4326", "EPSG:3826", always_xy=True)
_TO_WGS84 = Transformer.from_crs("EPSG:3826", "EPSG:4326", always_xy=True)


@dataclass
class Snap:
    edge: int                    # 吸附到的邊
    offset_m: float              # 吸附點從邊的起點 u 沿邊量的距離
    dist_m: float                # 原始點到吸附點的距離
    xy: tuple[float, float]      # 吸附點，TWD97


@lru_cache(maxsize=1)
def load_cached_graph(path: Path = GRAPH_PATH) -> Graph:
    """載入路網，同一個行程只載入一次。"""
    return load_graph(path)


# ---- 每個路網算一次的輔助資料 ----
@dataclass
class _Prep:
    twin: np.ndarray             # 每條邊的反向邊，沒有時為 -1
    tree: cKDTree
    vert_edge: np.ndarray        # 每個折線頂點屬於哪條邊


_PREP: dict[int, tuple[Graph, _Prep]] = {}


def _prep(g: Graph) -> _Prep:
    hit = _PREP.get(id(g))
    if hit is not None and hit[0] is g:
        return hit[1]
    # 反向邊是同一條 way 沿相反方向建的那條邊（forward 相反）。只比 (u, v, way) 不夠：
    # 環狀的單行 way 在兩點切開後，A→B 與 B→A 是兩段不同的路，都是順向
    index = {(int(a), int(b), int(w), bool(f)): i
             for i, (a, b, w, f) in enumerate(zip(g.u, g.v, g.way_id, g.forward))}
    twin = np.array([index.get((int(b), int(a), int(w), not bool(f)), -1)
                     for a, b, w, f in zip(g.u, g.v, g.way_id, g.forward)], dtype=np.int64)
    vert_edge = np.repeat(np.arange(len(g.u)), np.diff(g.geom_ptr))
    p = _Prep(twin=twin, tree=cKDTree(g.geom_xy), vert_edge=vert_edge)
    if len(_PREP) > 8:
        _PREP.clear()
    _PREP[id(g)] = (g, p)
    return p


def _geom(g: Graph, e: int) -> np.ndarray:
    return g.geom_xy[g.geom_ptr[e]:g.geom_ptr[e + 1]]


def _project(pts: np.ndarray, p: np.ndarray) -> tuple[float, float, np.ndarray]:
    """點 p 投影到折線上：回傳（沿線距離, 垂直距離, 投影點）。"""
    a, b = pts[:-1], pts[1:]
    d = b - a
    seg_len2 = (d ** 2).sum(axis=1)
    t = np.where(seg_len2 > 0, ((p - a) * d).sum(axis=1) / np.where(seg_len2 > 0, seg_len2, 1), 0.0)
    t = np.clip(t, 0.0, 1.0)
    proj = a + d * t[:, None]
    dist = np.hypot(*(proj - p).T)
    i = int(dist.argmin())
    seg_len = np.sqrt(seg_len2)
    along = float(seg_len[:i].sum() + seg_len[i] * t[i])
    return along, float(dist[i]), proj[i]


def snap(g: Graph, lonlat: LonLat) -> Snap:
    """把經緯度吸附到最近的路段上。"""
    prep = _prep(g)
    p = np.array(_TO_TWD97.transform(*lonlat))
    k = min(SNAP_CANDIDATES, len(g.geom_xy))
    _, vi = prep.tree.query(p, k=k)
    best: Snap | None = None
    for e in np.unique(prep.vert_edge[np.atleast_1d(vi)]):
        along, dist, proj = _project(_geom(g, int(e)), p)
        if best is None or dist < best.dist_m - 1e-9:
            best = Snap(edge=int(e), offset_m=along, dist_m=dist, xy=(float(proj[0]), float(proj[1])))
    return best


def _sub(pts: np.ndarray, a: float, b: float) -> np.ndarray:
    """折線上沿線距離 a 到 b（a ≤ b）的部分。"""
    seg = np.hypot(*np.diff(pts, axis=0).T)
    cum = np.concatenate([[0.0], np.cumsum(seg)])

    def at(s):
        i = int(np.clip(np.searchsorted(cum, s, side="right") - 1, 0, len(seg) - 1))
        t = 0.0 if seg[i] == 0 else (s - cum[i]) / seg[i]
        return pts[i] + (pts[i + 1] - pts[i]) * np.clip(t, 0, 1)

    inner = pts[(cum > a) & (cum < b)]
    return np.vstack([at(a), inner, at(b)])


# 一段「piece」是 (邊, 起點沿線距離, 終點沿線距離)，距離沿該邊自己的折線方向量
Piece = tuple[int, float, float]


def _start_links(g: Graph, prep: _Prep, s: Snap) -> list[tuple[int, Piece]]:
    """從起點吸附點可以走到的節點：（節點, 走的那一段）。"""
    e, off, L = s.edge, s.offset_m, float(g.length_m[s.edge])
    links = [(int(g.v[e]), (e, off, L))]
    t = int(prep.twin[e])
    if t >= 0:
        links.append((int(g.v[t]), (t, L - off, L)))
    return links


def _end_links(g: Graph, prep: _Prep, s: Snap) -> list[tuple[int, Piece]]:
    """可以走到終點吸附點的節點：（節點, 走的那一段）。"""
    e, off, L = s.edge, s.offset_m, float(g.length_m[s.edge])
    links = [(int(g.u[e]), (e, 0.0, off))]
    t = int(prep.twin[e])
    if t >= 0:
        links.append((int(g.u[t]), (t, 0.0, L - off)))
    return links


def _direct(g: Graph, prep: _Prep, a: Snap, b: Snap) -> Piece | None:
    """起訖點在同一段路上、而且可以直接沿這段路騎到時的那一段。"""
    e, L = a.edge, float(g.length_m[a.edge])
    t = int(prep.twin[e])
    if b.edge == e:
        off_b = b.offset_m
    elif b.edge == t:
        off_b = L - b.offset_m
    else:
        return None
    if off_b > a.offset_m:
        return (e, a.offset_m, off_b)
    if t >= 0 and off_b < a.offset_m:
        return (t, L - a.offset_m, L - off_b)
    return None


def _piece_cost(g: Graph, w: np.ndarray, p: Piece) -> float:
    e, a, b = p
    L = float(g.length_m[e])
    return max(float(w[e]) * (b - a) / L if L > 0 else 0.0, 1e-3)


def _shortest(g: Graph, prep: _Prep, w: np.ndarray, start: Snap, end: Snap) -> list[Piece] | None:
    n = len(g.node_xy)
    S, T = n, n + 1
    order = np.lexsort((w, g.v, g.u))
    keys = g.u[order].astype(np.int64) * (n + 2) + g.v[order]
    first = np.concatenate([[True], keys[1:] != keys[:-1]])
    uniq_edges, uniq_keys = order[first], keys[first]

    extra: dict[tuple[int, int], tuple[float, Piece]] = {}

    def add(a, b, piece):
        c = _piece_cost(g, w, piece)
        if (a, b) not in extra or c < extra[(a, b)][0]:
            extra[(a, b)] = (c, piece)

    for node, piece in _start_links(g, prep, start):
        add(S, node, piece)
    for node, piece in _end_links(g, prep, end):
        add(node, T, piece)
    d = _direct(g, prep, start, end)
    if d is not None:
        add(S, T, d)

    ex_keys = list(extra)
    rows = np.concatenate([g.u[uniq_edges], [a for a, _ in ex_keys]]).astype(np.int64)
    cols = np.concatenate([g.v[uniq_edges], [b for _, b in ex_keys]]).astype(np.int64)
    data = np.concatenate([np.maximum(w[uniq_edges], 1e-3), [extra[k][0] for k in ex_keys]])
    # 同一對節點可能同時有路網的邊和起訖點的虛擬連線，csr_matrix 會把重複項相加，所以先取最小值
    pair = rows * (n + 2) + cols
    o = np.lexsort((data, pair))
    keep = o[np.concatenate([[True], pair[o][1:] != pair[o][:-1]])]
    mat = csr_matrix((data[keep], (rows[keep], cols[keep])), shape=(n + 2, n + 2))
    dist, pred = dijkstra(mat, directed=True, indices=S, return_predecessors=True)
    if not np.isfinite(dist[T]):
        return None

    nodes = [T]
    while nodes[-1] != S:
        nodes.append(int(pred[nodes[-1]]))
    nodes.reverse()
    pieces: list[Piece] = []
    for a, b in zip(nodes[:-1], nodes[1:]):
        k = (a, b)
        net_cost = None
        if a < n and b < n:
            i = int(np.searchsorted(uniq_keys, a * (n + 2) + b))
            e = int(uniq_edges[i])
            net_cost = max(float(w[e]), 1e-3)
        if k in extra and (net_cost is None or extra[k][0] <= net_cost):
            pieces.append(extra[k][1])
        else:
            pieces.append((e, 0.0, float(g.length_m[e])))
    return pieces


def _to_route(g: Graph, pieces: list[Piece]) -> Route:
    xy: list[np.ndarray] = []
    spans: list[tuple[int, int]] = []
    pos = 0
    for e, a, b in pieces:
        seg = _sub(_geom(g, e), a, b)
        if xy:
            seg = seg[1:]
            start = pos - 1
        else:
            start = 0
        xy.append(seg)
        pos += len(seg)
        spans.append((start, pos - 1))
    pts = np.vstack(xy)
    lon, lat = _TO_WGS84.transform(pts[:, 0], pts[:, 1])

    def intervals(values):
        out: list[list] = []
        for (i0, i1), val in zip(spans, values):     # 相鄰兩段共用接點，i0 等於前一段的 i1
            if out and out[-1][2] == val:
                out[-1][1] = i1
            else:
                out.append([i0, i1, val])
        return out

    ways: list[tuple[int, bool]] = []
    for e, _, _ in pieces:
        w = (int(g.way_id[e]), bool(g.forward[e]))
        if not ways or ways[-1] != w:
            ways.append(w)
    length = sum(b - a for _, a, b in pieces)
    secs = sum(float(g.time_s[e]) * (b - a) / float(g.length_m[e]) for e, a, b in pieces)
    return Route(
        coords=[(float(x), float(y)) for x, y in zip(lon, lat)],
        distance_m=float(length),
        time_s=float(secs),
        details={
            "street_name": intervals([str(g.names[g.name_idx[e]]) for e, _, _ in pieces]),
            "road_environment": intervals([ENVIRONMENT[int(g.structure[e])] for e, _, _ in pieces]),
        },
        ways=ways,
    )


def _real_time(g: Graph, pieces: list[Piece]) -> float:
    return sum(float(g.time_s[e]) * (b - a) / float(g.length_m[e]) for e, a, b in pieces)


def _overlap(pieces: list[Piece], chosen_edges: set[int]) -> float:
    total = sum(b - a for _, a, b in pieces)
    shared = sum(b - a for e, a, b in pieces if e in chosen_edges)
    return shared / total if total > 0 else 1.0


def find_routes(g: Graph, start: LonLat, end: LonLat) -> list[Route]:
    """起訖點之間最多 MAX_ROUTES 條機車路線，依時間排序。吸附到同一點或找不到路時回傳空清單。"""
    prep = _prep(g)
    a, b = snap(g, start), snap(g, end)
    if np.hypot(a.xy[0] - b.xy[0], a.xy[1] - b.xy[1]) < SAME_POINT_M:
        return []
    w = g.time_s.astype(np.float64).copy()
    chosen: list[tuple[list[Piece], set[int], float]] = []
    for _ in range(MAX_TRIES):
        pieces = _shortest(g, prep, w, a, b)
        if pieces is None:
            break
        edges = [e for e, _, _ in pieces]
        t = _real_time(g, pieces)
        ok = (not chosen) or (
            t <= MAX_TIME_RATIO * chosen[0][2]
            and all(_overlap(pieces, c[1]) <= MAX_OVERLAP for c in chosen))
        if ok:
            chosen.append((pieces, set(edges), t))
        else:
            w[edges] *= PENALTY          # 捨棄的那次再乘一次
        w[edges] *= PENALTY
        if len(chosen) >= MAX_ROUTES:
            break
    routes = [_to_route(g, p) for p, _, _ in chosen]
    return sorted(routes, key=lambda r: r.time_s)
