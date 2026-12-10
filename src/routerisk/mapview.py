"""folium 地圖：路線、編號熱點、沿線事故點、熱度圖三個圖層（設計文件第 7 節）。

顏色的決定與理由見 docs/visual.md。
"""

from __future__ import annotations

import folium
import pandas as pd
import shapely
from folium.plugins import HeatMap
from pyproj import Transformer

from routerisk.hotspots import Hotspot
from routerisk.restricted import RestrictedHit
from routerisk.routing import Route

ROUTE_COLORS = ["#0072B2", "#6B4E16", "#EE3377"]
HOTSPOT_COLOR = "#D55E00"
RESTRICTED_COLOR = "#222222"
HEAT_MARGIN_M = 1000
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
            f'color:#fff;font-size:12px;font-weight:700;">{n}</div>')
    return folium.DivIcon(html=html, icon_size=(22, 22), icon_anchor=(11, 11))


def build_map(routes: list[Route], scores: pd.DataFrame, hotspots: list[list[Hotspot]],
              near: list[pd.DataFrame], hits: list[RestrictedHit], heat: list[list[float]],
              selected: int) -> folium.Map:
    m = folium.Map(tiles="OpenStreetMap", control_scale=True)
    all_pts = [p for r in routes for p in _latlon(r)]
    if all_pts:
        lats, lons = [p[0] for p in all_pts], [p[1] for p in all_pts]
        m.fit_bounds([[min(lats), min(lons)], [max(lats), max(lons)]])

    for rid, route in enumerate(routes):
        color = ROUTE_COLORS[rid % len(ROUTE_COLORS)]
        pts = _latlon(route)
        folium.PolyLine(pts, color=color, weight=6 if rid == selected else 4,
                        opacity=0.95 if rid == selected else 0.7,
                        tooltip=f"路線 {rid + 1}").add_to(m)
        folium.Marker(pts[len(pts) // 2], icon=_label(f"路線 {rid + 1}", color)).add_to(m)
        for line in hits[rid].lines if hits[rid].flagged else []:
            lon, lat = _TO_WGS84.transform(*line.xy)
            folium.PolyLine(list(zip(lat, lon)), color=RESTRICTED_COLOR, weight=5,
                            dash_array="8 6", tooltip="禁行機車路段").add_to(m)

    g_hot = folium.FeatureGroup(name=LAYER_NAMES[0], show=True)
    g_acc = folium.FeatureGroup(name=LAYER_NAMES[1], show=False)
    g_heat = folium.FeatureGroup(name=LAYER_NAMES[2], show=False)

    for h in hotspots[selected] if selected < len(hotspots) else []:
        folium.CircleMarker([h.lat, h.lon], radius=8 + 2.5 * h.n ** 0.5, color=HOTSPOT_COLOR,
                            weight=2, fill=True, fill_color=HOTSPOT_COLOR, fill_opacity=0.75,
                            tooltip=f"熱點 {h.number}：{h.n} 起").add_to(g_hot)
        folium.Marker([h.lat, h.lon], icon=_number(h.number)).add_to(g_hot)

    if selected < len(near):
        for _, a in near[selected].iterrows():
            folium.CircleMarker([a["緯度"], a["經度"]], radius=3, color="#334155", weight=1,
                                fill=True, fill_opacity=0.8,
                                popup=f"{a['發生日期']} {a['發生時間']} {a['主要肇因']}").add_to(g_acc)

    if heat:
        HeatMap(heat, radius=14, blur=18, min_opacity=0.3).add_to(g_heat)

    for g in (g_hot, g_acc, g_heat):
        g.add_to(m)
    folium.LayerControl(position="bottomright", collapsed=False).add_to(m)
    return m
