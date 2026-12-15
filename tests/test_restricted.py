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
      "motorcycle:conditional": "yes @ (displacement >= 250 cc)"}, "explicit"),  # 華翠大橋：只准 250 cc 以上
    ({"highway": "primary", "motorcycle:conditional": "yes @ (displacement >= 550 cc)"}, "explicit"),
    ({"highway": "primary", "motorcycle:conditional": "yes @ (displacement >= 50 cc)"}, None),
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


import pandas as pd  # noqa: E402
from pyproj import Transformer  # noqa: E402

from routerisk.restricted import MATCH_BUFFER_M, match_restricted, route_pieces  # noqa: E402
from routerisk.routing import Route  # noqa: E402

_TO_WGS84 = Transformer.from_crs("EPSG:3826", "EPSG:4326", always_xy=True)
LINE_1KM = [(300000 + 100 * i, 2770000) for i in range(11)]
EW_LINE = [(300000 + 100 * i, 2770000) for i in range(11)]
NS_LINE = [(300500, 2769500 + 100 * i) for i in range(11)]


def route_along(xy, street, env):
    coords = [_TO_WGS84.transform(x, y) for x, y in xy]
    n = len(coords)
    return Route(coords, 1000.0, 120.0, {"street_name": [[0, n - 1, street]],
                                         "road_environment": [[0, n - 1, env]]})


def restricted_df(xy, name, structure):
    return pd.DataFrame([{"osm_id": 1, "name": name, "highway": "trunk", "structure": structure,
                          "reason": "inferred", "wkb": shapely.to_wkb(shapely.LineString(xy))}])


def test_route_pieces_split_on_street_and_environment():
    coords = [_TO_WGS84.transform(x, y) for x, y in LINE_1KM]
    r = Route(coords, 1000.0, 120.0, {"street_name": [[0, 5, "甲路"], [5, 10, "乙路"]],
                                      "road_environment": [[0, 3, "road"], [3, 10, "bridge"]]})
    pieces = route_pieces(r)
    assert [(p.street, p.structure) for p in pieces] == [("甲路", "road"), ("甲路", "bridge"), ("乙路", "bridge")]
    assert abs(sum(p.line.length for p in pieces) - 1000) < 1


def test_surface_road_under_elevated_is_not_flagged():
    hit = match_restricted(route_along(LINE_1KM, "市民大道四段", "road"),
                           restricted_df(LINE_1KM, "市民大道高架道路", "bridge"))
    assert hit.overlap_m == 0 and not hit.flagged


def test_route_on_restricted_bridge_is_flagged():
    hit = match_restricted(route_along(LINE_1KM, "市民大道高架道路", "bridge"),
                           restricted_df(LINE_1KM, "市民大道高架道路", "bridge"))
    assert hit.flagged and 990 < hit.overlap_m < 1010
    assert hit.names == ["市民大道高架道路"]


def test_name_conflict_on_same_structure_is_not_counted():
    hit = match_restricted(route_along(LINE_1KM, "環河南路", "bridge"),
                           restricted_df(LINE_1KM, "環河快速道路", "bridge"))
    assert hit.overlap_m == 0


def test_unnamed_restricted_way_still_matches():
    hit = match_restricted(route_along(LINE_1KM, "", "tunnel"),
                           restricted_df(LINE_1KM, "", "tunnel"))
    assert hit.flagged


def test_perpendicular_crossing_is_below_threshold():
    hit = match_restricted(route_along(NS_LINE, "", "road"),
                           restricted_df(EW_LINE, "", "road"))
    assert hit.overlap_m <= 2 * MATCH_BUFFER_M + 1 and not hit.flagged


def test_no_restricted_roads():
    hit = match_restricted(route_along(LINE_1KM, "", "road"), restricted_df(LINE_1KM, "", "road").iloc[0:0])
    assert hit.overlap_m == 0 and hit.lines == [] and hit.names == []


from routerisk.restricted import OVERRIDES_PATH, apply_override, load_overrides  # noqa: E402

OV_COLS = "osm_way_id,action,direction,reason,source,checked\n"


def _ov(rows):
    return pd.DataFrame(rows, columns=["osm_way_id", "action", "direction", "reason", "source", "checked"])


def test_load_overrides_rejects_bad_action(tmp_path):
    p = tmp_path / "ov.csv"
    p.write_text(OV_COLS + "1,maybe,both,x,y,2026-12-15\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_overrides(p)


def test_load_overrides_rejects_bad_direction(tmp_path):
    p = tmp_path / "ov.csv"
    p.write_text(OV_COLS + "1,ban,north,x,y,2026-12-15\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_overrides(p)


def test_override_ban_and_allow():
    ov = _ov([[1, "ban", "forward", "", "x", "2026-12-15"], [2, "allow", "both", "", "y", "2026-12-15"]])
    assert apply_override(1, None, ov) == ("explicit", "forward")
    assert apply_override(2, "inferred", ov) == (None, "both")
    assert apply_override(3, "inferred", ov) == ("inferred", "both")
    assert apply_override(3, None, ov) == (None, "both")


def test_overrides_file_is_valid():
    ov = load_overrides(OVERRIDES_PATH)
    assert ov["osm_way_id"].dtype.kind == "i"
    assert len(ov[ov.action == "ban"]) >= 3
    assert ov["osm_way_id"].is_unique
    # 三處官方禁行各至少一條
    for key in ("堤頂大道一段", "大直橋往明水路", "環河北路"):
        assert ov["reason"].str.contains(key).any()


def test_extract_restricted_applies_overrides(tmp_path):
    ov = _ov([[12, "ban", "forward", "", "x", "2026-12-15"], [11, "allow", "both", "", "y", "2026-12-15"]])
    df = extract_restricted(write_osm_fixture(tmp_path), overrides=ov)
    assert set(df["osm_id"]) == {10, 12}
    assert df.set_index("osm_id").loc[12, "direction"] == "forward"
    assert df.set_index("osm_id").loc[10, "direction"] == "both"


from shapely import LineString  # noqa: E402

from routerisk.restricted import restricted_near  # noqa: E402

X0, Y0 = 300000, 2770000


def test_restricted_near_keeps_only_close_roads():
    near_line = LineString([(X0, Y0 + 200), (X0 + 500, Y0 + 200)])
    far_line = LineString([(X0, Y0 + 1500), (X0 + 500, Y0 + 1500)])
    df = pd.DataFrame({"osm_id": [1, 2], "wkb": [shapely.to_wkb(near_line), shapely.to_wkb(far_line)]})
    out = restricted_near(df, [LineString([(X0, Y0), (X0 + 1000, Y0)])], margin_m=300)
    assert len(out) == 1 and out[0].equals(near_line)
    assert restricted_near(df, [], margin_m=300) == []
