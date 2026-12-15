import numpy as np
import pandas as pd
import pytest

from routerisk.graph import (SIGNAL_DELAY_S, Graph, allowed_directions, build_graph, load_graph,
                             save_graph, speed_kmh)
from routerisk.restricted import empty_overrides

EMPTY = empty_overrides()


def _ov(way_id, action, direction):
    return pd.DataFrame([[way_id, action, direction, "", "x", "2026-12-15"]],
                        columns=["osm_way_id", "action", "direction", "reason", "source", "checked"])


def test_two_way_road():
    assert allowed_directions({"highway": "residential"}, 1, EMPTY) == (True, True)


def test_oneway_and_reverse():
    assert allowed_directions({"highway": "primary", "oneway": "yes"}, 1, EMPTY) == (True, False)
    assert allowed_directions({"highway": "primary", "oneway": "1"}, 1, EMPTY) == (True, False)
    assert allowed_directions({"highway": "primary", "oneway": "-1"}, 1, EMPTY) == (False, True)
    assert allowed_directions({"highway": "primary", "junction": "roundabout"}, 1, EMPTY) == (True, False)


def test_excluded_kinds():
    assert allowed_directions({"highway": "motorway"}, 1, EMPTY) == (False, False)
    assert allowed_directions({"highway": "footway"}, 1, EMPTY) == (False, False)
    assert allowed_directions({"highway": "construction"}, 1, EMPTY) == (False, False)
    assert allowed_directions({"highway": "service"}, 1, EMPTY) == (False, False)          # 沒有名稱
    assert allowed_directions({"highway": "service", "name": "某巷"}, 1, EMPTY) == (True, True)
    assert allowed_directions({"highway": "primary", "motorcycle": "no"}, 1, EMPTY) == (False, False)
    assert allowed_directions({"highway": "trunk", "bridge": "yes"}, 1, EMPTY) == (False, False)  # 推論禁行
    assert allowed_directions({"highway": "residential", "access": "private"}, 1, EMPTY) == (False, False)
    assert allowed_directions({"highway": "residential", "motor_vehicle": "no"}, 1, EMPTY) == (False, False)
    assert allowed_directions({"highway": "residential", "access": "no", "motorcycle": "yes"}, 1, EMPTY) == (True, True)


def test_override_direction():
    assert allowed_directions({"highway": "secondary"}, 7, _ov(7, "ban", "forward")) == (False, True)
    assert allowed_directions({"highway": "secondary"}, 7, _ov(7, "ban", "backward")) == (True, False)
    assert allowed_directions({"highway": "trunk", "bridge": "yes"}, 7, _ov(7, "allow", "both")) == (True, True)


def test_speed():
    assert speed_kmh({"highway": "primary"}) == pytest.approx(45.0)        # 50 × 0.9
    assert speed_kmh({"highway": "primary_link"}) == pytest.approx(45.0)
    assert speed_kmh({"highway": "primary", "maxspeed": "60"}) == pytest.approx(54.0)
    assert speed_kmh({"highway": "primary", "maxspeed": "60 km/h"}) == pytest.approx(54.0)
    assert speed_kmh({"highway": "primary", "maxspeed": "abc"}) == pytest.approx(45.0)
    assert speed_kmh({"highway": "living_street"}) == pytest.approx(18.0)


SMALL_OSM = """<?xml version="1.0" encoding="UTF-8"?>
<osm version="0.6">
  <node id="1" lat="25.040" lon="121.520"/>
  <node id="2" lat="25.040" lon="121.522"/>
  <node id="3" lat="25.040" lon="121.518"/>
  <node id="4" lat="25.042" lon="121.520"/>
  <node id="5" lat="25.038" lon="121.520"/>
  <node id="6" lat="25.040" lon="121.521"><tag k="highway" v="traffic_signals"/></node>
  <node id="7" lat="25.050" lon="121.530"/><node id="8" lat="25.051" lon="121.530"/>
  <node id="9" lat="25.045" lon="121.525"/>
  <way id="100"><nd ref="3"/><nd ref="1"/><nd ref="6"/><nd ref="2"/><tag k="highway" v="primary"/><tag k="name" v="甲路"/></way>
  <way id="101"><nd ref="5"/><nd ref="1"/><nd ref="4"/><tag k="highway" v="residential"/><tag k="oneway" v="yes"/></way>
  <way id="102"><nd ref="4"/><nd ref="2"/><tag k="highway" v="residential"/></way>
  <way id="103"><nd ref="3"/><nd ref="5"/><tag k="highway" v="residential"/><tag k="bridge" v="yes"/></way>
  <way id="104"><nd ref="7"/><nd ref="8"/><tag k="highway" v="residential"/></way>
  <way id="105"><nd ref="2"/><nd ref="9"/><tag k="highway" v="motorway"/></way>
</osm>
"""


@pytest.fixture(scope="module")
def small_graph(tmp_path_factory):
    path = tmp_path_factory.mktemp("osm") / "small.osm"
    path.write_text(SMALL_OSM, encoding="utf-8")
    return build_graph(path, overrides=EMPTY)


def test_build_keeps_largest_strong_component(small_graph):
    g = small_graph
    assert len(g.node_xy) == 5
    assert 104 not in set(g.way_id.tolist()) and 105 not in set(g.way_id.tolist())
    assert len(g.u) == 10


def test_build_oneway_has_one_direction(small_graph):
    g = small_graph
    sel = g.way_id == 101
    assert sel.sum() == 2 and g.forward[sel].all()


def test_build_signal_delay(small_graph):
    g = small_graph
    for e in np.flatnonzero(g.way_id == 100):
        travel = g.length_m[e] / (45.0 / 3.6)
        npts = g.geom_ptr[e + 1] - g.geom_ptr[e]
        extra = SIGNAL_DELAY_S if npts == 3 else 0
        assert g.time_s[e] == pytest.approx(travel + extra, rel=1e-4)


def test_build_names_structure_geometry(small_graph):
    g = small_graph
    e = np.flatnonzero(g.way_id == 100)[0]
    assert g.names[g.name_idx[e]] == "甲路"
    assert all(g.structure[g.way_id == 103] == 1)
    for e in range(len(g.u)):          # 折線兩端就是 u、v
        pts = g.geom_xy[g.geom_ptr[e]:g.geom_ptr[e + 1]]
        assert np.allclose(pts[0], g.node_xy[g.u[e]], atol=0.01)
        assert np.allclose(pts[-1], g.node_xy[g.v[e]], atol=0.01)
        assert g.length_m[e] == pytest.approx(np.hypot(*np.diff(pts, axis=0).T).sum(), rel=1e-4)


def test_save_load_roundtrip(small_graph, tmp_path):
    p = tmp_path / "g.npz"
    save_graph(small_graph, p)
    g2 = load_graph(p)
    assert isinstance(g2, Graph)
    for f in ("node_xy", "u", "v", "length_m", "time_s", "way_id", "forward", "name_idx",
              "structure", "geom_ptr", "geom_xy"):
        assert np.array_equal(getattr(small_graph, f), getattr(g2, f)), f
    assert list(g2.names) == list(small_graph.names)
