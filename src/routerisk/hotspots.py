"""沿線事故熱點（第 2 層，設計文件 6.3 節）。"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from pyproj import Transformer
from sklearn.cluster import DBSCAN

from routerisk.scoring import PERIODS, in_period

EPS_M, MIN_SAMPLES, TOP_N = 100, 5, 5
UNINFORMATIVE_CAUSES = {
    "尚未發現肇事因素",
    "相關跡證不足且無具體影像紀錄，當事人各執一詞，經分析後無法釐清肇事原因",
}
UNINFORMATIVE_TYPES = {"其他"}
PERIOD_BUCKETS = ["上午尖峰", "下午尖峰", "夜間", "其他時段"]

_TO_WGS84 = Transformer.from_crs("EPSG:3826", "EPSG:4326", always_xy=True)


@dataclass
class Hotspot:
    number: int                       # 1 起，依 n 由大到小，同數再依 n_a1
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
        place=str(group["發生地點"].astype(str).value_counts().index[0]),
        members=members,
    )


def find_hotspots(acc_near: pd.DataFrame, eps_m: float = EPS_M,
                  min_samples: int = MIN_SAMPLES, top_n: int = TOP_N) -> list[Hotspot]:
    if len(acc_near) < min_samples:
        return []
    labels = DBSCAN(eps=eps_m, min_samples=min_samples).fit_predict(acc_near[["x", "y"]].to_numpy())
    spots = []
    for label in sorted(set(labels) - {-1}):
        idx = np.flatnonzero(labels == label).tolist()
        spots.append(_summarize(acc_near.iloc[idx], idx))
    spots.sort(key=lambda h: (-h.n, -h.n_a1))
    spots = spots[:top_n]
    for i, h in enumerate(spots, 1):
        h.number = i
    return spots
