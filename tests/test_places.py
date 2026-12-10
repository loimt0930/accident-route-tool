from pathlib import Path

from routerisk.places import DEMO_PAIRS, PLACES, cache_dir


def test_places_inside_bbox_and_distinct():
    assert len(PLACES) == 10
    for lon, lat in PLACES.values():
        assert 121.28 <= lon <= 122.01 and 24.67 <= lat <= 25.30
    assert len(set(PLACES.values())) == 10


def test_demo_pairs_use_known_places():
    assert all(a in PLACES and b in PLACES for a, b in DEMO_PAIRS)


def test_cache_dir_env_override(monkeypatch, tmp_path):
    monkeypatch.setenv("ROUTERISK_CACHE_DIR", str(tmp_path))
    assert cache_dir() == tmp_path
    monkeypatch.delenv("ROUTERISK_CACHE_DIR")
    assert cache_dir().parts[-2:] == ("data", "route_cache")


def test_cached_destinations(monkeypatch, tmp_path):
    from routerisk.places import cached_destinations
    from routerisk.routing import cache_path
    monkeypatch.setenv("ROUTERISK_CACHE_DIR", str(tmp_path))
    cache_path(tmp_path, PLACES["臺大正門"], PLACES["臺北車站"]).write_text("[]")
    assert cached_destinations("臺大正門") == ["臺北車站"]
    assert cached_destinations("臺北車站") == []


def test_places_not_on_restricted_ways():
    # 地點若落在禁行機車的車道上，GraphHopper 會從那條車道起步，每條路線一開始就被算進重疊長度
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
