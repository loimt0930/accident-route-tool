"""從臺灣 OSM 圖資取出雙北禁行機車路段。

用法：python scripts/build_restricted.py
輸入：data/raw/osm/taiwan-latest.osm.pbf（Geofabrik，不進 repo）
修正：data/restricted_overrides.csv（官方禁行清單補正）
輸出：data/processed/restricted_roads.parquet、data/processed/restricted_summary.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from routerisk.restricted import OVERRIDES_PATH, extract_restricted, load_overrides  # noqa: E402

PBF = ROOT / "data" / "raw" / "osm" / "taiwan-latest.osm.pbf"
OUT_DIR = ROOT / "data" / "processed"


def main() -> int:
    if not PBF.exists():
        sys.exit(f"找不到 {PBF}，請先從 https://download.geofabrik.de/asia/taiwan-latest.osm.pbf 下載")
    df = extract_restricted(PBF, overrides=load_overrides(OVERRIDES_PATH))
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / "restricted_roads.parquet"
    df.to_parquet(out, index=False, compression="zstd")
    summary = {k: int(v) for k, v in df["reason"].value_counts().items()}
    summary = {"explicit": summary.get("explicit", 0), "inferred": summary.get("inferred", 0)}
    (OUT_DIR / "restricted_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"明確標示 {summary['explicit']:,} 段，推論 {summary['inferred']:,} 段")
    print(f"檔案大小 {out.stat().st_size / 1e6:.2f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
