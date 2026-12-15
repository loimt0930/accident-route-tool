import pandas as pd
from pyproj import Transformer
from shapely import LineString

from routerisk.routing import Route
from routerisk.scoring import (ONLY_ROUTE_TEXT, accidents_near, filter_accidents, in_period, score_routes,
                               summary_text)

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
    s = score_routes(routes, acc)
    assert s["n"].tolist() == [40, 20, 5]
    assert s["per_km"].tolist() == [20.0, 10.0, 2.5]
    assert s["rank"].tolist() == [3, 2, 1]
    assert "restricted" not in s.columns
    assert s["compare"].tolist() == ["比最快路線多 2 分鐘，每公里事故多 700%",
                                     "比最快路線多 4 分鐘，每公里事故多 300%", "最快路線"]


def test_score_routes_more_accidents_than_fastest():
    routes = [route_on_row(0, 2, 10), route_on_row(1, 2, 13)]
    acc = pd.concat([acc_on_row(0, 10), acc_on_row(1, 15)], ignore_index=True)
    s = score_routes(routes, acc)
    assert s["compare"].tolist()[1] == "比最快路線多 3 分鐘，每公里事故多 50%"


def test_score_routes_zero_accidents_on_fastest():
    routes = [route_on_row(0, 2, 10), route_on_row(1, 1.5, 11)]
    acc = acc_on_row(1, 3, km=1.5)
    s = score_routes(routes, acc)
    assert s["compare"].tolist() == ["最快路線", "比最快路線多 1 分鐘，每公里事故多 2.0 起"]


def test_score_routes_counts_a1_separately():
    acc = acc_on_row(0, 4)
    acc.loc[0, "事故類別"] = "A1"
    s = score_routes([route_on_row(0, 2, 10)], acc)
    assert s["n_a1"].tolist() == [1] and s["n"].tolist() == [4]


def test_compare_text_when_time_difference_under_one_minute():
    routes = [route_on_row(0, 2, 10), route_on_row(1, 2, 10.3)]
    acc = pd.concat([acc_on_row(0, 10), acc_on_row(1, 5)], ignore_index=True)
    s = score_routes(routes, acc)
    assert s["compare"].tolist()[1] == "時間與最快路線相差不到 1 分鐘，每公里事故少 50%"


def test_compare_text_similar_when_under_ten_percent():
    routes = [route_on_row(0, 2, 10), route_on_row(1, 2, 12)]
    acc = pd.concat([acc_on_row(0, 20), acc_on_row(1, 19)], ignore_index=True)
    s = score_routes(routes, acc)
    assert s["compare"].tolist()[1] == "比最快路線多 2 分鐘，每公里事故相近"


LABEL = lambda rid: f"路線 {rid + 1}（{'甲乙丙'[rid]}）"     # 和 app 的 route_label 同格式


def test_only_one_route():
    s = score_routes([route_on_row(1, 2, 12)], acc_on_row(1, 6))
    assert s["compare"].tolist() == [ONLY_ROUTE_TEXT] and ONLY_ROUTE_TEXT == "只找到這一條路線"
    assert s["rank"].tolist() == [1]
    text = summary_text(s, LABEL)
    assert "最快" not in text and "最少" not in text and "禁行" not in text
    assert text.startswith("在目前的時段與天候條件下，只找到這一條路線：路線 1（甲），每公里事故 3.0 起。")


def test_zero_accidents_on_both_routes_is_a_tie_ranked_by_time():
    routes = [route_on_row(0, 2, 12), route_on_row(1, 2, 10), route_on_row(2, 2, 11)]
    acc = acc_on_row(2, 4)
    s = score_routes(routes, acc)
    assert s["rank"].tolist() == [2, 1, 3]                       # 同為 0 起時，快的排前面
    assert s["compare"].tolist() == ["比最快路線多 2 分鐘，每公里事故同為 0 起", "最快路線",
                                     "比最快路線多 1 分鐘，每公里事故多 2.0 起"]


def test_summary_when_no_accident_matches():
    routes = [route_on_row(0, 2, 10), route_on_row(1, 2, 12)]
    s = score_routes(routes, make_acc(時=[]))
    text = summary_text(s, LABEL)
    assert text.startswith("在目前的時段與天候條件下，候選路線沿線都沒有符合條件的事故")
    assert "最少" not in text and "可騎" not in text


def test_summary_best_is_also_fastest():
    routes = [route_on_row(0, 2, 10), route_on_row(1, 2, 12)]
    acc = pd.concat([acc_on_row(0, 10), acc_on_row(1, 20)], ignore_index=True)
    s = score_routes(routes, acc)
    assert summary_text(s, LABEL) == "在目前的時段與天候條件下，路線 1（甲）每公里事故最少（5.0 起），也是最快的路線。"


def test_summary_best_is_slower():
    routes = [route_on_row(0, 2, 10), route_on_row(1, 2, 12)]
    acc = pd.concat([acc_on_row(0, 20), acc_on_row(1, 10)], ignore_index=True)
    text = summary_text(score_routes(routes, acc), LABEL)
    assert text.startswith("在目前的時段與天候條件下，路線 2（乙）每公里事故最少（5.0 起），比最快路線多 2 分鐘")
