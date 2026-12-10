"""沿線事故熱點（第 2 層，設計文件 6.3 節）。

做法：把沿線事故投影到路線上，找出 WINDOW_M 公尺內事故最多的一段，取出後再找下一段，
最多 TOP_N 段，每段至少 MIN_COUNT 起。原本用 DBSCAN（半徑 100 公尺、至少 5 起），
驗證時發現事故密集的路段會連鎖成 1.5 到 2.6 公里長的一群，中心點沒有意義，
因此改成固定長度的視窗，長度 200 公尺等於原本半徑 100 公尺的直徑。
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np
import pandas as pd
import shapely
from pyproj import Transformer

from routerisk.scoring import PERIODS, in_period

WINDOW_M, MIN_COUNT, TOP_N = 200, 5, 5
UNINFORMATIVE_CAUSES = {
    "尚未發現肇事因素",
    "相關跡證不足且無具體影像紀錄，當事人各執一詞，經分析後無法釐清肇事原因",
}
UNINFORMATIVE_TYPES = {"其他"}
PERIOD_BUCKETS = ["上午尖峰", "下午尖峰", "夜間", "其他時段"]

_TO_WGS84 = Transformer.from_crs("EPSG:3826", "EPSG:4326", always_xy=True)


@dataclass
class Hotspot:
    number: int                       # 1 起，依 n 由大到小，同數再依 n_a1，再依沿路線位置
    n: int
    n_a1: int
    lon: float
    lat: float
    causes: list[tuple[str, float]]   # 前兩個有資訊的肇因與比例，分母是 n
    accident_type: str | None         # 最常見的有資訊事故類型
    period_counts: dict[str, int]
    place: str                        # 最常見的發生地點
    members: list[int]                # 在輸入 DataFrame 的位置（iloc）


def _period_counts(hours: pd.Series) -> dict[str, int]:
    counts, rest = {}, pd.Series(True, index=hours.index)
    for name in PERIOD_BUCKETS[:-1]:
        m = in_period(hours, PERIODS[name])
        counts[name] = int(m.sum())
        rest &= ~m
    counts["其他時段"] = int(rest.sum())
    return counts


def _short_place(place: str) -> str:
    """「A / A」這種兩側同一條路的地點只留一個，並拿掉警方登錄格式裡的「前0.0公尺」。"""
    parts = [x.strip() for x in place.split("/")]
    place = parts[0] if len(parts) == 2 and parts[0] == parts[1] else place
    return re.sub(r"前0(?:\.0)?公尺$", "", place)


def _summarize(group: pd.DataFrame, members: list[int]) -> Hotspot:
    n = len(group)
    causes = group["主要肇因"].astype(str)
    causes = causes[~causes.isin(UNINFORMATIVE_CAUSES)].value_counts()
    types = group["事故類型"].astype(str)
    types = types[~types.isin(UNINFORMATIVE_TYPES)].value_counts()
    lon, lat = _TO_WGS84.transform(group["x"].mean(), group["y"].mean())
    return Hotspot(
        number=0, n=n, n_a1=int((group["事故類別"].astype(str) == "A1").sum()),
        lon=float(lon), lat=float(lat),
        causes=[(c, round(k / n, 4)) for c, k in causes.head(2).items()],
        accident_type=types.index[0] if len(types) else None,
        period_counts=_period_counts(group["時"]),
        place=_short_place(str(group["發生地點"].astype(str).value_counts().index[0])),
        members=members,
    )


def find_hotspots(acc_near: pd.DataFrame, line: shapely.LineString, window_m: float = WINDOW_M,
                  min_count: int = MIN_COUNT, top_n: int = TOP_N) -> list[Hotspot]:
    """line 是路線（EPSG:3826）。回傳的熱點依件數由多到少編號。"""
    n = len(acc_near)
    if n < min_count:
        return []
    pos = shapely.line_locate_point(line, shapely.points(acc_near["x"].to_numpy(), acc_near["y"].to_numpy()))
    order = np.argsort(pos, kind="stable")
    s = pos[order]
    a1 = (acc_near["事故類別"].astype(str).to_numpy() == "A1")[order]
    ends = np.searchsorted(s, s + window_m, side="right")       # 從第 i 起往後 window_m 公尺的範圍是 [i, ends[i])
    free = np.ones(n, dtype=bool)
    spots = []
    while len(spots) < top_n:
        cnt = np.concatenate([[0], np.cumsum(free)])
        c1 = np.concatenate([[0], np.cumsum(free & a1)])
        counts = np.where(free, cnt[ends] - cnt[np.arange(n)], -1)
        a1s = c1[ends] - c1[np.arange(n)]
        best = max(range(n), key=lambda i: (counts[i], a1s[i], -i))
        if counts[best] < min_count:
            break
        ks = [k for k in range(best, ends[best]) if free[k]]
        free[ks] = False
        idx = sorted(int(order[k]) for k in ks)
        spots.append(_summarize(acc_near.iloc[idx], idx))
    spots.sort(key=lambda h: (-h.n, -h.n_a1))
    for i, h in enumerate(spots, 1):
        h.number = i
    return spots
