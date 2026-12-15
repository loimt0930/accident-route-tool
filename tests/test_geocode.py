import json
from pathlib import Path

import pytest
import requests

from routerisk import geocode
from routerisk.geocode import GeocodeError, Place, search, suggest
from routerisk.places import PLACES

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "photon_songshan.json").read_text("utf-8"))


class FakeResp:
    def __init__(self, data, status=200):
        self.data, self.status_code = data, status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code}")

    def json(self):
        if isinstance(self.data, Exception):
            raise self.data
        return self.data


def fake_get(responses):
    """responses: dict 查詢字串 → 資料；沒列到的回傳空結果。記錄每次呼叫。"""
    calls = []

    def get(url, params=None, headers=None, timeout=None):
        calls.append({"url": url, "params": params, "headers": headers, "timeout": timeout})
        return FakeResp(responses.get(params["q"], {"features": []}))
    get.calls = calls
    return get


@pytest.fixture(autouse=True)
def _photon_up():
    geocode._down_until = 0.0            # 每個測試都從「服務正常」開始
    yield
    geocode._down_until = 0.0


def feature(name, lon, lat, district="大安區", key="highway", value="primary", **extra):
    props = {"name": name, "district": district, "city": "臺北市", "osm_key": key, "osm_value": value, **extra}
    return {"geometry": {"coordinates": [lon, lat]}, "properties": props}


def test_empty_query_returns_common_places():
    res = search("", get=fake_get({}))
    assert [p.label for p in res][:2] == ["臺大正門", "臺北車站"]
    assert len(res) == len(PLACES)
    assert res[0].lonlat == PLACES["臺大正門"]


def test_parses_and_labels():
    res = search("松山車站", get=fake_get({"松山車站": FIXTURE}))
    first = res[0]
    assert isinstance(first, Place)
    assert first.label == "松山車站（信義區）"
    assert first.lonlat == pytest.approx((121.5795933, 25.0492335))
    assert first.kind == "landuse:railway"


def test_dedupes_and_bus_stops_last():
    res = search("松山車站", get=fake_get({"松山車站": FIXTURE}))
    labels = [p.label for p in res]
    assert len(labels) == len(set(labels))
    assert labels.count("松山車站（信義區）") == 1
    bus = [i for i, p in enumerate(res) if p.kind in ("highway:bus_stop", "amenity:bicycle_rental")]
    other = [i for i, p in enumerate(res) if p.kind not in ("highway:bus_stop", "amenity:bicycle_rental")]
    assert bus and other and max(other) < min(bus)
    assert len(res) <= 8


def test_outside_bbox_dropped():
    data = {"features": [feature("高雄車站", 120.30, 22.64, district="三民區"),
                         feature("公館", 121.534, 25.014)]}
    res = search("車站", get=fake_get({"車站": data}))
    assert [p.label for p in res] == ["公館（大安區）"]


def test_request_uses_bbox_generic_agent_and_timeout():
    get = fake_get({})
    search("公館", get=get)
    call = get.calls[0]
    assert call["url"] == geocode.PHOTON_URL
    assert call["params"]["bbox"] and call["params"]["limit"]
    assert call["headers"]["User-Agent"] == "accident-route-tool (course project)"
    assert call["timeout"] == 3


def test_tai_variant_also_searched():
    data = {"features": [feature("臺北車站", 121.517, 25.046, district="中正區")]}
    get = fake_get({"臺北車站": data})
    res = search("台北車站", get=get)
    assert {c["params"]["q"] for c in get.calls} == {"台北車站", "臺北車站"}
    assert res[0].label == "臺北車站（中正區）"


def test_house_number_falls_back_to_road():
    data = {"features": [feature("新生南路三段", 121.533, 25.020, value="secondary", type="street")]}
    get = fake_get({"新生南路三段": data})
    res = search("大安區新生南路三段86號", get=get)
    assert res[0].label == "新生南路三段（大安區）"


def test_unnamed_address_uses_street_and_number():
    data = {"features": [feature(None, 121.533, 25.020, key="place", value="house",
                                 street="新生南路三段", housenumber="86")]}
    res = search("新生南路三段86號", get=fake_get({"新生南路三段86號": data}))
    assert res[0].label == "新生南路三段86號（大安區）"


@pytest.mark.parametrize("err", [requests.Timeout("slow"), requests.ConnectionError("down")])
def test_network_errors_raise_geocode_error(err):
    def get(*a, **k):
        raise err
    with pytest.raises(GeocodeError):
        search("公館", get=get)


def test_bad_response_raises_geocode_error():
    with pytest.raises(GeocodeError):
        search("公館", get=lambda *a, **k: FakeResp({}, status=503))
    with pytest.raises(GeocodeError):
        search("公館", get=lambda *a, **k: FakeResp(ValueError("not json")))


def test_suggest_falls_back_to_common_places_on_failure():
    def broken(q):
        raise GeocodeError("down")
    places, status = suggest("公館", search_fn=broken)
    assert status == "failed"
    assert [p.label for p in places] == list(PLACES)


def test_suggest_passes_results_through():
    one = [Place("公館（大安區）", (121.534, 25.014), "highway:primary")]
    assert suggest("公館", search_fn=lambda q: one) == (one, "ok")


def test_suggest_reports_empty_result_and_offers_common_places():
    places, status = suggest("查不到的地方", search_fn=lambda q: [])
    assert status == "empty"
    assert [p.label for p in places] == list(PLACES)


def test_one_failed_variant_keeps_the_other_results():
    def get(url, params=None, headers=None, timeout=None):
        if "臺" in params["q"]:
            raise requests.Timeout("slow")
        return FakeResp({"features": [feature("台大醫院", 121.519, 25.040, district="中正區")]})
    assert [p.label for p in search("台大醫院", get=get)] == ["台大醫院（中正區）"]


def test_failure_pauses_requests_for_a_while():
    calls = []

    def get(*a, **k):
        calls.append(1)
        raise requests.ConnectionError("down")
    with pytest.raises(GeocodeError):
        search("公館", get=get)
    with pytest.raises(GeocodeError):
        search("永和", get=get)
    assert len(calls) == 1                # 第二次直接回報失敗，不再等逾時
