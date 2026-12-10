"""雙北機車通勤路線事故比較工具（設計文件第 7 節）。

執行：streamlit run app.py
有 .streamlit/secrets.toml 的 GRAPHHOPPER_KEY 時是本機版（可在地圖上點選起訖點），
沒有時是雲端版（只能選常用地點，路線讀取預先算好的快取）。
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from routerisk import routing  # noqa: E402
from routerisk.candidates import get_candidates  # noqa: E402
from routerisk.hotspots import find_hotspots  # noqa: E402
from routerisk.mapview import LAYER_NAMES, ROUTE_COLOR_NAMES, build_map, heat_points, route_view  # noqa: E402
from routerisk.places import DEMO_PAIRS, PLACES, cache_dir, cached_destinations  # noqa: E402
from routerisk.restricted import match_restricted  # noqa: E402
from routerisk.scoring import (  # noqa: E402
    PERIODS, WEATHERS, accidents_near, filter_accidents, route_line, score_routes, summary_text,
)

PROCESSED = ROOT / "data" / "processed"
CUSTOM = "自訂"
DISTRICT = re.compile(r"^(臺北市|新北市)(\S{1,3}?區)")

st.set_page_config(layout="wide", page_title="機車通勤路線事故比較")


@st.cache_data
def load_accidents() -> pd.DataFrame:
    return pd.read_parquet(PROCESSED / "accidents_taipei.parquet")


@st.cache_data
def load_restricted() -> pd.DataFrame:
    return pd.read_parquet(PROCESSED / "restricted_roads.parquet")


@st.cache_data(show_spinner="向路線服務查詢中……")
def fetch_live(start, end, key, _restricted) -> list[routing.Route]:
    return get_candidates(start, end, key, _restricted)


def graphhopper_key() -> str | None:
    try:
        return st.secrets["GRAPHHOPPER_KEY"]
    except Exception:
        return None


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
key = graphhopper_key()
local = key is not None
names = list(PLACES)

with st.sidebar:
    st.header("路線條件")
    start_name = st.selectbox("起點", names, index=names.index(DEMO_PAIRS[0][0]))
    end_options = [n for n in names if n != start_name] if local else cached_destinations(start_name)
    prev_end = st.session_state.get("end_name", DEMO_PAIRS[0][1])
    end_name = None
    if end_options:
        end_name = st.selectbox("終點", end_options,
                                index=end_options.index(prev_end) if prev_end in end_options else 0)
        st.session_state["end_name"] = end_name
    else:
        st.warning("從這個起點出發的路線尚未預先計算，請換一個起點。")
    start = PLACES[start_name]
    end = PLACES[end_name] if end_name else None

    if local:
        click_target = st.radio("點地圖時設定", ["不使用", "起點", "終點"], horizontal=True)
        clicks = st.session_state.setdefault("clicks", {})
        for target in ("起點", "終點"):
            if clicks.get(target):
                lon, lat = clicks[target]
                # 點選的位置會蓋掉下拉選單，要說清楚，否則換選單沒反應會以為壞掉
                st.caption(f"{target}改用地圖點選的位置（{lat:.4f}, {lon:.4f}），下拉選單暫時不使用。")
                if target == "起點":
                    start, start_name = clicks[target], "地圖點選的起點"
                else:
                    end, end_name = clicks[target], "地圖點選的終點"
        if clicks and st.button("清除地圖點選"):
            st.session_state["clicks"] = {}
            st.rerun()
        if start == end:
            st.warning("起點與終點相同，請選擇不同的地點。")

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
    st.caption("本機版：可在地圖上點選任意起訖點。" if local else "雲端版：只列出已預先計算路線的地點。")

st.title("雙北機車通勤路線事故比較")
st.caption("比較同一組起訖點的候選路線，沿線過去一年（114 年）的機車事故多寡。"
           "本工具只呈現過去事故紀錄，不代表未來一定安全。")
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
    if end is None:
        st.info("請在左側選擇其他起點。")
        st.stop()
    if start == end:
        st.warning("起點與終點相同，請選擇不同的地點。")
        st.stop()

    routes = routing.load_cached(cache_dir(), start, end)
    if routes is None:
        if not local:
            st.warning("這組起訖點尚未預先計算。")
            st.stop()
        try:
            routes = fetch_live(start, end, key, load_restricted())
        except routing.GraphHopperError as e:
            st.error(f"路線服務暫時無法使用：{e}")
            st.stop()
        if routes:
            routing.save_cached(cache_dir(), start, end, routes)     # 重開伺服器後同一組不必再花額度
    if not routes:
        st.warning("路線服務沒有回傳任何路線。")
        st.stop()

    restricted = load_restricted()
    hits = [match_restricted(r, restricted) for r in routes]
    acc = filter_accidents(load_accidents(), period, weather)
    scores = score_routes(routes, hits, acc)
    lines = [route_line(r) for r in routes]
    near = [accidents_near(acc, ln) for ln in lines]
    hotspots = [find_hotspots(n, ln) for n, ln in zip(near, lines)]

    ranked = scores.loc[scores["rank"] == 1, "route_id"]
    default_rid = int(ranked.iloc[0]) if len(ranked) else 0
    context = (start, end, period, weather)
    labels = [route_label(i) for i in range(len(routes))]
    if st.session_state.get("context") != context or st.session_state.get("selected_route") not in labels:
        st.session_state["context"] = context
        st.session_state["selected_route"] = labels[default_rid]

    # 結論
    if all(h.flagged for h in hits):
        st.warning(f"這組起訖點的 {len(routes)} 條候選路線都經過禁行機車路段（地圖上的黑色虛線），"
                   "機車不能照這些路線行駛，因此不排名。下方數字只供參考。")
    else:
        st.markdown(summary_text(scores, route_label))

    # 比較表，依排名排序，禁行的放最後
    s = scores.loc[scores.sort_values("rank", na_position="last").index]
    table = pd.DataFrame({
        "排名": [str(int(r)) if pd.notna(r) else "—" for r in s["rank"]],
        "路線": [route_label(int(i)) for i in s["route_id"]],
        "時間（分）": s["minutes"],
        "距離（公里）": s["km"],
        "每公里事故（起）": s["per_km"],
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
               "排名依每公里事故由少到多，經過禁行機車路段的路線不排名。")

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
        m = build_map(routes, scores, hotspots, near, hits, heat_points(acc, lines), selected,
                      layers=set(layers or []), endpoints=(start, end))
        center, zoom = route_view(routes)        # 明確指定，streamlit-folium 才不會沿用舊的視角
        out = st_folium(m, height=520, use_container_width=True, returned_objects=["last_clicked"],
                        center=center, zoom=zoom, key="map")
        st.caption("粗線是目前選的路線，淡色寬線是其他候選路線。黑色虛線：禁行機車路段。"
                   "橘色圓圈：熱點，越大事故越多，數字對應右側清單。熱度圖越紅代表事故越密集，只用來看周邊分布。")
        if local and click_target != "不使用" and out and out.get("last_clicked"):
            p = out["last_clicked"]
            lonlat = (round(p["lng"], 5), round(p["lat"], 5))
            if st.session_state.get("last_click_seen") != lonlat:
                st.session_state["last_click_seen"] = lonlat
                st.session_state["clicks"][click_target] = lonlat
                st.rerun()
