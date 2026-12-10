"""預先算好 90 組常用地點之間的路線，存成雲端版讀取的快取。

用法：python scripts/build_route_cache.py
需要 .streamlit/secrets.toml 裡的 GRAPHHOPPER_KEY。已經有快取的組合會跳過，
剩餘額度低於 MIN_REMAINING 時停下來，隔天再執行會從中斷處繼續。
A→B 與 B→A 分開算，因為有單行道。
"""

from __future__ import annotations

import itertools
import sys
import time
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import pandas as pd  # noqa: E402
import requests  # noqa: E402

from routerisk import routing  # noqa: E402
from routerisk.candidates import add_detour, get_candidates  # noqa: E402
from routerisk.places import PLACES, cache_dir  # noqa: E402
from routerisk.restricted import match_restricted  # noqa: E402

MIN_REMAINING = 20
GAP_S = 3          # 免費方案有每分鐘上限，每次請求間隔幾秒
MINUTE_WAIT_S = 65


def throttled_post(*args, **kwargs):
    """每次請求前先等 GAP_S 秒；被每分鐘上限擋下（429）時等一分鐘再試一次。"""
    time.sleep(GAP_S)
    r = requests.post(*args, **kwargs)
    if r.status_code == 429 and "inute" in r.text:
        print("  每分鐘上限，等待一分鐘")
        time.sleep(MINUTE_WAIT_S)
        r = requests.post(*args, **kwargs)
    return r


def main() -> int:
    key = tomllib.loads((ROOT / ".streamlit" / "secrets.toml").read_text())["GRAPHHOPPER_KEY"]
    out = cache_dir()
    restricted = pd.read_parquet(ROOT / "data" / "processed" / "restricted_roads.parquet")
    pairs = list(itertools.permutations(PLACES, 2))
    todo = [(a, b) for a, b in pairs if routing.load_cached(out, PLACES[a], PLACES[b]) is None]
    print(f"共 {len(pairs)} 組，尚未快取 {len(todo)} 組")
    for i, (a, b) in enumerate(todo):
        if routing.last_remaining is not None and routing.last_remaining < MIN_REMAINING:
            print(f"剩餘額度 {routing.last_remaining}，停止。還有 {len(todo) - i} 組，明天再執行。")
            return 1
        try:
            routes = get_candidates(PLACES[a], PLACES[b], key, restricted, post=throttled_post)
        except routing.GraphHopperError as e:
            print(f"{a}→{b} 失敗：{e}；還有 {len(todo) - i} 組，稍後再執行。")
            return 1
        routing.save_cached(out, PLACES[a], PLACES[b], routes)
        print(f"{a}→{b}：{len(routes)} 條（剩餘額度 {routing.last_remaining}）")

    # 舊版快取沒有繞路這一步：全部禁行的組合補試一次，試過的記在 .detour_tried
    tried_file = out / ".detour_tried"
    tried = set(tried_file.read_text(encoding="utf-8").split("\n")) if tried_file.exists() else set()
    for a, b in pairs:
        name = f"{a}→{b}"
        routes = routing.load_cached(out, PLACES[a], PLACES[b]) or []
        if name in tried or not routes or not all(match_restricted(r, restricted).flagged for r in routes):
            continue
        if routing.last_remaining is not None and routing.last_remaining < MIN_REMAINING:
            print(f"剩餘額度 {routing.last_remaining}，繞路補算停止，明天再執行。")
            return 1
        try:
            new = add_detour(routes, PLACES[a], PLACES[b], key, restricted, post=throttled_post)
        except routing.GraphHopperError as e:
            print(f"{name} 繞路失敗：{e}")
            return 1
        if new is not routes:
            routing.save_cached(out, PLACES[a], PLACES[b], new)
        print(f"{name}：{'找到平面路線' if new is not routes else '沒有找到合法的繞路'}")
        tried.add(name)
        tried_file.write_text("\n".join(sorted(tried)), encoding="utf-8")

    rows = []
    for a, b in pairs:
        routes = routing.load_cached(out, PLACES[a], PLACES[b]) or []
        flagged = sum(match_restricted(r, restricted).flagged for r in routes)
        rows.append({"起點": a, "終點": b, "路線數": len(routes), "禁行": flagged})
    s = pd.DataFrame(rows)
    print(s["路線數"].value_counts().sort_index().rename("組合數").to_string())
    print(f"含禁行路段的路線 {s['禁行'].sum()} 條，分布在 {(s['禁行'] > 0).sum()} 組；"
          f"全部路線都禁行的組合 {(s['禁行'] == s['路線數']).sum()} 組")
    size = sum(p.stat().st_size for p in out.glob("*.json")) / 1e6
    print(f"快取 {len(list(out.glob('*.json')))} 個檔案，{size:.1f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
