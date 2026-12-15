from pathlib import Path

from routerisk.places import DEMO_PAIRS, PLACES


def test_places_inside_bbox_and_distinct():
    assert len(PLACES) == 10
    for lon, lat in PLACES.values():
        assert 121.28 <= lon <= 122.01 and 24.67 <= lat <= 25.30
    assert len(set(PLACES.values())) == 10


def test_demo_pairs_use_known_places():
    assert all(a in PLACES and b in PLACES for a, b in DEMO_PAIRS)


def test_places_not_on_restricted_ways():
    # 地點若緊貼禁行機車的車道，使用者會以為工具要他從那條車道出發
    import pandas as pd
    import shapely
    from pyproj import Transformer

    roads = pd.read_parquet(Path(__file__).resolve().parents[1] / "data/processed/restricted_roads.parquet")
    tree = shapely.STRtree(shapely.from_wkb(roads["wkb"]))
    to3826 = Transformer.from_crs("EPSG:4326", "EPSG:3826", always_xy=True)
    for name, (lon, lat) in PLACES.items():
        p = shapely.Point(*to3826.transform(lon, lat))
        nearest = tree.geometries[tree.nearest(p)]
        assert p.distance(nearest) > 15, name
