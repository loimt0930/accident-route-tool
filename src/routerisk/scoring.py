"""條件篩選、沿線每公里事故數（第 1 層）與路線排序（設計文件 6.1、6.2 節）。"""

from __future__ import annotations

import pandas as pd
import shapely
from pyproj import Transformer

from routerisk.restricted import RestrictedHit
from routerisk.routing import Route

PERIODS = {"全天": (0, 24), "上午尖峰": (7, 9), "下午尖峰": (17, 19), "夜間": (19, 6)}
WEATHERS = {"全部": None, "晴或陰": {"晴", "陰"}, "雨": {"雨"}}
BUFFER_M = 30
RESTRICTED_TEXT = "含禁行機車路段"
SIMILAR_RATIO = 0.10      # 每公里事故相差不到 10% 時說「相近」，不說誰多誰少

_TO_TWD97 = Transformer.from_crs("EPSG:4326", "EPSG:3826", always_xy=True)


def in_period(hour: pd.Series, period: tuple[int, int]) -> pd.Series:
    """小時是否落在 [start, end)；end < start 時跨午夜。"""
    start, end = period
    if start <= end:
        return (hour >= start) & (hour < end)
    return (hour >= start) | (hour < end)


def filter_accidents(acc: pd.DataFrame, period: tuple[int, int], weather: str) -> pd.DataFrame:
    mask = in_period(acc["時"], period)
    allowed = WEATHERS[weather]
    if allowed is not None:
        mask &= acc["天候"].isin(allowed)
    return acc[mask]


def route_line(route: Route) -> shapely.LineString:
    xs, ys = _TO_TWD97.transform(*zip(*route.coords))
    return shapely.LineString(list(zip(xs, ys)))


def accidents_near(acc: pd.DataFrame, line: shapely.LineString, buffer_m: float = BUFFER_M) -> pd.DataFrame:
    """落在路線兩側 buffer_m 公尺內的事故。"""
    minx, miny, maxx, maxy = line.bounds
    box = acc[acc["x"].between(minx - buffer_m, maxx + buffer_m)
              & acc["y"].between(miny - buffer_m, maxy + buffer_m)]
    if box.empty:
        return box
    inside = shapely.contains_xy(line.buffer(buffer_m), box["x"].to_numpy(), box["y"].to_numpy())
    return box[inside]


def _compare_text(row, fastest) -> str:
    if row["restricted"]:
        return RESTRICTED_TEXT
    if row["route_id"] == fastest["route_id"]:
        return "最快路線"
    d = round((row["_time_s"] - fastest["_time_s"]) / 60)
    time_text = f"比最快路線多 {d} 分鐘" if d >= 1 else "時間與最快路線相差不到 1 分鐘"
    if fastest["_per_km"] == 0:
        return f"{time_text}，每公里事故多 {row['_per_km']:.1f} 起"
    ratio = (row["_per_km"] - fastest["_per_km"]) / fastest["_per_km"]
    if abs(ratio) < SIMILAR_RATIO:
        return f"{time_text}，每公里事故相近"
    word = "少" if ratio <= 0 else "多"
    return f"{time_text}，每公里事故{word} {round(abs(ratio) * 100)}%"


def score_routes(routes: list[Route], hits: list[RestrictedHit], acc: pd.DataFrame,
                 buffer_m: float = BUFFER_M) -> pd.DataFrame:
    rows = []
    for i, (route, hit) in enumerate(zip(routes, hits)):
        near = accidents_near(acc, route_line(route), buffer_m)
        km = route.distance_m / 1000
        rows.append({"route_id": i, "_time_s": route.time_s, "km": round(km, 1),
                     "minutes": round(route.time_s / 60, 1), "n": len(near),
                     "n_a1": int((near["事故類別"] == "A1").sum()) if len(near) else 0,
                     "_per_km": len(near) / km if km else 0.0, "restricted": hit.flagged})
    s = pd.DataFrame(rows)
    s["per_km"] = s["_per_km"].round(1)
    ok = s[~s["restricted"]]
    s["rank"] = pd.array([pd.NA] * len(s), dtype="Int64")
    if not ok.empty:
        ranks = ok["_per_km"].rank(method="first").astype(int)
        s.loc[ranks.index, "rank"] = ranks.to_numpy()
        fastest = ok.loc[ok["_time_s"].idxmin()]
        s["compare"] = [_compare_text(r, fastest) for _, r in s.iterrows()]
    else:
        s["compare"] = RESTRICTED_TEXT
    cols = ["route_id", "km", "minutes", "n", "n_a1", "per_km", "restricted", "rank", "compare"]
    return s[cols]
