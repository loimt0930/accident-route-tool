"""網址參數與回報連結。

起訖點寫進網址（?from=…&to=…），可以存成書籤或分享：常用地點寫名稱，其他地點寫「經度,緯度」。
"""

from __future__ import annotations

import re
from urllib.parse import quote, urlencode

from routerisk.geocode import COMMON_KIND, Place
from routerisk.places import PLACES

ISSUE_URL = "https://github.com/loimt0930/accident-route-tool/issues/new"
URL_KIND = "網址"
_COORDS = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$")


def encode_point(place: Place) -> str:
    """常用地點寫名稱，其他地點寫到小數第 5 位（約 1 公尺）的「經度,緯度」。"""
    if place.kind == COMMON_KIND and place.label in PLACES:
        return place.label
    lon, lat = place.lonlat
    return f"{lon:.5f},{lat:.5f}"


def decode_point(text: str) -> Place | None:
    """讀不懂時回傳 None；範圍檢查交給畫面，和其他輸入方式一樣提示換地點。"""
    text = (text or "").strip()
    if text in PLACES:
        return Place(text, PLACES[text], COMMON_KIND)
    m = _COORDS.match(text)
    if not m:
        return None
    lon, lat = float(m.group(1)), float(m.group(2))
    return Place(f"網址指定的位置（{lat:.4f}, {lon:.4f}）", (lon, lat), URL_KIND)


def report_url(start: Place, end: Place) -> str:
    """預先填好起訖點的 GitHub issue 連結，讓使用者回報禁行路段或路線錯誤。"""
    title = f"路段回報：{start.label}→{end.label}"
    body = (f"起點：{start.label}（{encode_point(start)}）\n"
            f"終點：{end.label}（{encode_point(end)}）\n\n"
            "有問題的路段（路名、哪一條路線）：\n\n"
            "問題是什麼（例如禁行機車、單行道方向、路不通）：\n\n"
            "依據（現場標誌、公告連結等）：\n")
    return f"{ISSUE_URL}?{urlencode({'title': title, 'body': body}, quote_via=quote)}"
