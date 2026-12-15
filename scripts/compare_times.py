"""行車時間檢查：自建路網的最快路線與 GraphHopper 合法路線的時間、距離比較（設計文件第 7 節）。

用法：python scripts/compare_times.py
資料：tests/fixtures/graphhopper_legal_routes.csv（改版前 GraphHopper 快取中沒有經過禁行路段的路線）。
這個檔案不存在而 data/route_cache/ 還在時，會先從快取產生。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from routerisk.graph import SIGNAL_DELAY_S, URBAN_FACTOR  # noqa: E402
from routerisk.router import find_routes, load_cached_graph  # noqa: E402

LEGAL_CSV = ROOT / "tests" / "fixtures" / "graphhopper_legal_routes.csv"
CACHE_DIR = ROOT / "data" / "route_cache"


def extract_legal() -> pd.DataFrame:
    from routerisk.restricted import match_restricted
    from routerisk.routing import Route

    restricted = pd.read_parquet(ROOT / "data" / "processed" / "restricted_roads.parquet")
    rows = []
    for path in sorted(CACHE_DIR.glob("*.json")):
        a, b = path.stem.split("__")
        (lon1, lat1), (lon2, lat2) = (tuple(map(float, s.split("_"))) for s in (a, b))
        for i, d in enumerate(json.loads(path.read_text(encoding="utf-8"))):
            r = Route([tuple(c) for c in d["coords"]], d["distance_m"], d["time_s"], d["details"])
            if not match_restricted(r, restricted).flagged:
                rows.append({"start_lon": lon1, "start_lat": lat1, "end_lon": lon2, "end_lat": lat2,
                             "gh_route": i, "gh_distance_m": r.distance_m, "gh_time_s": r.time_s})
    return pd.DataFrame(rows)


def main() -> int:
    if not LEGAL_CSV.exists():
        df = extract_legal()
        df.to_csv(LEGAL_CSV, index=False)
        print(f"從快取取出 {len(df)} 條合法的 GraphHopper 路線，存到 {LEGAL_CSV.relative_to(ROOT)}")
    gh = pd.read_csv(LEGAL_CSV)
    g = load_cached_graph()
    rows = []
    for key, grp in gh.groupby(["start_lon", "start_lat", "end_lon", "end_lat"]):
        best = grp.loc[grp["gh_time_s"].idxmin()]
        routes = find_routes(g, (key[0], key[1]), (key[2], key[3]))
        if not routes:
            continue
        r = routes[0]
        rows.append({"gh_min": best.gh_time_s / 60, "ours_min": r.time_s / 60,
                     "gh_km": best.gh_distance_m / 1000, "ours_km": r.distance_m / 1000})
    df = pd.DataFrame(rows)
    df["time_ratio"] = df["ours_min"] / df["gh_min"]
    df["dist_ratio"] = df["ours_km"] / df["gh_km"]
    q = df[["time_ratio", "dist_ratio"]].quantile([0.25, 0.5, 0.75])
    print(f"參數：URBAN_FACTOR={URBAN_FACTOR}，SIGNAL_DELAY_S={SIGNAL_DELAY_S}")
    print(f"合法 GraphHopper 路線 {len(gh)} 條，涵蓋 {len(df)} 組起訖點（每組取最快的一條比較）")
    print(f"時間比（自建／GraphHopper）四分位數：{q['time_ratio'].round(2).tolist()}")
    print(f"距離比四分位數：{q['dist_ratio'].round(2).tolist()}")
    print(f"自建平均速度 {np.average(df.ours_km / df.ours_min * 60):.1f} km/h，"
          f"GraphHopper {np.average(df.gh_km / df.gh_min * 60):.1f} km/h")
    med = q.loc[0.5, "time_ratio"]
    print("通過" if 0.7 <= med <= 1.3 else "未通過", f"（中位數時間比 {med:.2f}，標準 0.7 到 1.3）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
