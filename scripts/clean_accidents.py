"""清理事故資料，輸出 data/processed/accidents_taipei.parquet 與清理紀錄。

用法：python scripts/clean_accidents.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from routerisk.accidents import INCIDENT_KEY, clean, load_raw  # noqa: E402

EXTRACT_DIR = ROOT / "data" / "raw" / "extracted"
OUT_DIR = ROOT / "data" / "processed"


def main() -> int:
    raw = load_raw(EXTRACT_DIR)
    inc, report = clean(raw)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / "accidents_taipei.parquet"
    inc.to_parquet(out, index=False, compression="zstd")
    report["輸出檔大小 MB"] = round(out.stat().st_size / 1e6, 2)
    (OUT_DIR / "cleaning_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    for k, v in report.items():
        print(f"{k}：{v:,}" if isinstance(v, int) else f"{k}：{v}")

    # 抽查：六欄鍵相同卻被拆成多起的事故，列出來人工確認
    key_cols = ["事故類別", "發生日期", "發生時間", "經度", "緯度", "發生地點"]
    assert len(key_cols) == len(INCIDENT_KEY)
    split = inc[inc.duplicated(key_cols, keep=False)]
    print(f"\n六欄鍵相同但拆成不同事故：{len(split)} 起（含機車且在範圍內的部分）")
    show = ["發生日期", "發生時間", "發生地點", "當事者數", "主要肇因", "死亡", "受傷"]
    print(split.sort_values(key_cols)[show].head(20).to_string(index=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
