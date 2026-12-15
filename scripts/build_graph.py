"""從臺灣 OSM 圖資建出雙北機車路網。

用法：python scripts/build_graph.py
輸入：data/raw/osm/taiwan-latest.osm.pbf（Geofabrik，不進 repo）、data/restricted_overrides.csv
輸出：data/processed/moto_graph.npz
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from routerisk.graph import build_graph, load_graph, save_graph  # noqa: E402
from routerisk.restricted import OVERRIDES_PATH, load_overrides  # noqa: E402

PBF = ROOT / "data" / "raw" / "osm" / "taiwan-latest.osm.pbf"
OUT = ROOT / "data" / "processed" / "moto_graph.npz"


def main() -> int:
    if not PBF.exists():
        sys.exit(f"找不到 {PBF}，請先從 https://download.geofabrik.de/asia/taiwan-latest.osm.pbf 下載")
    t0 = time.perf_counter()
    g = build_graph(PBF, overrides=load_overrides(OVERRIDES_PATH))
    print(f"建置 {time.perf_counter() - t0:.0f} 秒：節點 {len(g.node_xy):,}，邊 {len(g.u):,}，"
          f"折線點 {len(g.geom_xy):,}，總長 {g.length_m.sum() / 2e3:,.0f} 公里（雙向約略除以 2）")
    save_graph(g, OUT)
    t0 = time.perf_counter()
    load_graph(OUT)
    print(f"檔案大小 {OUT.stat().st_size / 1e6:.1f} MB，載入 {time.perf_counter() - t0:.2f} 秒")
    return 0


if __name__ == "__main__":
    sys.exit(main())
