import math

import pytest

from trips.domain.geometry import haversine_m
from trips.domain.grid import (
    CORRIDOR_M,
    MAX_CELLS,
    METERS_PER_DEG_LAT,
    corridor_cells,
    corridor_grid,
)
from trips.domain.types import Coord

NORTH_SOUTH = [(-105.0, 39.0), (-105.0, 41.0)]
L_SHAPE = [(-105.0, 39.0), (-105.0, 41.0), (-103.0, 41.0)]
ACROSS_ANTIMERIDIAN = [(179.8, 52.0), (-179.8, 52.0)]
COAST_TO_COAST = [(-120.0, 35.0), (-80.0, 35.0)]


@pytest.mark.parametrize(
    ("name", "routes", "cell_deg", "count", "included", "excluded"),
    [
        (
            # 25 mi = 40.2 km. At lat 39-41 a 0.25 deg column is ~21 km wide, so the columns
            # at ±0.25 deg are in and ±0.5 deg (~43 km) are out. Rows run 38.75..41.25.
            "north-south corridor",
            [NORTH_SOUTH],
            0.25,
            3 * 11,
            [(-105.25, 40.0), (-105.0, 38.75), (-104.75, 41.25)],
            [(-105.5, 40.0), (-104.5, 40.0), (-105.0, 38.5), (-105.0, 41.5)],
        ),
        (
            "the empty corner of an L-shaped route's box is dropped",
            [L_SHAPE],
            0.25,
            None,
            [(-104.0, 41.0), (-103.0, 41.25), (-105.0, 39.0)],
            [(-103.0, 39.0), (-104.0, 40.0), (-103.5, 39.5)],
        ),
        (
            "two overlapping routes give each cell once",
            [NORTH_SOUTH, NORTH_SOUTH],
            0.25,
            3 * 11,
            [(-105.0, 40.0)],
            [],
        ),
        (
            "a route across the antimeridian keeps both sides and nothing in between",
            [ACROSS_ANTIMERIDIAN],
            0.25,
            None,
            [(179.75, 52.0), (-180.0, 52.0), (-179.75, 52.0), (179.5, 52.25)],
            [(0.0, 52.0), (180.0, 52.0), (178.5, 52.0), (-178.5, 52.0)],
        ),
        (
            # ~480 cells at 0.25 deg; one row of 81 at 0.5 deg.
            "a corridor over the cap gets larger cells",
            [COAST_TO_COAST],
            0.5,
            81,
            [(-120.0, 35.0), (-100.0, 35.0), (-80.0, 35.0)],
            [(-120.5, 35.0), (-100.0, 35.5), (-100.0, 34.5)],
        ),
    ],
)
def test_corridor_grid(
    name: str,
    routes: list[list[Coord]],
    cell_deg: float,
    count: int | None,
    included: list[Coord],
    excluded: list[Coord],
) -> None:
    grid = corridor_grid(routes)
    assert grid.cell_deg == cell_deg
    assert len(grid.centres) <= MAX_CELLS
    if count is not None:
        assert len(grid.centres) == count
    assert len(set(grid.centres)) == len(grid.centres)
    for centre in included:
        assert centre in grid.centres, centre
    for centre in excluded:
        assert centre not in grid.centres, centre


def test_every_kept_centre_is_inside_the_corridor() -> None:
    grid = corridor_grid([L_SHAPE])
    dense = [(-105.0, 39.0 + k / 1000) for k in range(2001)] + [
        (-105.0 + k / 1000, 41.0) for k in range(2001)
    ]
    for centre in grid.centres:
        nearest = min(haversine_m(centre, p) for p in dense)
        assert nearest <= CORRIDOR_M + 1, centre


def test_grid_is_capped_before_enlarging() -> None:
    at_base = corridor_cells([COAST_TO_COAST], 0.25)
    assert len(at_base) > MAX_CELLS  # so the 0.5 deg grid above really is an enlargement


def test_centres_are_wrapped_into_minus_180_to_180() -> None:
    grid = corridor_grid([ACROSS_ANTIMERIDIAN])
    assert all(-180 <= lon < 180 for lon, _ in grid.centres)
    assert len(grid.centres) < 60  # a naive box would span the globe: thousands of cells


def test_large_cells_cover_a_route_between_their_centres() -> None:
    # Route at lat 40.5, midway between 1 deg rows: 55 km from each centre, beyond the 40 km
    # corridor. Reach grows to half the cell diagonal so the cells it crosses are still kept.
    centres = corridor_cells([[(-105.0, 40.5), (-100.0, 40.5)]], 1.0)
    assert (-103.0, 40.0) in centres
    assert (-103.0, 41.0) in centres
    half_diagonal_m = METERS_PER_DEG_LAT * math.sqrt(2) / 2
    assert half_diagonal_m > CORRIDOR_M


def test_cell_size_must_divide_360() -> None:
    with pytest.raises(ValueError, match="divide 360"):
        corridor_cells([NORTH_SOUTH], 0.7)


def test_no_routes_gives_no_cells() -> None:
    assert corridor_grid([]).centres == ()
