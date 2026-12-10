"""候選路線：GraphHopper 汽車路線，全部經過禁行機車路段時，再嘗試一條改走平面的路線。

做法：在禁行重疊段的中點放途經點。GraphHopper 的途經點設了 snap_preventions，不會吸附到
橋梁、隧道與快速道路，因此會落在高架正下方的平面道路上，路線被迫改走平面。
免費方案不能用 custom model（flexible mode），一次最多 5 個點，所以途經點最多 3 個。
這招對高架有效，對地下道效果差（途經點吸附到正上方的路口，路線仍可能鑽進地下道），
因此繞路結果仍要重新比對，並捨棄比最短候選長太多的結果。
"""

from __future__ import annotations

import pandas as pd
import requests
import shapely
from pyproj import Transformer

from routerisk import routing
from routerisk.restricted import RestrictedHit, match_restricted
from routerisk.routing import LonLat, Route

MAX_WAYPOINTS = 3            # 免費方案每次最多 5 個點：起點、終點加 3 個途經點
MERGE_GAP_M = 500            # 沿路線相距不到這個距離的禁行段併成一組
MAX_DETOUR_RATIO = 1.5       # 繞路結果比最短候選長超過這個倍數就捨棄
MAX_SOURCES = 2              # 最多拿幾條被標記的路線去試繞路

_TO_TWD97 = Transformer.from_crs("EPSG:4326", "EPSG:3826", always_xy=True)
_TO_WGS84 = Transformer.from_crs("EPSG:3826", "EPSG:4326", always_xy=True)


def _line(route: Route) -> shapely.LineString:
    xs, ys = _TO_TWD97.transform(*zip(*route.coords))
    return shapely.LineString(list(zip(xs, ys)))


def detour_waypoints(route: Route, hit: RestrictedHit) -> list[LonLat]:
    """重疊段依沿路線位置分組，取最長的幾組，各在中點放一個途經點，依行進順序排列。"""
    line = _line(route)
    spans = sorted(tuple(sorted((line.project(shapely.Point(g.coords[0])),
                                 line.project(shapely.Point(g.coords[-1]))))) for g in hit.lines)
    groups: list[list[float]] = []
    for a, b in spans:
        if groups and a - groups[-1][1] < MERGE_GAP_M:
            groups[-1][1] = max(groups[-1][1], b)
        else:
            groups.append([a, b])
    groups = sorted(sorted(groups, key=lambda g: g[0] - g[1])[:MAX_WAYPOINTS])
    points = [line.interpolate((a + b) / 2) for a, b in groups]
    return [tuple(map(float, _TO_WGS84.transform(p.x, p.y))) for p in points]


def get_candidates(start: LonLat, end: LonLat, key: str, restricted: pd.DataFrame,
                   post=requests.post) -> list[Route]:
    routes = routing.fetch_routes(start, end, key, post=post)
    return add_detour(routes, start, end, key, restricted, post)


def add_detour(routes: list[Route], start: LonLat, end: LonLat, key: str, restricted: pd.DataFrame,
               post=requests.post) -> list[Route]:
    """所有路線都被標記禁行時，嘗試加入一條改走平面的路線；沒有找到就原樣回傳。"""
    hits = [match_restricted(r, restricted) for r in routes]
    if not routes or any(not h.flagged for h in hits):
        return routes
    shortest = min(r.distance_m for r in routes)
    order = sorted(range(len(routes)), key=lambda i: hits[i].overlap_m)
    for i in order[:MAX_SOURCES]:
        wps = detour_waypoints(routes[i], hits[i])
        if not wps:
            continue
        found = routing._request([start, *wps, end], key, post, alternatives=False)[:1]
        if not found:
            continue
        detour = found[0]
        if detour.distance_m > shortest * MAX_DETOUR_RATIO or match_restricted(detour, restricted).flagged:
            continue
        if len(routes) >= routing.MAX_ROUTES:
            worst = max(range(len(routes)), key=lambda j: hits[j].overlap_m)
            routes = [r for j, r in enumerate(routes) if j != worst]
        return routes + [detour]
    return routes
