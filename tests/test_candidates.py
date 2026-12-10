import pandas as pd
import shapely
from pyproj import Transformer

from routerisk.candidates import MAX_DETOUR_RATIO, get_candidates
from test_routing import FakePost, FakeResponse

_TO_WGS84 = Transformer.from_crs("EPSG:3826", "EPSG:4326", always_xy=True)
X0, Y0 = 300000, 2770000
BRIDGE = [(X0 + 100 * i, Y0) for i in range(21)]                 # 2 公里高架


def wgs(xy):
    return [list(_TO_WGS84.transform(x, y)) for x, y in xy]


def path(xy, env, distance):
    n = len(xy)
    return {"distance": distance, "time": distance * 100, "points": {"coordinates": wgs(xy)},
            "details": {"street_name": [[0, n - 1, ""]], "road_class": [[0, n - 1, "trunk"]],
                        "road_environment": [[0, n - 1, env]]}}


RESTRICTED = pd.DataFrame([{"osm_id": 1, "name": "", "highway": "trunk", "structure": "bridge",
                            "reason": "inferred", "wkb": shapely.to_wkb(shapely.LineString(BRIDGE))}])
START, END = tuple(wgs(BRIDGE[:1])[0]), tuple(wgs(BRIDGE[-1:])[0])
SURFACE = [(X0, Y0)] + [(X0 + 100 * i, Y0 + 200) for i in range(21)] + [(X0 + 2000, Y0)]


def test_detour_added_when_every_route_is_restricted():
    post = FakePost([FakeResponse(body={"paths": [path(BRIDGE, "bridge", 2000)]}),
                     FakeResponse(body={"paths": []}), FakeResponse(body={"paths": []}),   # 補路線的兩個途經點
                     FakeResponse(body={"paths": [path(SURFACE, "road", 2400)]})])
    routes = get_candidates(START, END, "k", RESTRICTED, post=post)
    assert len(routes) == 2 and routes[1].distance_m == 2400
    detour_req = post.calls[-1]
    assert len(detour_req["points"]) == 3                       # 起點、高架中點的途經點、終點
    assert "bridge" in detour_req["snap_preventions"]


def test_detour_rejected_when_too_long():
    long = 2000 * MAX_DETOUR_RATIO + 100
    post = FakePost([FakeResponse(body={"paths": [path(BRIDGE, "bridge", 2000)]}),
                     FakeResponse(body={"paths": []}), FakeResponse(body={"paths": []}),
                     FakeResponse(body={"paths": [path(SURFACE, "road", long)]})])
    assert len(get_candidates(START, END, "k", RESTRICTED, post=post)) == 1


def test_no_extra_request_when_a_legal_route_exists():
    post = FakePost([FakeResponse(body={"paths": [path(BRIDGE, "bridge", 2000), path(SURFACE, "road", 2400)]})])
    routes = get_candidates(START, END, "k", RESTRICTED, post=post)
    assert len(routes) == 2 and len(post.calls) == 1


def test_detour_replaces_worst_route_when_three_exist():
    north = [(x, y + 5) for x, y in BRIDGE]
    south = [(x, y - 5) for x, y in BRIDGE]
    post = FakePost([FakeResponse(body={"paths": [path(BRIDGE[:16], "bridge", 2000), path(north, "bridge", 2010),
                                                  path(south[:11], "bridge", 2020)]}),
                     FakeResponse(body={"paths": [path(SURFACE, "road", 2400)]})])
    routes = get_candidates(START, END, "k", RESTRICTED, post=post)
    assert len(routes) == 3 and 2400 in [r.distance_m for r in routes]
    assert 2010 not in [r.distance_m for r in routes]        # 重疊最長的那條被換掉
