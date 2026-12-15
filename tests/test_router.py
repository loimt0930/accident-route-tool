import time

import numpy as np
import pandas as pd
import pytest
from pyproj import Transformer

from routerisk.graph import Graph
from routerisk.router import FAR_SNAP_M, GRAPH_PATH, MAX_ROUTES, find_routes, load_cached_graph, snap

_TO_WGS84 = Transformer.from_crs("EPSG:3826", "EPSG:4326", always_xy=True)
X0, Y0 = 300_000.0, 2_770_000.0


def ll(x, y):
    return _TO_WGS84.transform(X0 + x, Y0 + y)


def make_graph(nodes, edges):
    """nodes: {名稱: (x, y)}；edges: [(a, b, way_id, two_way, name)]，直線幾何，速度 10 m/s。"""
    keys = list(nodes)
    xy = np.array([nodes[k] for k in keys], float) + [X0, Y0]
    idx = {k: i for i, k in enumerate(keys)}
    u, v, way, fwd, name, geoms = [], [], [], [], [], []
    names = sorted({e[4] for e in edges})
    for a, b, w, two, nm in edges:
        for s, t, f in ([(a, b, True), (b, a, False)] if two else [(a, b, True)]):
            u.append(idx[s]); v.append(idx[t]); way.append(w); fwd.append(f); name.append(names.index(nm))
            geoms.append(np.array([xy[idx[s]], xy[idx[t]]]))
    length = np.array([np.hypot(*(g[1] - g[0])) for g in geoms])
    ptr = np.concatenate([[0], np.cumsum([len(g) for g in geoms])]).astype(np.int32)
    return Graph(node_xy=xy, u=np.array(u, np.int32), v=np.array(v, np.int32),
                 length_m=length.astype(np.float32), time_s=(length / 10).astype(np.float32),
                 way_id=np.array(way, np.int64), forward=np.array(fwd), name_idx=np.array(name, np.int32),
                 names=np.array(names), structure=np.zeros(len(u), np.int8), geom_ptr=ptr,
                 geom_xy=np.concatenate(geoms))


SQUARE = make_graph({"A": (0, 0), "B": (1000, 0), "C": (1000, 1000), "D": (0, 1000)},
                    [("A", "B", 1, False, "南路"), ("B", "C", 2, True, "東路"),
                     ("C", "D", 3, True, "北路"), ("D", "A", 4, True, "西路")])


def test_fastest_follows_oneway():
    fwd = find_routes(SQUARE, ll(0, 100), ll(1000, 100))
    back = find_routes(SQUARE, ll(1000, 100), ll(0, 100))
    assert fwd[0].distance_m == pytest.approx(1200, abs=2)
    assert back[0].distance_m == pytest.approx(2800, abs=2)
    assert all(w != 1 for w, _ in back[0].ways)
    assert (1, True) in fwd[0].ways


def _oneway_loop():
    """同一條單行的環狀 way 在 A、B 兩點切開：A→B 走直線，B→A 繞經 (500, 500)。兩條邊的 (u, v, way) 互為反向，但不是同一段路。"""
    from dataclasses import replace
    g = make_graph({"A": (0, 0), "B": (1000, 0)}, [("A", "B", 7, False, "環路"), ("B", "A", 7, False, "環路")])
    arc = np.array([[1000, 0], [500, 500], [0, 0]], float) + [X0, Y0]
    geoms = [g.geom_xy[0:2], arc]
    length = np.array([1000.0, 2 * np.hypot(500, 500)])
    return replace(g, length_m=length.astype(np.float32), time_s=(length / 10).astype(np.float32),
                   geom_ptr=np.array([0, 2, 5], np.int32), geom_xy=np.concatenate(geoms))


def test_oneway_loop_way_has_no_twin_and_goes_around():
    loop = _oneway_loop()
    r = find_routes(loop, ll(600, 10), ll(200, 10))
    assert r[0].distance_m == pytest.approx(400 + 2 * np.hypot(500, 500) + 200, abs=2)


def test_snap_projects_onto_edge():
    s = snap(SQUARE, ll(400, 30))
    assert SQUARE.way_id[s.edge] == 1
    assert s.offset_m == pytest.approx(400, abs=0.5)
    assert s.dist_m == pytest.approx(30, abs=0.5)


def _two_paths(detour_y):
    return make_graph({"S": (-200, 0), "X": (0, 0), "P": (1000, 300), "Y": (2000, 0), "Q": (1000, detour_y),
                       "E": (2200, 0)},
                      [("S", "X", 1, True, "起路"), ("X", "P", 2, True, "上路"), ("P", "Y", 3, True, "上路"),
                       ("X", "Q", 4, True, "下路"), ("Q", "Y", 5, True, "下路"), ("Y", "E", 6, True, "迄路")])


def test_alternatives_distinct():
    routes = find_routes(_two_paths(-310), ll(-100, 0), ll(2100, 0))
    assert len(routes) == 2
    a, b = ({w for w, _ in r.ways} for r in routes)
    assert {2, 3} <= a and {4, 5} <= b
    assert routes[0].time_s <= routes[1].time_s


def test_alternative_too_slow_dropped():
    routes = find_routes(_two_paths(-1500), ll(-100, 0), ll(2100, 0))
    assert len(routes) == 1


def test_same_snap_returns_empty():
    assert find_routes(SQUARE, ll(400, 30), ll(400.2, 30)) == []


def test_same_edge_forward_trip():
    r = find_routes(SQUARE, ll(200, 10), ll(700, 10))
    assert r[0].distance_m == pytest.approx(500, abs=2)


def test_details_intervals_cover_coords():
    r = find_routes(SQUARE, ll(1000, 100), ll(0, 100))[0]
    for key in ("street_name", "road_environment"):
        iv = r.details[key]
        assert iv[0][0] == 0 and iv[-1][1] == len(r.coords) - 1
        assert all(iv[i][1] == iv[i + 1][0] for i in range(len(iv) - 1))
    assert [x[2] for x in r.details["street_name"]] == ["東路", "北路", "西路"]


# ---- 真實路網 ----
real = pytest.mark.skipif(not GRAPH_PATH.exists(), reason="沒有路網檔")


@pytest.fixture(scope="module")
def g():
    return load_cached_graph()


@pytest.fixture(scope="module")
def banned():
    from routerisk.places import ROOT
    df = pd.read_parquet(ROOT / "data" / "processed" / "restricted_roads.parquet")
    return {(int(i), d) for i, d in zip(df["osm_id"], df["direction"])}


def _illegal(route, banned):
    return [(w, f) for w, f in route.ways
            if (w, "both") in banned or (w, "forward" if f else "backward") in banned]


@real
def test_real_graph_demo_pairs_are_legal(g, banned):
    from routerisk.places import DEMO_PAIRS, PLACES
    for a, b in DEMO_PAIRS:
        t0 = time.perf_counter()
        routes = find_routes(g, PLACES[a], PLACES[b])
        assert time.perf_counter() - t0 < 3, (a, b)
        assert 2 <= len(routes) <= MAX_ROUTES, (a, b, len(routes))
        for r in routes:
            assert not _illegal(r, banned), (a, b)


@real
@pytest.mark.parametrize("start, end, name", [
    ((121.5722, 25.0752), (121.5768, 25.0538), "堤頂大道一段北往南"),
    ((121.5011, 25.0908), (121.5085, 25.0566), "環河北路北往南"),
    ((121.5443, 25.0722), (121.5485, 25.0775), "大直橋往明水路"),
])
def test_real_graph_avoids_official_bans(g, start, end, name):
    from routerisk.restricted import OVERRIDES_PATH, load_overrides
    ov = load_overrides(OVERRIDES_PATH)
    ids = set(ov.loc[ov["reason"].str.contains(name[:4]), "osm_way_id"])
    routes = find_routes(g, start, end)
    assert routes
    for r in routes:
        assert not ids & {w for w, _ in r.ways}, name


@real
def test_real_graph_can_use_ziqiang_tunnel(g):
    routes = find_routes(g, (121.5487, 25.0850), (121.5490, 25.0965))   # 士林自強隧道南北兩端
    assert any({98723709, 98723713} & {w for w, _ in r.ways} for r in routes)


@real
def test_far_snap_distance_reported(g):
    s = snap(g, (121.5650, 25.0300))        # 象山一帶，離道路有一段距離也能吸附
    assert s.dist_m >= 0 and FAR_SNAP_M == 300


@real
def test_real_graph_excludes_every_override_ban(g):
    from routerisk.restricted import OVERRIDES_PATH, load_overrides
    ov = load_overrides(OVERRIDES_PATH)
    banned = set(ov.loc[(ov["action"] == "ban") & (ov["direction"] == "both"), "osm_way_id"])
    assert not banned & set(g.way_id.tolist())


@real
def test_real_graph_keeps_short_keelung_underpass_and_drops_long_one(g):
    # 松壽路至忠孝東路的短地下道 2022/08/22 起開放機車（北向 49153827、南向 49153830）
    # 穿越信義路的長地下道標示 motorcycle=no（1457382191、1457382192）
    ways = set(g.way_id.tolist())
    assert {49153827, 49153830} <= ways
    assert not {1457382191, 1457382192} & ways


def _uses_named_road_between(g, route, name, lon_range):
    """路線有沒有經過名稱含 name、中點經度落在 lon_range 的路段（TWD97 轉回經緯度判斷）。"""
    from pyproj import Transformer
    to_ll = Transformer.from_crs(3826, 4326, always_xy=True)
    used = {w for w, _ in route.ways}
    for i in np.flatnonzero(np.isin(g.way_id, list(used))):
        if name not in g.names[g.name_idx[i]]:
            continue
        pts = g.geom_xy[g.geom_ptr[i]:g.geom_ptr[i + 1]]
        lon, _ = to_ll.transform(*pts.mean(axis=0))
        if lon_range[0] < lon < lon_range[1]:
            return True
    return False


@real
@pytest.mark.parametrize("start, end", [
    ((121.5115, 25.0466), (121.5225, 25.0461)),     # 北門→中山北路以東（西往東）
    ((121.5225, 25.0461), (121.5115, 25.0466)),     # 反方向（東往西）
])
def test_real_graph_avoids_zhongxiao_west_road_section(g, start, end):
    # 官方清單：忠孝西路一段重慶南路至中山北路，雙向禁行機車；OSM 只標了地下道與引道
    for r in find_routes(g, start, end):
        assert not _uses_named_road_between(g, r, "忠孝西路", (121.5130, 121.5195))
