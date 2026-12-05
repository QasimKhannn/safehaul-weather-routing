"""Corridor grid for the heatmap (HM-1). Pure geometry: no Django, no I/O.

The grid is the routes' bounding box, expanded by the corridor width and split into square
cells, keeping only cells whose centre is within the corridor of some route. Instead of
testing every cell of the box, cells are found from points sampled along the routes, which
gives the same cells without touching the empty corners of a long diagonal box.
"""

import math
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from trips.domain.geometry import EARTH_RADIUS_M, haversine_m
from trips.domain.types import Coord

METERS_PER_MILE = 1609.344
CORRIDOR_M = 25 * METERS_PER_MILE
BASE_CELL_DEG = 0.25
# Each enlargement doubles the cell. Every size divides 360, so cell columns line up across
# the antimeridian.
MAX_CELL_DEG = 8.0
MAX_CELLS = 300  # one Open-Meteo call each; keeps a grid build well inside the free quota
# A centre's distance to the route is measured to these samples, so it can read up to half
# the spacing (1 km) too far: small next to a 40 km corridor.
SAMPLE_SPACING_M = 2_000.0
METERS_PER_DEG_LAT = EARTH_RADIUS_M * math.pi / 180
COORD_DECIMALS = 6  # strips float noise from i * cell_deg


@dataclass(frozen=True)
class CorridorGrid:
    cell_deg: float
    centres: tuple[Coord, ...]  # (lon, lat), lon in [-180, 180), sorted by lat then lon


def corridor_grid(routes: Sequence[Sequence[Coord]]) -> CorridorGrid:
    """Cells of BASE_CELL_DEG, or the smallest doubling of it that fits MAX_CELLS."""
    cell_deg = BASE_CELL_DEG
    while True:
        centres = corridor_cells(routes, cell_deg)
        if len(centres) <= MAX_CELLS or cell_deg >= MAX_CELL_DEG:
            return CorridorGrid(cell_deg=cell_deg, centres=centres)
        cell_deg *= 2


def corridor_cells(routes: Sequence[Sequence[Coord]], cell_deg: float) -> tuple[Coord, ...]:
    """Centres of `cell_deg` cells within reach of any route.

    Reach is the corridor, or half the cell's diagonal when cells are larger than that, so
    every cell a route passes through is kept and enlarged grids have no gaps along the road.
    """
    if 360 % cell_deg != 0:
        raise ValueError(f"cell_deg must divide 360: {cell_deg!r}")
    half_diagonal_m = cell_deg * METERS_PER_DEG_LAT * math.sqrt(2) / 2
    reach_m = max(CORRIDOR_M, half_diagonal_m)
    reach_lat_deg = reach_m / METERS_PER_DEG_LAT
    columns = round(360 / cell_deg)

    kept: dict[tuple[int, int], Coord] = {}
    for sample in (p for route in routes for p in _samples(route)):
        lon, lat = sample
        # A degree of longitude is shortest at the box's edge nearest a pole.
        widest_lat = min(abs(lat) + reach_lat_deg, 89.0)
        reach_lon_deg = reach_lat_deg / math.cos(math.radians(widest_lat))
        for j in _indexes(lat - reach_lat_deg, lat + reach_lat_deg, cell_deg):
            centre_lat = round(j * cell_deg, COORD_DECIMALS)
            if abs(centre_lat) > 90:
                continue
            for i in _indexes(lon - reach_lon_deg, lon + reach_lon_deg, cell_deg):
                key = (i % columns, j)
                if key in kept:
                    continue
                centre = (_wrap_lon(i * cell_deg), centre_lat)
                if haversine_m(sample, centre) <= reach_m:
                    kept[key] = centre
    return tuple(sorted(kept.values(), key=lambda c: (c[1], c[0])))


def _indexes(low: float, high: float, cell_deg: float) -> range:
    """Indexes k with low <= k * cell_deg <= high."""
    return range(math.ceil(low / cell_deg), math.floor(high / cell_deg) + 1)


def _wrap_lon(lon: float) -> float:
    return round((lon + 180) % 360 - 180, COORD_DECIMALS)


def _samples(route: Sequence[Coord]) -> Iterator[Coord]:
    """Route points with extra points so none is more than SAMPLE_SPACING_M from the next.

    Longitudes are unwrapped so a segment crossing the antimeridian is the short way round
    (179.9 to -179.9 is 0.2 degrees, not 359.8). Unwrapped values may pass ±180; callers wrap.
    """
    if not route:
        return
    previous = route[0]
    yield previous
    for lon, lat in route[1:]:
        delta = lon - previous[0]
        if delta > 180:
            lon -= 360 * math.ceil((delta - 180) / 360)
        elif delta < -180:
            lon += 360 * math.ceil((-delta - 180) / 360)
        steps = max(1, math.ceil(haversine_m(previous, (lon, lat)) / SAMPLE_SPACING_M))
        for step in range(1, steps + 1):
            t = step / steps
            yield (previous[0] + (lon - previous[0]) * t, previous[1] + (lat - previous[1]) * t)
        previous = (lon, lat)
