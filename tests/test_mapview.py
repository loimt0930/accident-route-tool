import re

import folium
import pandas as pd
from pyproj import Transformer
from shapely import LineString

from routerisk.hotspots import Hotspot
from routerisk.mapview import (
    HOTSPOT_COLOR,
    LAYER_NAMES,
    RESTRICTED_COLOR,
    ROUTE_COLORS,
    build_map,
    heat_points,
)
from routerisk.routing import Route
from routerisk.scoring import score_routes

_TO_WGS84 = Transformer.from_crs("EPSG:3826", "EPSG:4326", always_xy=True)
X0, Y0 = 300000, 2770000


def make_acc(x, y):
    lonlat = [_TO_WGS84.transform(a, b) for a, b in zip(x, y)]
    return pd.DataFrame({"x": x, "y": y, "經度": [p[0] for p in lonlat], "緯度": [p[1] for p in lonlat],
                         "時": 12, "天候": "晴", "事故類別": "A2", "發生日期": "20250101",
                         "發生時間": "083000", "主要肇因": "未保持行車安全距離"})


def hotspot(number, x, y):
    lon, lat = _TO_WGS84.transform(x, y)
    return Hotspot(number, 6, 0, lon, lat, [("未保持行車安全距離", 0.5)], "追撞",
                   {"上午尖峰": 6, "下午尖峰": 0, "夜間": 0, "其他時段": 0}, "某路口", [0, 1])


def rendered(m) -> str:
    """folium 把 DivIcon 的 HTML 以 JSON 字串嵌入，先還原 \\uXXXX 跳脫再比對。"""
    return re.sub(r"\\u([0-9a-fA-F]{4})", lambda g: chr(int(g.group(1), 16)), m.get_root().render())


def sample_inputs():
    routes = []
    for row in range(3):
        xy = [(X0 + 100 * i, Y0 + 1000 * row) for i in range(21)]
        routes.append(Route([_TO_WGS84.transform(x, y) for x, y in xy], 2000, 600 + 60 * row, {}))
    near = [make_acc([X0 + 100, X0 + 900], [Y0 + 1000 * r] * 2) for r in range(3)]
    restricted_lines = [LineString([(X0, Y0 + 2500), (X0 + 800, Y0 + 2500)])]
    scores = score_routes(routes, pd.concat(near, ignore_index=True))
    hotspots = [[hotspot(1, X0 + 100, Y0), hotspot(2, X0 + 900, Y0)], [], []]
    heat = heat_points(pd.concat(near, ignore_index=True), [LineString([(X0, Y0), (X0 + 2000, Y0)])])
    return dict(routes=routes, scores=scores, hotspots=hotspots, near=near,
                restricted_lines=restricted_lines, heat=heat)


def groups_of(m):
    return {c.layer_name for c in m._children.values() if isinstance(c, folium.FeatureGroup)}


def test_only_hotspot_layer_by_default():
    assert groups_of(build_map(**sample_inputs(), selected=0)) == {LAYER_NAMES[0]}


def test_selected_layers_are_drawn():
    m = build_map(**sample_inputs(), selected=0, layers=set(LAYER_NAMES))
    assert groups_of(m) == set(LAYER_NAMES)


def test_endpoint_markers():
    html = rendered(build_map(**sample_inputs(), selected=0, endpoints=((121.5, 25.0), (121.6, 25.1))))
    assert ">起點<" in html and ">終點<" in html


def test_hotspot_numbers_rendered():
    html = rendered(build_map(**sample_inputs(), selected=0))
    assert ">1<" in html and ">2<" in html


def test_route_number_labels_rendered():
    html = rendered(build_map(**sample_inputs(), selected=0))
    assert all(f">路線 {i}<" in html for i in (1, 2, 3))


def test_nearby_restricted_roads_drawn_dashed():
    html = rendered(build_map(**sample_inputs(), selected=0))
    assert RESTRICTED_COLOR in html and "dashArray" in html
    assert "已知的禁行機車路段" in html


def test_no_restricted_roads_nearby():
    html = build_map(**{**sample_inputs(), "restricted_lines": []}, selected=0).get_root().render()
    assert RESTRICTED_COLOR not in html


def test_palette_is_distinct():
    colors = ROUTE_COLORS + [HOTSPOT_COLOR, RESTRICTED_COLOR]
    assert len(ROUTE_COLORS) == 3 and len(set(c.lower() for c in colors)) == 5


def test_heat_points_clip_to_margin():
    acc = make_acc([X0, X0 + 500, X0 + 5000], [Y0, Y0, Y0])
    pts = heat_points(acc, [LineString([(X0, Y0), (X0 + 100, Y0)])], margin_m=1000)
    assert len(pts) == 2
    assert 24.5 < pts[0][0] < 25.5 and 121 < pts[0][1] < 122       # [lat, lon]


def test_selected_route_drawn_last():
    m = build_map(**sample_inputs(), selected=0)
    lines = [c for c in m._children.values() if isinstance(c, folium.PolyLine) and c.options.get("color") in ROUTE_COLORS]
    assert lines[-1].options["color"] == ROUTE_COLORS[0]
    assert lines[-1].options["weight"] < lines[0].options["weight"]     # 未選的路線較寬、在下層


def test_phone_swipe_scrolls_page_not_map():
    # 手機上地圖幾乎占滿寬度，單指滑動要捲頁面；雙指縮放與點選照常
    html = rendered(build_map(**sample_inputs(), selected=0))
    assert "L.Browser.mobile" in html and "dragging.disable()" in html
