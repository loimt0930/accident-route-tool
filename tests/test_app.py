import shutil
from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from routerisk import routing
from routerisk.places import PLACES

FIXTURE = Path(__file__).parent / "fixtures" / "route_cache"
APP = str(Path(__file__).parents[1] / "app.py")


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    """用假的路線快取；在暫存資料夾執行，讓 Streamlit 讀不到專案的 secrets.toml（預設為雲端版）；
    路線服務一律換成會失敗的假函式，測試絕不花額度。"""
    monkeypatch.setenv("ROUTERISK_CACHE_DIR", str(FIXTURE))
    monkeypatch.chdir(tmp_path)

    def no_network(*a, **k):
        raise routing.GraphHopperError("測試中不連線")
    monkeypatch.setattr(routing, "fetch_routes", no_network)


def run_app(**secrets) -> AppTest:
    at = AppTest.from_file(APP, default_timeout=60)
    for k, v in secrets.items():
        at.secrets[k] = v
    return at.run()


def test_default_pair_renders():
    at = run_app()
    assert not at.exception
    assert len(at.dataframe) == 1 and len(at.dataframe[0].value) >= 1


def test_destination_options_exclude_start_and_uncached():
    at = run_app()
    assert at.sidebar.selectbox[1].options == ["臺北車站"]          # fixture 只有這一組快取


def test_summary_and_ranked_table():
    at = run_app()
    assert any("每公里事故最少" in md.value or "禁行機車路段" in md.value for md in at.markdown)
    assert list(at.dataframe[0].value.columns[:2]) == ["排名", "路線"]


def test_uncached_pair_in_cloud_mode():
    at = run_app()
    at.sidebar.selectbox[0].set_value("內湖科學園區").run()
    assert "尚未預先計算" in at.warning[0].value


def test_explain_tab_has_disclaimer():
    at = run_app()
    assert any("不代表未來一定安全" in md.value for md in at.markdown)


def test_rain_and_night_filters_run():
    at = run_app()
    at.sidebar.selectbox[2].set_value("夜間").run()
    at.sidebar.selectbox[3].set_value("雨").run()
    assert not at.exception
    at.pills[0].set_value(list(at.pills[0].options)).run()
    assert not at.exception and len(at.dataframe) == 1


def test_custom_period_shows_hour_inputs():
    at = run_app()
    at.sidebar.selectbox[2].set_value("自訂").run()
    assert len(at.sidebar.number_input) == 2 and not at.exception
    at.sidebar.number_input[1].set_value(7).run()                   # 開始 = 結束
    assert "沿用上一次" in at.sidebar.warning[0].value and len(at.dataframe) == 1


def test_local_mode_graphhopper_error(monkeypatch):
    def boom(*a, **k):
        raise routing.GraphHopperError("HTTP 429：limit")
    monkeypatch.setattr(routing, "fetch_routes", boom)
    at = run_app(GRAPHHOPPER_KEY="x")
    at.sidebar.selectbox[0].set_value("內湖科學園區").run()
    assert at.error[0].value.startswith("路線服務暫時無法使用")


def test_local_mode_writes_live_routes_to_cache(monkeypatch, tmp_path):
    cache = tmp_path / "cache"
    shutil.copytree(FIXTURE, cache)
    monkeypatch.setenv("ROUTERISK_CACHE_DIR", str(cache))
    sample = routing.load_cached(FIXTURE, PLACES["臺大正門"], PLACES["臺北車站"])
    monkeypatch.setattr(routing, "fetch_routes", lambda *a, **k: sample)
    st.cache_data.clear()
    at = run_app(GRAPHHOPPER_KEY="x")
    at.sidebar.selectbox[0].set_value("內湖科學園區").run()
    assert not at.exception and not at.error
    # 重開伺服器後同一組不必再花額度
    assert routing.cache_path(cache, PLACES["內湖科學園區"], PLACES["臺北車站"]).exists()


def test_same_clicked_start_and_end_warns_without_fetching(monkeypatch):
    def must_not_call(*a, **k):
        raise AssertionError("起訖點相同時不應呼叫路線服務")
    monkeypatch.setattr(routing, "fetch_routes", must_not_call)
    at = AppTest.from_file(APP, default_timeout=60)
    at.secrets["GRAPHHOPPER_KEY"] = "x"
    at.session_state["clicks"] = {"起點": (121.55, 25.03), "終點": (121.55, 25.03)}
    at.run()
    assert not at.exception and not at.error
    assert any("起點與終點相同" in w.value for w in at.main.warning)


def test_clicked_point_overriding_dropdown_is_shown_in_sidebar():
    at = AppTest.from_file(APP, default_timeout=60)
    at.secrets["GRAPHHOPPER_KEY"] = "x"
    at.session_state["clicks"] = {"起點": (121.55, 25.03)}
    at.run()
    shown = " ".join(c.value for c in at.sidebar.caption)
    assert "起點改用地圖點選的位置" in shown and "25.0300" in shown
