"""雙北機車通勤路線事故比較工具。

執行：streamlit run app.py
起訖點可以輸入地址或地名（Photon，routerisk/geocode.py）、選常用地點，或在地圖上點選；
路線由工具在 OpenStreetMap 機車路網上計算（routerisk/router.py）。
"""

from __future__ import annotations

import json
import math
import re
import sys
from pathlib import Path

import pandas as pd
import streamlit as st
from streamlit_folium import st_folium
from streamlit_searchbox import st_searchbox

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from routerisk import geocode, links, router  # noqa: E402
from routerisk.accidents import BBOX  # noqa: E402
from routerisk.hotspots import find_hotspots  # noqa: E402
from routerisk.mapview import LAYER_NAMES, ROUTE_COLOR_NAMES, build_map, heat_points, route_view  # noqa: E402
from routerisk.places import DEMO_PAIRS, PLACES  # noqa: E402
from routerisk.restricted import restricted_near  # noqa: E402
from routerisk.scoring import (  # noqa: E402
    PERIODS, WEATHERS, accidents_near, filter_accidents, route_line, score_routes, summary_text,
)

PROCESSED = ROOT / "data" / "processed"
CUSTOM = "自訂"
DISTRICT = re.compile(r"^(臺北市|新北市)(\S{1,3}?區)")
RESTRICTED_MARGIN_M = 300
GEOCODE_TEXT = {
    "failed": "地址搜尋暫時無法使用，請改選常用地點或在地圖上點選。",
    "empty": "找不到符合的地點，可以只寫路名或地標再試一次，或改選常用地點、在地圖上點選。",
}

st.set_page_config(layout="wide", page_title="機車通勤路線事故比較")


@st.cache_data
def load_accidents() -> pd.DataFrame:
    return pd.read_parquet(PROCESSED / "accidents_taipei.parquet")


@st.cache_data
def load_restricted() -> pd.DataFrame:
    return pd.read_parquet(PROCESSED / "restricted_roads.parquet")


@st.cache_resource(show_spinner="載入路網中……")
def get_graph():
    return router.load_cached_graph()


@st.cache_data(show_spinner="計算路線中……", max_entries=500)
def compute_routes(start, end):
    return router.find_routes(get_graph(), start, end)


def in_bbox(lonlat) -> bool:
    lon, lat = lonlat
    return BBOX["lon"][0] <= lon <= BBOX["lon"][1] and BBOX["lat"][0] <= lat <= BBOX["lat"][1]


def route_label(rid: int) -> str:
    return f"路線 {rid + 1}（{ROUTE_COLOR_NAMES[rid % len(ROUTE_COLOR_NAMES)]}）"


def period_label(name: str) -> str:
    if name in PERIODS and name != "全天":
        a, b = PERIODS[name]
        return f"{name}（{a}–{b} 時）"
    return name


def split_place(place: str) -> tuple[str, str]:
    """「臺北市中正區中山南路 / 臺北市中正區信義路1段」→（「中山南路 / 信義路1段」,「臺北市中正區」）。"""
    parts = [p.strip() for p in place.split("/")]
    m = DISTRICT.match(parts[0])
    district = "".join(m.groups()) if m else ""
    return " / ".join(DISTRICT.sub("", p) for p in parts), district


# ---------- 側欄 ----------
COMMON = geocode.common_places()
URL_KEYS = {"起點": "from", "終點": "to"}
# 目前選定的起訖點：第一次載入時讀網址（書籤、分享的連結），讀不到就用第一組示範起訖點；
# 之後搜尋框選了就更新
if "picked" not in st.session_state:
    initial = {
        "起點": geocode.Place(DEMO_PAIRS[0][0], PLACES[DEMO_PAIRS[0][0]], geocode.COMMON_KIND),
        "終點": geocode.Place(DEMO_PAIRS[0][1], PLACES[DEMO_PAIRS[0][1]], geocode.COMMON_KIND),
    }
    notes = []
    for target, key in URL_KEYS.items():
        if key in st.query_params:
            place = links.decode_point(st.query_params[key])
            if place is None:
                notes.append(f"網址裡的{target}無法辨識，改用預設地點。")
            else:
                initial[target] = place
    st.session_state["picked"] = initial
    st.session_state["url_notes"] = notes
picked = st.session_state["picked"]


def search_places(term: str):
    places, status = geocode.suggest(term)
    st.session_state["geocode_status"] = status
    return [(p.label, p) for p in places]


def on_pick(target: str):
    def submit(place):
        if isinstance(place, geocode.Place):
            st.session_state["picked"][target] = place
            st.session_state["geocode_status"] = "ok"                     # 選好了，之前的搜尋提示不再適用
            st.session_state.setdefault("clicks", {}).pop(target, None)   # 新選的地點取代之前的地圖點選
            st.session_state["url_notes"] = []
    return submit


def swap_ends():
    """起訖對調（回程用）。地圖點選跟著對調；兩個搜尋框清空，以側欄的「起點：…」為準。"""
    p = st.session_state["picked"]
    p["起點"], p["終點"] = p["終點"], p["起點"]
    other = {"起點": "終點", "終點": "起點"}
    st.session_state["clicks"] = {other[k]: v for k, v in st.session_state.get("clicks", {}).items()}
    for target in ("起點", "終點"):
        st.session_state.pop(f"search_{target}", None)   # 刪掉搜尋框的狀態，下次重畫成空白


with st.sidebar:
    st.header("路線條件")
    for target in ("起點", "終點"):
        st_searchbox(search_places, label=target, placeholder="輸入地址或地名",
                     default_options=[(p.label, p) for p in COMMON], debounce=300,
                     submit_function=on_pick(target), key=f"search_{target}")
        st.caption(f"{target}：{picked[target].label}")
    st.button("起訖對調", key="swap", on_click=swap_ends, help="回程時用，地圖點選的位置也會跟著對調。")
    for note in st.session_state.get("url_notes", []):
        st.caption(note)
    notice = GEOCODE_TEXT.get(st.session_state.get("geocode_status", "ok"))
    if notice:
        st.caption(notice)
    start, end = picked["起點"].lonlat, picked["終點"].lonlat

    click_target = st.radio("點地圖時設定", ["不使用", "起點", "終點"], horizontal=True)
    clicks = st.session_state.setdefault("clicks", {})
    for target in ("起點", "終點"):
        if clicks.get(target):
            lon, lat = clicks[target]
            # 點選的位置會蓋掉搜尋框的選擇，要說清楚
            st.caption(f"{target}改用地圖點選的位置（{lat:.4f}, {lon:.4f}），搜尋框的選擇暫時不使用。")
            if target == "起點":
                start = tuple(clicks[target])
            else:
                end = tuple(clicks[target])
    if clicks and st.button("清除地圖點選"):
        st.session_state["clicks"] = {}
        st.rerun()

    # 實際使用的起訖點（地圖點選優先）寫回網址，複製網址就能分享或存成書籤
    ends = dict(picked)
    for target, lonlat in clicks.items():
        if lonlat:
            lon, lat = lonlat
            ends[target] = geocode.Place(f"地圖點選的位置（{lat:.4f}, {lon:.4f}）", (lon, lat), "地圖點選")
    st.query_params.from_dict({URL_KEYS[t]: links.encode_point(p) for t, p in ends.items()})

    snaps = {}
    for target, p in (("起點", start), ("終點", end)):
        if in_bbox(p):
            snaps[target] = router.snap(get_graph(), p)
            if snaps[target].dist_m > router.FAR_SNAP_M:
                st.caption(f"{target}的定位點離道路較遠（約 {snaps[target].dist_m:,.0f} 公尺），"
                           "路線從最近的道路起算。")

    period_name = st.selectbox("時段", [*PERIODS, CUSTOM], format_func=period_label)
    if period_name == CUSTOM:
        c1, c2 = st.columns(2)
        h1 = c1.number_input("開始（時）", 0, 23, 7)
        h2 = c2.number_input("結束（時）", 0, 23, 9,
                             help="不含結束的那一小時；結束早於開始代表跨午夜，例如 22 → 6。")
        if h1 == h2:
            st.warning("開始與結束相同，暫時沿用上一次的時段。")
            period = st.session_state.get("last_period", PERIODS["全天"])
        else:
            period = (int(h1), int(h2))
    else:
        period = PERIODS[period_name]
    st.session_state["last_period"] = period
    weather = st.selectbox("天候", list(WEATHERS))
    st.caption("起訖點可輸入地址或地名、選常用地點，或在地圖上點選。門牌號碼常查不到，這時會定位到那條路。"
               "網址會記下目前的起訖點，可以存成書籤或分享。")
    st.markdown(f"[回報路段錯誤]({links.report_url(ends['起點'], ends['終點'])})："
                "路線經過禁行機車路段、單行道方向不對等，可以在 GitHub 回報（需要 GitHub 帳號）。")

st.title("雙北機車通勤路線事故比較")
st.caption("比較同一組起訖點的候選路線，沿線過去一年（114 年）的機車事故多寡。"
           "本工具只呈現過去事故紀錄，不代表未來一定安全。")
st.markdown(f"目前比較：{ends['起點'].label} → {ends['終點'].label}。"
            "起訖點、時段與天候在左側欄設定，手機上點左上角的 » 打開。")
tab_routes, tab_explain = st.tabs(["路線比較", "資料與方法說明"])

# ---------- 說明分頁（先畫，路線分頁中途停止時說明仍在） ----------
with tab_explain:
    report = json.loads((PROCESSED / "cleaning_report.json").read_text(encoding="utf-8"))
    summary = json.loads((PROCESSED / "restricted_summary.json").read_text(encoding="utf-8"))
    text = (ROOT / "src" / "routerisk" / "explain.md").read_text(encoding="utf-8")
    body, _ = st.columns([2, 1])
    body.markdown(text.format(n_final=report["最終事故數"], n_a1=report["其中 A1"],
                              explicit=summary["explicit"], inferred=summary["inferred"]))

# ---------- 路線比較分頁 ----------
with tab_routes:
    # 停下來時地圖不會畫，點地圖造成的問題要從側欄改回來
    fix_hint = "可按側欄的「清除地圖點選」，或在搜尋框重新選擇。" if clicks else "請在搜尋框重新選擇。"
    outside = [t for t, p in (("起點", start), ("終點", end)) if not in_bbox(p)]
    if outside:
        st.warning(f"{'與'.join(outside)}在雙北範圍外，請換一個地點。{fix_hint}")
        st.stop()
    a, b = snaps["起點"], snaps["終點"]
    if math.hypot(a.xy[0] - b.xy[0], a.xy[1] - b.xy[1]) < router.SAME_POINT_M:
        st.warning(f"起點與終點相同，請選擇不同的地點。{fix_hint}")
        st.stop()

    routes = compute_routes(start, end)
    if not routes:
        st.warning(f"找不到這組起訖點之間的機車路線，請換一個地點。{fix_hint}")
        st.stop()

    acc = filter_accidents(load_accidents(), period, weather)
    scores = score_routes(routes, acc)
    lines = [route_line(r) for r in routes]
    near = [accidents_near(acc, ln) for ln in lines]
    hotspots = [find_hotspots(n, ln) for n, ln in zip(near, lines)]

    default_rid = int(scores.loc[scores["rank"] == 1, "route_id"].iloc[0])
    context = (start, end, period, weather)
    labels = [route_label(i) for i in range(len(routes))]
    if st.session_state.get("context") != context or st.session_state.get("selected_route") not in labels:
        st.session_state["context"] = context
        st.session_state["selected_route"] = labels[default_rid]

    st.markdown(summary_text(scores, route_label))

    # 比較表，依排名排序
    s = scores.sort_values("rank")
    table = pd.DataFrame({
        "排名": [str(int(r)) for r in s["rank"]],
        "路線": [route_label(int(i)) for i in s["route_id"]],
        "每公里事故（起）": s["per_km"],             # 排名依據放前面，手機上不用往右捲就看得到
        "時間（分）": s["minutes"],
        "距離（公里）": s["km"],
        "事故數": s["n"],
        "死亡事故（A1）": s["n_a1"],
        "比較": s["compare"],
    })
    st.dataframe(table, hide_index=True, width="stretch", column_config={
        "時間（分）": st.column_config.NumberColumn(format="%.1f"),
        "距離（公里）": st.column_config.NumberColumn(format="%.1f"),
        "每公里事故（起）": st.column_config.NumberColumn(format="%.1f"),
        "比較": st.column_config.TextColumn(width="large"),
    })
    hours = "" if period_name == "全天" else f"（{period[0]}–{period[1]} 時）"
    st.caption(f"事故條件：{period_name}{hours}、天候{weather}。每公里事故是路線兩側 30 公尺內的事故數除以路線長度，"
               "排名依每公里事故由少到多。路線由工具在 OpenStreetMap 道路上計算，已避開已知的禁行機車路段，"
               "行車時間是估計值。")

    map_col, list_col = st.columns([3, 2], gap="medium")

    with list_col:
        # 選項直接用路線名稱，螢幕閱讀器才不會念成 0、1、2
        selected = labels.index(st.radio("地圖與熱點清單顯示的路線", labels, key="selected_route"))
        spots = hotspots[selected]
        with st.container(height=520, border=False):
            if not spots:
                st.info("這條路線沒有符合條件的熱點。")
            for h in spots:
                road, district = split_place(h.place)
                st.markdown(f"**{h.number}. {road}**")
                st.caption(f"{district}　{h.n} 起事故，其中死亡事故 {h.n_a1} 起")
                if h.causes:
                    for cause, share in h.causes:
                        st.progress(min(share, 1.0), text=f"{cause}　{round(share * 100)}%")
                else:
                    st.caption("肇因皆未判明")
                kind = h.accident_type or "—"
                if period_name == "全天":
                    counts = "、".join(f"{k} {v} 起" for k, v in h.period_counts.items())
                    st.caption(f"{counts}；最常見型態：{kind}")
                else:
                    st.caption(f"最常見型態：{kind}")

    with map_col:
        layers = st.pills("地圖圖層", LAYER_NAMES, selection_mode="multi", default=[LAYER_NAMES[0]],
                          key="layers")
        nearby_bans = restricted_near(load_restricted(), lines, RESTRICTED_MARGIN_M)
        m = build_map(routes, scores, hotspots, near, nearby_bans, heat_points(acc, lines), selected,
                      layers=set(layers or []), endpoints=(start, end))
        center, zoom = route_view(routes)        # 明確指定，streamlit-folium 才不會沿用舊的視角
        out = st_folium(m, height=520, use_container_width=True, returned_objects=["last_clicked"],
                        center=center, zoom=zoom, key="map")
        st.caption("粗線是目前選的路線，淡色寬線是其他候選路線。黑色虛線：路線附近已知的禁行機車路段，路線不會經過。"
                   "橘色圓圈：熱點，越大事故越多，數字對應右側清單。熱度圖越紅代表事故越密集，只用來看周邊分布。")
        if click_target != "不使用" and out and out.get("last_clicked"):
            p = out["last_clicked"]
            lonlat = (round(p["lng"], 5), round(p["lat"], 5))
            if st.session_state.get("last_click_seen") != lonlat:
                st.session_state["last_click_seen"] = lonlat
                st.session_state["clicks"][click_target] = lonlat
                st.rerun()
