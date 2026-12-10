import pytest
import requests
from pyproj import Geod

from routerisk import routing
from routerisk.routing import (
    GraphHopperError,
    Route,
    fetch_routes,
    load_cached,
    offset_waypoints,
    save_cached,
)

GEOD = Geod(ellps="WGS84")
A, B = (121.50, 25.00), (121.52, 25.01)


def meters_between(p, q):
    return GEOD.inv(p[0], p[1], q[0], q[1])[2]


def path_json(distance, coords=((121.50, 25.00), (121.52, 25.01))):
    n = len(coords)
    return {"distance": distance, "time": distance * 120,
            "points": {"coordinates": [list(c) for c in coords]},
            "details": {"street_name": [[0, n - 1, "羅斯福路"]],
                        "road_class": [[0, n - 1, "primary"]],
                        "road_environment": [[0, n - 1, "road"]]}}


class FakeResponse:
    def __init__(self, status=200, body=None, remaining="480"):
        self.status_code = status
        self._body = body or {}
        self.headers = {"X-RateLimit-Remaining": remaining}

    def json(self):
        return self._body


class FakePost:
    """依呼叫順序回傳預先準備的回應，並記下每次的請求內容。"""

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def __call__(self, url, params=None, json=None, timeout=None):
        self.calls.append(json)
        return self.responses.pop(0)


def test_offset_waypoints_are_perpendicular_and_500m_away():
    a, b = (121.50, 25.00), (121.52, 25.00)          # 東西向
    w1, w2 = offset_waypoints(a, b)
    for w in (w1, w2):
        assert abs(w[0] - 121.51) < 1e-4               # 在中點的正南與正北
        assert 480 < meters_between((121.51, 25.00), w) < 520
    assert (w1[1] - 25.00) * (w2[1] - 25.00) < 0       # 一南一北


def test_parse_paths_reads_coords_distance_time_details():
    routes = routing.parse_paths({"paths": [path_json(5000)]})
    assert routes[0].distance_m == 5000
    assert routes[0].time_s == 600
    assert routes[0].coords[0] == (121.50, 25.00)
    assert routes[0].details["street_name"] == [[0, 1, "羅斯福路"]]


def test_fetch_routes_requests_car_alternatives_with_details():
    post = FakePost([FakeResponse(body={"paths": [path_json(5000), path_json(5600)]})])
    routes = fetch_routes(A, B, "k", post=post)
    assert len(routes) == 2
    req = post.calls[0]
    assert req["profile"] == "car" and req["algorithm"] == "alternative_route"
    assert req["alternative_route.max_paths"] == 3
    assert set(req["details"]) == {"road_class", "street_name", "road_environment"}
    assert routing.last_remaining == 480


def test_fetch_routes_adds_waypoint_routes_when_only_one():
    post = FakePost([FakeResponse(body={"paths": [path_json(5000)]}),
                     FakeResponse(body={"paths": [path_json(5800)]}),
                     FakeResponse(body={"paths": [path_json(6400)]})])
    routes = fetch_routes(A, B, "k", post=post)
    assert [r.distance_m for r in routes] == [5000, 5800, 6400]
    assert len(post.calls) == 3
    assert len(post.calls[1]["points"]) == 3 and "algorithm" not in post.calls[1]


def test_fetch_routes_dedupes_near_identical_paths():
    post = FakePost([FakeResponse(body={"paths": [path_json(5000)]}),
                     FakeResponse(body={"paths": [path_json(5025)]}),     # 差 0.5%
                     FakeResponse(body={"paths": [path_json(6000)]})])
    routes = fetch_routes(A, B, "k", post=post)
    assert [r.distance_m for r in routes] == [5000, 6000]


def test_fetch_routes_raises_on_http_error():
    post = FakePost([FakeResponse(status=429, body={"message": "API limit reached"})])
    with pytest.raises(GraphHopperError, match="429.*API limit"):
        fetch_routes(A, B, "k", post=post)


def test_fetch_routes_raises_on_timeout():
    def post(*a, **k):
        raise requests.Timeout()
    with pytest.raises(GraphHopperError):
        fetch_routes(A, B, "k", post=post)


def test_cache_roundtrip(tmp_path):
    r = Route([(121.5, 25.0), (121.51, 25.01)], 1500.0, 300.0, {"street_name": [[0, 1, "羅斯福路"]]})
    assert load_cached(tmp_path, (121.5, 25.0), (121.51, 25.01)) is None
    save_cached(tmp_path, (121.5, 25.0), (121.51, 25.01), [r])
    assert load_cached(tmp_path, (121.500001, 25.0), (121.51, 25.01)) == [r]
