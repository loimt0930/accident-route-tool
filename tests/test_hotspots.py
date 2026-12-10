import pytest
import pandas as pd
from shapely import LineString

from routerisk.hotspots import find_hotspots

X0, Y0 = 300000, 2770000
LINE = LineString([(X0 - 1000, Y0), (X0 + 20000, Y0)])
COLS = ["x", "y", "事故類別", "主要肇因", "事故類型", "時", "發生地點"]


def cluster_at(dx, dy, n, 主要肇因=None, 事故類型=None, 時=None, 事故類別=None):
    return [{"x": X0 + dx + 3 * i, "y": Y0 + dy + 2 * (i % 3),
             "事故類別": (事故類別 or ["A2"] * n)[i],
             "主要肇因": (主要肇因 or ["未保持行車安全距離"] * n)[i],
             "事故類型": (事故類型 or ["追撞"] * n)[i],
             "時": (時 or [12] * n)[i],
             "發生地點": "臺北市大安區羅斯福路3段"} for i in range(n)]


def point(dx, dy):
    return cluster_at(dx, dy, 1)


def df(rows):
    return pd.DataFrame(rows, columns=COLS)


def test_two_clusters_and_noise():
    hs = find_hotspots(df(cluster_at(0, 0, 8) + cluster_at(1000, 0, 6) + point(5000, 0)), LINE)
    assert [h.n for h in hs] == [8, 6]
    assert [h.number for h in hs] == [1, 2]
    assert len(hs[0].members) == 8


def test_fewer_than_min_samples_is_not_a_hotspot():
    assert find_hotspots(df(cluster_at(0, 0, 4)), LINE) == []


def test_causes_skip_uninformative_and_use_n_as_denominator():
    causes = ["尚未發現肇事因素"] * 4 + ["未保持行車安全距離"] * 4 + ["左轉彎未依規定"] * 2
    h = find_hotspots(df(cluster_at(0, 0, 10, 主要肇因=causes)), LINE)[0]
    assert h.causes == [("未保持行車安全距離", 0.4), ("左轉彎未依規定", 0.2)]


def test_all_uninformative():
    h = find_hotspots(df(cluster_at(0, 0, 5, 主要肇因=["尚未發現肇事因素"] * 5, 事故類型=["其他"] * 5)), LINE)[0]
    assert h.causes == [] and h.accident_type is None


def test_period_counts():
    h = find_hotspots(df(cluster_at(0, 0, 5, 時=[7, 8, 17, 20, 12])), LINE)[0]
    assert h.period_counts == {"上午尖峰": 2, "下午尖峰": 1, "夜間": 1, "其他時段": 1}


def test_a1_count_place_and_center():
    h = find_hotspots(df(cluster_at(0, 0, 5, 事故類別=["A1", "A2", "A2", "A2", "A2"])), LINE)[0]
    assert h.n_a1 == 1
    assert h.place == "臺北市大安區羅斯福路3段"
    assert 121.0 < h.lon < 122.0 and 24.5 < h.lat < 25.5


def test_ties_broken_by_a1():
    rows = cluster_at(0, 0, 5) + cluster_at(1000, 0, 5, 事故類別=["A1"] + ["A2"] * 4)
    hs = find_hotspots(df(rows), LINE)
    assert hs[0].n_a1 == 1


def test_top_n_limit():
    rows = sum((cluster_at(i * 1000, 0, 5 + i) for i in range(7)), [])
    hs = find_hotspots(df(rows), LINE)
    assert len(hs) == 5 and hs[0].n == 11


def test_empty_input():
    assert find_hotspots(df([]), LINE) == []


def test_place_with_same_road_on_both_sides_is_shortened():
    rows = cluster_at(0, 0, 5)
    for r in rows:
        r["發生地點"] = "臺北市大安區新生南路3段 / 臺北市大安區新生南路3段"
    assert find_hotspots(df(rows), LINE)[0].place == "臺北市大安區新生南路3段"


@pytest.mark.parametrize("raw, expected", [
    ("新北市永和區永福橋道路前0.0公尺", "新北市永和區永福橋道路"),
    ("新北市三峽區介壽路3段260巷前50.0公尺", "新北市三峽區介壽路3段260巷前50.0公尺"),   # 非零距離有意義，保留
])
def test_zero_distance_suffix_is_dropped(raw, expected):
    rows = cluster_at(0, 0, 5)
    for r in rows:
        r["發生地點"] = raw
    assert find_hotspots(df(rows), LINE)[0].place == expected


def test_dense_corridor_is_split_into_window_length_hotspots():
    rows = [{"x": X0 + 10 * i, "y": Y0, "事故類別": "A2", "主要肇因": "未保持行車安全距離",
             "事故類型": "追撞", "時": 12, "發生地點": "某路"} for i in range(200)]     # 2 公里，每 10 公尺一起
    hs = find_hotspots(df(rows), LINE)
    assert len(hs) == 5
    for h in hs:
        xs = df(rows).iloc[h.members]["x"]
        assert xs.max() - xs.min() <= 200 and h.n == 21
