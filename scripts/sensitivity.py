"""參數敏感度：三組示範路線在不同緩衝區寬度與熱點視窗長度下的結果（全天、全部天候）。

用法：python scripts/sensitivity.py，輸出兩張 Markdown 表格。
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import pandas as pd  # noqa: E402

from routerisk.hotspots import find_hotspots  # noqa: E402
from routerisk.places import DEMO_PAIRS, PLACES, cache_dir  # noqa: E402
from routerisk.restricted import match_restricted  # noqa: E402
from routerisk.routing import load_cached  # noqa: E402
from routerisk.scoring import accidents_near, route_line, score_routes  # noqa: E402

BUFFERS = [20, 30, 50]
WINDOWS = [100, 200, 300]
MATCH_M = 100


def markdown(df: pd.DataFrame) -> str:
    """不依賴 tabulate 的簡單 Markdown 表格。"""
    head = "| " + " | ".join(df.columns) + " |"
    sep = "|" + "---|" * len(df.columns)
    body = ["| " + " | ".join(str(v) for v in row) + " |" for row in df.itertuples(index=False)]
    return "\n".join([head, sep, *body])


def rank_text(s: pd.DataFrame) -> str:
    return "、".join(f"路線{int(r.route_id) + 1}={'禁行' if pd.isna(r.rank) else int(r.rank)}"
                    for r in s.itertuples())


def main() -> None:
    acc = pd.read_parquet(ROOT / "data" / "processed" / "accidents_taipei.parquet")
    restricted = pd.read_parquet(ROOT / "data" / "processed" / "restricted_roads.parquet")
    rank_rows, hot_rows = [], []
    for a, b in DEMO_PAIRS:
        routes = load_cached(cache_dir(), PLACES[a], PLACES[b])
        if routes is None:
            print(f"{a}→{b} 沒有快取，略過", file=sys.stderr)
            continue
        hits = [match_restricted(r, restricted) for r in routes]
        row = {"起訖點": f"{a}→{b}"}
        for buf in BUFFERS:
            row[f"{buf} 公尺"] = rank_text(score_routes(routes, hits, acc, buffer_m=buf))
        rank_rows.append(row)

        for rid, route in enumerate(routes):
            line = route_line(route)
            near = accidents_near(acc, line)
            base = find_hotspots(near, line, window_m=200)
            row = {"路線": f"{a}→{b} 路線{rid + 1}", "基準熱點數": len(base)}
            for w in WINDOWS:
                if w == 200:
                    continue
                other = find_hotspots(near, line, window_m=w)
                kept = sum(any(math.dist((h.lon, h.lat), (o.lon, o.lat)) * 105000 <= MATCH_M for o in other)
                           for h in base)
                row[f"視窗 {w} 公尺：仍在 100 公尺內"] = f"{kept}/{len(base)}"
            hot_rows.append(row)

    print("### 緩衝區寬度與排名\n")
    print(markdown(pd.DataFrame(rank_rows)))
    print("\n### 熱點視窗長度與熱點位置\n")
    print(markdown(pd.DataFrame(hot_rows)))


if __name__ == "__main__":
    main()
