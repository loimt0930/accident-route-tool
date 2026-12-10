"""把警政署當事者層級的事故資料清理成雙北機車事故的事故層級資料。

原始資料一列是一位當事者。清理流程：
1. 讀取 13 個 CSV，記下每列在原檔的順序（合併事故時要用）。
2. 只留臺北市、新北市警察局處理的列。
3. 指定事故編號，把同一起事故的當事者合成一列。
4. 只留至少一位當事者是機車的事故。
5. 去掉經緯度落在雙北範圍外的事故（含 111, 11 這類填充值）。
6. 經緯度轉 TWD97（EPSG:3826），單位公尺。
"""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd
from pyproj import Transformer

CITY_UNITS = {"臺北市政府警察局": "臺北市", "新北市政府警察局": "新北市"}

# 設計文件 5.1 節的合併鍵
INCIDENT_KEY = ["事故類別名稱", "發生日期", "發生時間", "經度", "緯度", "發生地點"]

# 雙北的大致範圍（林口到三貂角、烏來到富貴角），範圍外視為座標錯誤
BBOX = {"lon": (121.28, 122.01), "lat": (24.67, 25.30)}

# 事故層級欄位：原始欄名 -> 輸出欄名。同一起事故內這些值照理相同，取第一列。
INCIDENT_FIELDS = {
    "事故類別名稱": "事故類別",
    "處理單位名稱警局層": "處理單位",
    "發生日期": "發生日期",
    "發生時間": "發生時間",
    "發生地點": "發生地點",
    "天候名稱": "天候",
    "光線名稱": "光線",
    "道路型態子類別名稱": "道路型態",
    "事故位置子類別名稱": "事故位置",
    "肇因研判子類別名稱-主要": "主要肇因",
    "事故類型及型態子類別名稱": "事故類型",
    "死亡受傷人數": "死亡受傷人數",
    "經度": "經度",
    "緯度": "緯度",
}

VEHICLE_COL = "當事者區分-類別-大類別名稱-車種"
ORDER_COL = "當事者順位"

_TO_TWD97 = Transformer.from_crs("EPSG:4326", "EPSG:3826", always_xy=True)


def load_raw(extract_dir: Path) -> pd.DataFrame:
    """讀取 A1 與 A2 的 CSV，加上 檔序、列序 兩欄記錄原始順序。"""
    files = sorted(extract_dir.glob("114年度A*交通事故資料*.csv"))
    if not files:
        raise FileNotFoundError(f"{extract_dir} 裡沒有事故資料 CSV，先執行 download_accidents.py")
    parts = []
    for i, f in enumerate(files):
        part = pd.read_csv(f, dtype=str, encoding="utf-8-sig")
        part["檔序"] = i
        part["列序"] = range(len(part))
        parts.append(part)
    return pd.concat(parts, ignore_index=True)


def assign_accident_id(rows: pd.DataFrame) -> pd.Series:
    """替每一列當事者指定事故編號，同一起事故的列要拿到相同編號。

    rows 已依 檔序、列序 排好，含 INCIDENT_KEY 的六欄與 當事者順位（整數）。
    回傳與 rows 同 index 的整數 Series。

    已知的資料性質（114 年全國資料檢查結果）：
    - 同一起事故的當事者在檔案中連續出現，當事者順位從 1 開始遞增。
    - 只用 INCIDENT_KEY 分組，全國有 27 組其實是兩起以上的事故
      （例如同一分鐘在同一座橋上的兩起追撞），組內會出現重複的順位。
    - 只用「順位等於 1 就是新事故」切分時，沒有任何一起事故橫跨兩組不同的鍵值。
    """
    new_order = rows[ORDER_COL].eq(1)
    key = rows[INCIDENT_KEY].astype(str).agg("|".join, axis=1)
    new_key = key.ne(key.shift())
    return (new_order | new_key).cumsum().astype(int)


def parse_casualties(s: pd.Series) -> pd.DataFrame:
    """把「死亡1;受傷0」拆成 死亡、受傷 兩個整數欄。"""
    pat = re.compile(r"死亡(\d+);受傷(\d+)")
    parsed = s.str.extract(pat).astype("Int64")
    parsed.columns = ["死亡", "受傷"]
    return parsed


def to_incidents(rows: pd.DataFrame) -> pd.DataFrame:
    """依 事故編號 把當事者合成事故層級，並標記是否有機車當事者。"""
    g = rows.groupby("事故編號", sort=False)
    inc = g[list(INCIDENT_FIELDS)].first().rename(columns=INCIDENT_FIELDS)
    inc["當事者數"] = g.size()
    # 單車事故有一列車種空白的填充列，eq 對 NaN 回傳 False，不會被當成機車
    inc["含機車"] = rows[VEHICLE_COL].eq("機車").groupby(rows["事故編號"]).any()
    return inc.reset_index()


def clean(raw: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """完整清理流程，回傳事故層級資料與各步驟的筆數。"""
    report: dict = {"原始當事者列數": len(raw)}

    rows = raw[raw["處理單位名稱警局層"].isin(CITY_UNITS)].copy()
    report["雙北當事者列數"] = len(rows)

    rows = rows.sort_values(["檔序", "列序"], kind="stable")
    rows[ORDER_COL] = pd.to_numeric(rows[ORDER_COL]).astype(int)
    rows["事故編號"] = assign_accident_id(rows)

    key_groups = rows.groupby(INCIDENT_KEY).ngroups
    inc = to_incidents(rows)
    report["雙北事故數（六欄鍵分組）"] = key_groups
    report["雙北事故數（指定編號後）"] = len(inc)

    inc = inc[inc["含機車"]].drop(columns="含機車")
    report["含機車事故數"] = len(inc)

    inc["經度"] = pd.to_numeric(inc["經度"])
    inc["緯度"] = pd.to_numeric(inc["緯度"])
    in_box = inc["經度"].between(*BBOX["lon"]) & inc["緯度"].between(*BBOX["lat"])
    report["座標在雙北範圍外而刪除"] = int((~in_box).sum())
    inc = inc[in_box].copy()

    inc = pd.concat([inc, parse_casualties(inc.pop("死亡受傷人數"))], axis=1)
    inc["處理單位"] = inc["處理單位"].map(CITY_UNITS)
    inc["時"] = inc["發生時間"].str[:2].astype(int)
    inc["x"], inc["y"] = _TO_TWD97.transform(inc["經度"].to_numpy(), inc["緯度"].to_numpy())

    for col in ["事故類別", "處理單位", "天候", "光線", "道路型態", "事故位置", "主要肇因", "事故類型"]:
        inc[col] = inc[col].astype("category")

    report["最終事故數"] = len(inc)
    report["其中 A1"] = int((inc["事故類別"] == "A1").sum())
    return inc.reset_index(drop=True), report
