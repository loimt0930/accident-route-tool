"""路線的資料結構（計算方式見 router.py）。"""

from __future__ import annotations

from dataclasses import dataclass, field

LonLat = tuple[float, float]


@dataclass
class Route:
    coords: list[LonLat]              # [lon, lat]
    distance_m: float
    time_s: float
    details: dict[str, list[list]]    # street_name、road_environment，各為 [from_idx, to_idx, value]
    ways: list[tuple[int, bool]] = field(default_factory=list)   # 經過的 OSM way 與是否順向
