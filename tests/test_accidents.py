import pandas as pd
import pytest

from routerisk.accidents import (
    INCIDENT_KEY,
    assign_accident_id,
    parse_casualties,
    to_incidents,
)

# 成蘆橋 2025-01-14 17:34 的真實情況：兩起追撞的六欄鍵完全相同，在檔案中交錯出現
SAME_KEY = dict(zip(INCIDENT_KEY, ["A2", "20250114", "173400", "121.47", "25.08", "成蘆橋"]))
OTHER_KEY = dict(zip(INCIDENT_KEY, ["A2", "20250114", "180000", "121.50", "25.04", "中正路"]))


def make_rows(specs):
    """specs: [(鍵, 順位, 車種), ...]，依檔案順序排列。"""
    rows = [{**key, "當事者順位": order, "當事者區分-類別-大類別名稱-車種": vehicle}
            for key, order, vehicle in specs]
    return pd.DataFrame(rows)


def test_normal_accidents_get_one_id_each():
    rows = make_rows([
        (OTHER_KEY, 1, "機車"), (OTHER_KEY, 2, "小客車(含客、貨兩用)"),
        (SAME_KEY, 1, "機車"), (SAME_KEY, 2, "機車"), (SAME_KEY, 3, "機車"),
    ])
    ids = assign_accident_id(rows)
    assert ids.index.equals(rows.index)
    assert ids.nunique() == 2
    assert ids.iloc[0] == ids.iloc[1]
    assert ids.iloc[2] == ids.iloc[3] == ids.iloc[4]


def test_same_key_interleaved_accidents_are_split():
    rows = make_rows([
        (SAME_KEY, 1, "機車"), (SAME_KEY, 2, "機車"),
        (SAME_KEY, 1, "機車"), (SAME_KEY, 2, "機車"),
    ])
    ids = assign_accident_id(rows)
    assert ids.nunique() == 2
    assert ids.iloc[0] == ids.iloc[1]
    assert ids.iloc[2] == ids.iloc[3]
    assert ids.iloc[0] != ids.iloc[2]


def test_parse_casualties():
    out = parse_casualties(pd.Series(["死亡1;受傷0", "死亡0;受傷3"]))
    assert out["死亡"].tolist() == [1, 0]
    assert out["受傷"].tolist() == [0, 3]


def test_filler_row_is_not_a_scooter():
    rows = make_rows([(OTHER_KEY, 1, "小客車(含客、貨兩用)"), (OTHER_KEY, 2, None)])
    for col in ["處理單位名稱警局層", "天候名稱", "光線名稱", "道路型態子類別名稱", "事故位置子類別名稱",
                "肇因研判子類別名稱-主要", "事故類型及型態子類別名稱", "死亡受傷人數"]:
        rows[col] = "x"
    rows["事故編號"] = 0
    inc = to_incidents(rows)
    assert inc.loc[0, "含機車"] == False  # noqa: E712
    assert inc.loc[0, "當事者數"] == 2
