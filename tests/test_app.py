from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from routerisk import router
from routerisk.geocode import Place
from routerisk.places import PLACES

APP = str(Path(__file__).parents[1] / "app.py")


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    """在暫存資料夾執行，讓 Streamlit 讀不到專案的 secrets.toml；每個測試清掉 st.cache_data，
    monkeypatch 的 find_routes 才不會被前一個測試的快取蓋過。"""
    monkeypatch.chdir(tmp_path)
    st.cache_data.clear()


def run_app(clicks=None, picked=None, query=None, **state) -> AppTest:
    at = AppTest.from_file(APP, default_timeout=60)
    for k, v in (query or {}).items():
        at.query_params[k] = v
    if clicks is not None:
        at.session_state["clicks"] = clicks
    if picked is not None:
        at.session_state["picked"] = picked
    for k, v in state.items():
        at.session_state[k] = v
    return at.run()


def common(name):
    return Place(name, PLACES[name], "常用地點")


def sidebar_text(at) -> str:
    return " ".join(c.value for c in at.sidebar.caption)


def test_default_pair_renders():
    at = run_app()
    assert not at.exception
    assert len(at.dataframe) == 1 and len(at.dataframe[0].value) >= 2


def test_summary_and_ranked_table():
    at = run_app()
    assert any("每公里事故最少" in md.value for md in at.markdown)
    table = at.dataframe[0].value
    assert list(table.columns[:2]) == ["排名", "路線"]
    assert table["排名"].tolist() == [str(i) for i in range(1, len(table) + 1)]


def test_any_pair_of_common_places_works():
    at = run_app(picked={"起點": common("內湖科學園區"), "終點": common("臺北車站")})
    assert not at.exception and not at.main.warning
    assert len(at.dataframe) == 1


def test_default_pair_is_shown_under_search_boxes():
    at = run_app()
    assert not at.exception
    shown = sidebar_text(at)
    assert "起點：臺大正門" in shown and "終點：臺北車站" in shown


def test_searched_place_is_used_and_named():
    road = Place("新生南路三段（大安區）", (121.5333, 25.0200), "highway:secondary")
    at = run_app(picked={"起點": road, "終點": common("臺北車站")})
    assert not at.exception and not at.main.warning
    assert "起點：新生南路三段（大安區）" in sidebar_text(at)
    assert len(at.dataframe) == 1


def test_geocode_failure_falls_back():
    at = run_app(geocode_status="failed")
    assert not at.exception
    assert "地址搜尋暫時無法使用，請改選常用地點或在地圖上點選" in sidebar_text(at)
    assert len(at.dataframe) == 1


def test_empty_search_result_says_so():
    at = run_app(geocode_status="empty")
    assert not at.exception
    assert "找不到符合的地點" in sidebar_text(at)


def test_map_click_available_without_key():
    at = run_app()
    assert at.sidebar.radio[0].label == "點地圖時設定"


def test_explain_tab_has_disclaimer():
    at = run_app()
    assert any("不代表未來一定安全" in md.value for md in at.markdown)


def test_rain_and_night_filters_run():
    at = run_app()
    at.sidebar.selectbox[0].set_value("夜間").run()
    at.sidebar.selectbox[1].set_value("雨").run()
    assert not at.exception
    at.pills[0].set_value(list(at.pills[0].options)).run()
    assert not at.exception and len(at.dataframe) == 1


def test_custom_period_shows_hour_inputs():
    at = run_app()
    at.sidebar.selectbox[0].set_value("自訂").run()
    assert len(at.sidebar.number_input) == 2 and not at.exception
    at.sidebar.number_input[1].set_value(7).run()                   # 開始 = 結束
    assert "沿用上一次" in at.sidebar.warning[0].value and len(at.dataframe) == 1


def test_caption_says_routes_avoid_restricted_roads():
    at = run_app()
    shown = " ".join(c.value for c in at.main.caption)
    assert "已避開已知的禁行機車路段" in shown and "行車時間是估計值" in shown
    assert "不排名" not in shown


def _must_not_route(*a, **k):
    raise AssertionError("這種情況不應計算路線")


def test_same_snapped_point_warns(monkeypatch):
    monkeypatch.setattr(router, "find_routes", _must_not_route)
    at = run_app({"起點": (121.53500, 25.02000), "終點": (121.53504, 25.02002)})      # 相距約 5 公尺
    assert not at.exception and not at.error
    assert any("起點與終點相同" in w.value and "清除地圖點選" in w.value for w in at.main.warning)


def test_click_outside_bbox_warns(monkeypatch):
    monkeypatch.setattr(router, "find_routes", _must_not_route)
    at = run_app({"起點": (120.30, 22.62)})                                           # 高雄
    assert not at.exception
    assert any("雙北範圍外" in w.value and "清除地圖點選" in w.value for w in at.main.warning)   # 地圖不畫了，要說怎麼改回來


def test_no_route_found_message(monkeypatch):
    monkeypatch.setattr(router, "find_routes", lambda *a, **k: [])
    at = run_app()
    assert not at.exception
    assert any("找不到" in w.value for w in at.main.warning)
    assert len(at.dataframe) == 0


def test_far_snap_hint():
    at = run_app({"起點": (121.59, 24.92)})                    # 翡翠水庫湖面，離道路約 1 公里
    assert not at.exception
    shown = " ".join(c.value for c in at.sidebar.caption)
    assert "定位點離道路較遠" in shown


def test_clicked_point_overriding_dropdown_is_shown_in_sidebar():
    at = run_app({"起點": (121.55, 25.03)})
    shown = " ".join(c.value for c in at.sidebar.caption)
    assert "起點改用地圖點選的位置" in shown and "25.0300" in shown


def test_url_sets_start_and_end():
    at = run_app(query={"from": "頂溪站", "to": "臺北車站"})
    assert not at.exception
    assert "起點：頂溪站" in sidebar_text(at) and "終點：臺北車站" in sidebar_text(at)


def test_url_accepts_coordinates():
    at = run_app(query={"from": "121.53500,25.02000", "to": "臺北車站"})
    assert not at.exception and not at.main.warning
    assert "網址指定的位置" in sidebar_text(at)


def test_unreadable_url_falls_back_to_default():
    at = run_app(query={"from": "不存在的地方", "to": "臺北車站"})
    assert not at.exception
    assert "起點：臺大正門" in sidebar_text(at)
    assert "網址裡的起點無法辨識" in sidebar_text(at)


def test_url_follows_current_pair():
    at = run_app(picked={"起點": common("內湖科學園區"), "終點": common("臺北車站")})
    assert at.query_params["from"] == ["內湖科學園區"] or at.query_params["from"] == "內湖科學園區"
    assert at.query_params["to"] in (["臺北車站"], "臺北車站")


def test_swap_button_swaps_start_and_end():
    at = run_app(picked={"起點": common("頂溪站"), "終點": common("臺北車站")})
    at.button(key="swap").click().run()
    assert not at.exception
    assert "起點：臺北車站" in sidebar_text(at) and "終點：頂溪站" in sidebar_text(at)


def test_swap_button_swaps_map_clicks_too():
    at = run_app(clicks={"起點": (121.53500, 25.02000)})
    at.button(key="swap").click().run()
    assert at.session_state["clicks"] == {"終點": (121.53500, 25.02000)}


def test_report_link_in_sidebar():
    at = run_app()
    links = " ".join(m.value for m in at.sidebar.markdown)
    assert "回報路段錯誤" in links and "issues/new" in links


def test_restricted_wording_says_known_segments():
    at = run_app()
    text = " ".join(c.value for c in at.main.caption)
    assert "已避開已知的禁行機車路段" in text            # 禁行資料不完整，不說成全部避開
    assert "路線已避開）" not in text


def test_main_page_names_the_pair_and_where_to_change_it():
    # 手機上側欄預設收起，主畫面要說目前比的是哪兩點、去哪裡改
    at = run_app(picked={"起點": common("頂溪站"), "終點": common("臺北車站")})
    text = " ".join(m.value for m in at.main.markdown)
    assert "頂溪站 → 臺北車站" in text and "側欄" in text


def test_per_km_is_third_column():
    at = run_app()
    assert list(at.dataframe[0].value.columns[:3]) == ["排名", "路線", "每公里事故（起）"]
