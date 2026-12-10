import pandas as pd
from pyproj import Transformer
from shapely import LineString

from routerisk.restricted import RestrictedHit
from routerisk.routing import Route
from routerisk.scoring import accidents_near, filter_accidents, in_period, score_routes

_TO_WGS84 = Transformer.from_crs("EPSG:3826", "EPSG:4326", always_xy=True)
X0, Y0 = 300000, 2770000


def make_acc(**cols):
    n = len(next(iter(cols.values())))
    base = {"時": [12] * n, "天候": ["晴"] * n, "x": [X0] * n, "y": [Y0] * n, "事故類別": ["A2"] * n}
    base.update(cols)
    return pd.DataFrame(base)


def route_on_row(row, km, minutes):
    """沿 y = Y0 + 1000*row 往東 km 公里的直線路線。"""
    xy = [(X0 + 100 * i, Y0 + 1000 * row) for i in range(int(km * 10) + 1)]
    return Route([_TO_WGS84.transform(x, y) for x, y in xy], km * 1000, minutes * 60, {})


def acc_on_row(row, n, km=2):
    return make_acc(x=[X0 + (km * 1000) * (i + 0.5) / n for i in range(n)], y=[Y0 + 1000 * row] * n)


def test_in_period_wraps_midnight():
    h = pd.Series([5, 6, 18, 19, 23, 0])
    assert in_period(h, (19, 6)).tolist() == [True, False, False, True, True, True]
    assert in_period(h, (7, 9)).sum() == 0
    assert in_period(h, (0, 24)).all()


def test_filter_weather():
    acc = make_acc(天候=["晴", "陰", "雨", "風"])
    assert len(filter_accidents(acc, (0, 24), "晴或陰")) == 2
    assert len(filter_accidents(acc, (0, 24), "雨")) == 1
    assert len(filter_accidents(acc, (0, 24), "全部")) == 4


def test_filter_period():
    acc = make_acc(時=[7, 8, 9, 17])
    assert len(filter_accidents(acc, (7, 9), "全部")) == 2


def test_accidents_near_uses_30m_buffer():
    acc = make_acc(x=[1000, 1000, 1000], y=[29, 31, -10])
    assert len(accidents_near(acc, LineString([(0, 0), (2000, 0)]))) == 2


def test_score_routes_ranks_and_compares():
    routes = [route_on_row(0, 2, 10), route_on_row(1, 2, 12), route_on_row(2, 2, 8)]
    acc = pd.concat([acc_on_row(0, 40), acc_on_row(1, 20), acc_on_row(2, 5)], ignore_index=True)
    hits = [RestrictedHit(), RestrictedHit(), RestrictedHit(overlap_m=300)]
    s = score_routes(routes, hits, acc)
    assert s["n"].tolist() == [40, 20, 5]
    assert s["per_km"].tolist() == [20.0, 10.0, 2.5]
    assert s["rank"].tolist()[:2] == [2, 1] and pd.isna(s["rank"].iloc[2])
    assert s["restricted"].tolist() == [False, False, True]
    assert s["compare"].tolist() == ["最快路線", "比最快路線多 2 分鐘，每公里事故少 50%", "含禁行機車路段"]


def test_score_routes_more_accidents_than_fastest():
    routes = [route_on_row(0, 2, 10), route_on_row(1, 2, 13)]
    acc = pd.concat([acc_on_row(0, 10), acc_on_row(1, 15)], ignore_index=True)
    s = score_routes(routes, [RestrictedHit(), RestrictedHit()], acc)
    assert s["compare"].tolist()[1] == "比最快路線多 3 分鐘，每公里事故多 50%"


def test_score_routes_zero_accidents_on_fastest():
    routes = [route_on_row(0, 2, 10), route_on_row(1, 1.5, 11)]
    acc = acc_on_row(1, 3, km=1.5)
    s = score_routes(routes, [RestrictedHit(), RestrictedHit()], acc)
    assert s["compare"].tolist() == ["最快路線", "比最快路線多 1 分鐘，每公里事故多 2.0 起"]


def test_score_routes_counts_a1_separately():
    acc = acc_on_row(0, 4)
    acc.loc[0, "事故類別"] = "A1"
    s = score_routes([route_on_row(0, 2, 10)], [RestrictedHit()], acc)
    assert s["n_a1"].tolist() == [1] and s["n"].tolist() == [4]


def test_score_routes_all_restricted():
    routes = [route_on_row(0, 2, 10), route_on_row(1, 2, 12)]
    s = score_routes(routes, [RestrictedHit(overlap_m=100), RestrictedHit(overlap_m=60)], make_acc(時=[]))
    assert s["rank"].isna().all()
    assert s["compare"].tolist() == ["含禁行機車路段", "含禁行機車路段"]


def test_compare_text_when_time_difference_under_one_minute():
    routes = [route_on_row(0, 2, 10), route_on_row(1, 2, 10.3)]
    acc = pd.concat([acc_on_row(0, 10), acc_on_row(1, 5)], ignore_index=True)
    s = score_routes(routes, [RestrictedHit(), RestrictedHit()], acc)
    assert s["compare"].tolist()[1] == "時間與最快路線相差不到 1 分鐘，每公里事故少 50%"


def test_compare_text_similar_when_under_ten_percent():
    routes = [route_on_row(0, 2, 10), route_on_row(1, 2, 12)]
    acc = pd.concat([acc_on_row(0, 20), acc_on_row(1, 19)], ignore_index=True)
    s = score_routes(routes, [RestrictedHit(), RestrictedHit()], acc)
    assert s["compare"].tolist()[1] == "比最快路線多 2 分鐘，每公里事故相近"
