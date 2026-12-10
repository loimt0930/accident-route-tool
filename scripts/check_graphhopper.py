"""確認 GraphHopper 金鑰可用，以及免費方案是否開放 scooter 路線。

用法：
    .venv/bin/python scripts/check_graphhopper.py

金鑰從 .streamlit/secrets.toml 的 GRAPHHOPPER_KEY 讀取（這個檔不進 repo）。
測試路線：台大 → 台北車站，要求 3 條替代路線。共約用掉 2～4 點額度。
"""
import sys
import tomllib
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
SECRETS = ROOT / ".streamlit" / "secrets.toml"
URL = "https://graphhopper.com/api/1/route"

# GraphHopper 用 [經度, 緯度]
NTU = [121.5397, 25.0174]
TAIPEI_MAIN = [121.5170, 25.0478]


def load_key() -> str:
    if not SECRETS.exists():
        sys.exit(f"找不到 {SECRETS}，請先複製 secrets.toml.example 並填入金鑰。")
    key = tomllib.loads(SECRETS.read_text(encoding="utf-8")).get("GRAPHHOPPER_KEY", "")
    if not key or key == "your-key-here":
        sys.exit("secrets.toml 裡的 GRAPHHOPPER_KEY 還沒填。")
    return key


def try_profile(key: str, profile: str) -> bool:
    r = requests.post(
        URL,
        params={"key": key},
        json={
            "points": [NTU, TAIPEI_MAIN],
            "profile": profile,
            "points_encoded": False,
            "algorithm": "alternative_route",
            "alternative_route.max_paths": 3,
            "details": ["road_class"],
        },
        timeout=30,
    )
    print(f"\n[{profile}] HTTP {r.status_code}，剩餘額度：{r.headers.get('X-RateLimit-Remaining', '?')}")
    if r.status_code != 200:
        print("  錯誤訊息：", r.json().get("message", r.text[:200]))
        return False
    for i, p in enumerate(r.json()["paths"], 1):
        classes = sorted({seg[2] for seg in p["details"]["road_class"]})
        print(f"  路線 {i}：{p['distance'] / 1000:.2f} km，{p['time'] / 60000:.1f} 分鐘，"
              f"{len(p['points']['coordinates'])} 個點，道路等級：{', '.join(classes)}")
    return True


def main() -> None:
    key = load_key()
    if try_profile(key, "scooter"):
        print("\n結論：scooter 可用，照設計文件走主方案。")
    elif try_profile(key, "car"):
        print("\n結論：scooter 不可用、car 可用，改走設計文件的備案（標出 motorway 路段）。")
    else:
        print("\n結論：兩種都失敗，請檢查金鑰是否正確或已啟用。")


if __name__ == "__main__":
    main()
