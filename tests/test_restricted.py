import pytest

from routerisk.restricted import is_restricted, structure_of


@pytest.mark.parametrize("tags, expected", [
    ({"highway": "secondary", "motorcycle": "no"}, "explicit"),
    ({"highway": "trunk", "bridge": "yes", "motorcycle:conditional": "no @ <=250 cc"}, "explicit"),
    ({"highway": "motorway"}, "explicit"),
    ({"highway": "motorway_link"}, "explicit"),
    ({"highway": "trunk", "bridge": "yes", "layer": "2"}, "inferred"),
    ({"highway": "trunk_link", "tunnel": "yes"}, "inferred"),
    ({"highway": "trunk", "bridge": "viaduct"}, "inferred"),
    ({"highway": "trunk"}, None),                                         # 平面的 trunk 不推論
    ({"highway": "trunk", "bridge": "yes", "motorcycle": "yes"}, None),
    ({"highway": "secondary", "bridge": "yes", "motorcycle": "designated",
      "motorcycle:conditional": "yes @ (displacement >= 250 cc)"}, None),  # 華翠大橋
    ({"highway": "secondary", "tunnel": "yes"}, None),                    # 只有 trunk 等級才推論
    ({"highway": "residential"}, None),
])
def test_is_restricted(tags, expected):
    assert is_restricted(tags) == expected


def test_structure_of():
    assert structure_of({"bridge": "viaduct"}) == "bridge"
    assert structure_of({"tunnel": "building_passage"}) == "tunnel"
    assert structure_of({"bridge": "no"}) == "road"


import shapely  # noqa: E402

from routerisk.restricted import extract_restricted  # noqa: E402

OSM_FIXTURE = """<?xml version="1.0" encoding="UTF-8"?>
<osm version="0.6">
  <node id="1" lat="25.040" lon="121.520"/><node id="2" lat="25.041" lon="121.525"/>
  <node id="3" lat="25.050" lon="121.530"/><node id="4" lat="25.051" lon="121.535"/>
  <node id="5" lat="25.060" lon="121.540"/><node id="6" lat="25.061" lon="121.545"/>
  <node id="7" lat="23.000" lon="120.200"/><node id="8" lat="23.001" lon="120.205"/>
  <way id="10"><nd ref="1"/><nd ref="2"/><tag k="highway" v="secondary"/><tag k="motorcycle" v="no"/><tag k="name" v="基隆路一段"/></way>
  <way id="11"><nd ref="3"/><nd ref="4"/><tag k="highway" v="trunk"/><tag k="bridge" v="yes"/></way>
  <way id="12"><nd ref="5"/><nd ref="6"/><tag k="highway" v="residential"/></way>
  <way id="13"><nd ref="7"/><nd ref="8"/><tag k="highway" v="motorway"/></way>
</osm>
"""


def write_osm_fixture(tmp_path):
    path = tmp_path / "fixture.osm"
    path.write_text(OSM_FIXTURE, encoding="utf-8")
    return path


def test_extract_restricted(tmp_path):
    df = extract_restricted(write_osm_fixture(tmp_path))
    assert sorted(df["reason"]) == ["explicit", "inferred"]
    row = df[df["reason"] == "inferred"].iloc[0]
    assert row["structure"] == "bridge"
    assert row["name"] == ""
    line = shapely.from_wkb(row["wkb"])
    assert line.geom_type == "LineString" and line.length > 0
    assert 250_000 < line.coords[0][0] < 350_000
    assert df[df["reason"] == "explicit"].iloc[0]["name"] == "基隆路一段"
