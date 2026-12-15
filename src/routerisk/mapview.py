"""folium 地圖：路線、編號熱點、沿線事故點、熱度圖三個圖層（設計文件第 7 節）。

顏色的決定與理由見 docs/visual.md。
"""

from __future__ import annotations

import math

import folium
from branca.element import MacroElement
from jinja2 import Template
import pandas as pd
import shapely
from folium.plugins import HeatMap
from pyproj import Transformer

from routerisk.hotspots import Hotspot
from routerisk.routing import Route

ROUTE_COLORS = ["#0072B2", "#6B4E16", "#EE3377"]
ROUTE_COLOR_NAMES = ["藍", "褐", "洋紅"]
HOTSPOT_COLOR = "#D55E00"
RESTRICTED_COLOR = "#222222"
HEAT_MARGIN_M = 1000
BASEMAP_OPACITY = 0.5
LAYER_NAMES = ("熱點", "沿線事故點", "事故熱度圖")

_TO_WGS84 = Transformer.from_crs("EPSG:3826", "EPSG:4326", always_xy=True)


def heat_points(acc: pd.DataFrame, lines: list, margin_m: float = HEAT_MARGIN_M) -> list[list[float]]:
    """路線範圍框外擴 margin_m 內的事故，回傳 [lat, lon]。"""
    if acc.empty or not lines:
        return []
    minx, miny, maxx, maxy = shapely.union_all(lines).bounds
    box = acc[acc["x"].between(minx - margin_m, maxx + margin_m)
              & acc["y"].between(miny - margin_m, maxy + margin_m)]
    lon, lat = _TO_WGS84.transform(box["x"].to_numpy(), box["y"].to_numpy())
    return [[float(a), float(o)] for a, o in zip(lat, lon)]


def _latlon(route: Route) -> list[list[float]]:
    return [[lat, lon] for lon, lat in route.coords]


def _label(text: str, color: str) -> folium.DivIcon:
    html = (f'<div style="display:inline-block;white-space:nowrap;background:#fff;color:#0F172A;'
            f'border:2px solid {color};border-radius:4px;padding:1px 6px;font-size:12px;'
            f'font-weight:700;">{text}</div>')
    return folium.DivIcon(html=html, icon_size=(60, 22), icon_anchor=(30, 11))


def _number(n: int) -> folium.DivIcon:
    html = (f'<div style="width:22px;height:22px;line-height:22px;text-align:center;'
            f'color:#0F172A;font-size:12px;font-weight:700;">{n}</div>')
    return folium.DivIcon(html=html, icon_size=(22, 22), icon_anchor=(11, 11))


def route_view(routes: list[Route]) -> tuple[list[float] | None, int]:
    return initial_view([p for r in routes for p in _latlon(r)])


def initial_view(pts: list[list[float]], width_px: int = 520, height_px: int = 440) -> tuple[list[float] | None, int]:
    """依路線範圍算中心點與縮放層級（緯度方向乘 1.1 近似臺北的麥卡托拉伸）。"""
    if not pts:
        return None, 12
    lats, lons = [p[0] for p in pts], [p[1] for p in pts]
    lon_span = max(max(lons) - min(lons), 1e-4)
    lat_span = max((max(lats) - min(lats)) * 1.1, 1e-4)
    zoom = int(math.log2(min(360 * width_px / (256 * lon_span), 360 * height_px / (256 * lat_span))))
    return [(min(lats) + max(lats)) / 2, (min(lons) + max(lons)) / 2], max(11, min(16, zoom))


def _label_positions(n_routes: int, pts_len: int, rid: int) -> int:
    """路線標籤錯開放在路線的 1/4、2/4、3/4 處，避免互相疊住。"""
    return min(pts_len - 1, pts_len * (rid + 1) // (n_routes + 1))


class _PhoneScroll(MacroElement):
    """手機上關掉單指拖曳：地圖幾乎占滿螢幕寬，單指滑動要能捲動頁面。雙指縮放、+／− 按鈕與點選照常。"""
    _template = Template("""{% macro script(this, kwargs) %}
        if (L.Browser.mobile) { {{ this._parent.get_name() }}.dragging.disable(); }
    {% endmacro %}""")


def build_map(routes: list[Route], scores: pd.DataFrame, hotspots: list[list[Hotspot]],
              near: list[pd.DataFrame], restricted_lines: list, heat: list[list[float]],
              selected: int, layers=frozenset({LAYER_NAMES[0]}),
              endpoints: tuple | None = None) -> folium.Map:
    """restricted_lines：路線附近的禁行機車路段（TWD97 LineString），畫成黑色虛線。
    layers：要顯示的圖層名稱。圖層開關放在 Streamlit 側（重新執行時狀態不會跑掉），
    沒選的圖層不放進地圖，減少送到瀏覽器的資料。"""
    all_pts = [p for r in routes for p in _latlon(r)]
    center, zoom = initial_view(all_pts)
    # 關掉滾輪縮放：捲動頁面經過地圖時才不會意外縮放，改用 +／− 按鈕
    m = folium.Map(location=center, zoom_start=zoom, tiles=None, control_scale=True, scroll_wheel_zoom=False)
    # OSM 底圖調淡，橘色道路與黑色鐵道虛線才不會和熱點、禁行路段的顏色搶（CartoDB 淡色底圖需要金鑰）
    folium.TileLayer("OpenStreetMap", opacity=BASEMAP_OPACITY, control=False).add_to(m)
    _PhoneScroll().add_to(m)
    # 不用 fit_bounds：地圖放在欄位裡時，Leaflet 在 iframe 量到寬度前就執行，會縮到整個城市

    order = [i for i in range(len(routes)) if i != selected] + ([selected] if selected < len(routes) else [])
    for rid in order:                       # 被選的路線最後畫，才不會被重疊的路線蓋住
        route = routes[rid]
        color = ROUTE_COLORS[rid % len(ROUTE_COLORS)]
        pts = _latlon(route)
        if rid == selected:
            folium.PolyLine(pts, color=color, weight=5, opacity=0.95, tooltip=f"路線 {rid + 1}").add_to(m)
        else:                               # 未選的路線畫得較寬、較淡，重疊時從被選路線兩側露出來
            folium.PolyLine(pts, color=color, weight=10, opacity=0.4, tooltip=f"路線 {rid + 1}").add_to(m)
        pos = _label_positions(len(routes), len(pts), rid)
        folium.Marker(pts[pos], icon=_label(f"路線 {rid + 1}", color)).add_to(m)

    for line in restricted_lines:          # 畫在路線之後的同一層，虛線讓底下的路線仍看得到
        lon, lat = _TO_WGS84.transform(*line.xy)
        folium.PolyLine(list(zip(lat, lon)), color=RESTRICTED_COLOR, weight=4, opacity=0.8,
                        dash_array="8 6", tooltip="已知的禁行機車路段").add_to(m)

    if endpoints:
        for (lon, lat), text in zip(endpoints, ("起點", "終點")):
            folium.Marker([lat, lon], icon=_label(text, "#0F172A")).add_to(m)

    if LAYER_NAMES[2] in layers and heat:
        g = folium.FeatureGroup(name=LAYER_NAMES[2])
        HeatMap(heat, radius=14, blur=18, min_opacity=0.05,
                gradient={0.3: "#FDD49E", 0.6: "#FC8D59", 1.0: "#B30000"}).add_to(g)
        g.add_to(m)

    if LAYER_NAMES[1] in layers and selected < len(near):
        g = folium.FeatureGroup(name=LAYER_NAMES[1])
        for _, a in near[selected].iterrows():
            folium.CircleMarker([a["緯度"], a["經度"]], radius=2.5, color="#334155", weight=1,
                                fill=True, fill_color="#FFFFFF", fill_opacity=1,
                                popup=f"{a['發生日期']} {a['發生時間']} {a['主要肇因']}").add_to(g)
        g.add_to(m)

    if LAYER_NAMES[0] in layers and selected < len(hotspots):
        g = folium.FeatureGroup(name=LAYER_NAMES[0])
        for h in hotspots[selected]:
            folium.CircleMarker([h.lat, h.lon], radius=min(8 + 2.5 * h.n ** 0.5, 22), color=HOTSPOT_COLOR,
                                weight=2, fill=True, fill_color=HOTSPOT_COLOR, fill_opacity=0.9,
                                tooltip=f"熱點 {h.number}：{h.n} 起").add_to(g)
            folium.Marker([h.lat, h.lon], icon=_number(h.number)).add_to(g)
        g.add_to(m)
    return m
