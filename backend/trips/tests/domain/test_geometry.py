import math
from itertools import pairwise

import pytest

from trips.domain.geometry import EARTH_RADIUS_M, detour_waypoints, haversine_m, simplify
from trips.domain.types import Coord
from trips.services.planner import GEOMETRY_TOLERANCE_M

METERS_PER_DEGREE_LAT = 111_195  # on the 6,371,008.8 m sphere


def test_haversine_one_degree_of_latitude() -> None:
    assert haversine_m((-105.0, 39.0), (-105.0, 40.0)) == pytest.approx(
        METERS_PER_DEGREE_LAT, rel=1e-4
    )


def test_haversine_same_point_is_zero() -> None:
    assert haversine_m((-105.0, 39.0), (-105.0, 39.0)) == 0


def lat_offset(meters: float) -> float:
    return meters / METERS_PER_DEGREE_LAT


@pytest.mark.parametrize(
    ("bump_m", "kept"),
    [
        pytest.param(5, False, id="5m-bump-dropped"),
        pytest.param(9.9, False, id="9.9m-bump-dropped"),
        pytest.param(10.5, True, id="10.5m-bump-kept"),
        pytest.param(50, True, id="50m-bump-kept"),
    ],
)
def test_simplify_keeps_only_points_farther_than_tolerance(bump_m: float, kept: bool) -> None:
    # A west-east line along latitude 40 with one point pushed north by bump_m.
    bumped = (-105.0, 40.0 + lat_offset(bump_m))
    line = [(-105.01, 40.0), bumped, (-104.99, 40.0)]
    result = simplify(line, tolerance_m=10)
    assert (bumped in result) is kept
    assert result[0] == line[0] and result[-1] == line[-1]


def test_simplify_drops_collinear_points_and_keeps_corners() -> None:
    straight = [(-105.0 + i * 0.001, 40.0) for i in range(100)]
    corner = straight[-1]
    north = [(corner[0], 40.0 + i * 0.001) for i in range(1, 100)]
    result = simplify(straight + north, tolerance_m=10)
    assert result == [straight[0], corner, north[-1]]


@pytest.mark.parametrize("points", [[], [(-105.0, 40.0)], [(-105.0, 40.0), (-104.0, 41.0)]])
def test_simplify_leaves_short_lines_alone(points: list[tuple[float, float]]) -> None:
    assert simplify(points, tolerance_m=10) == points


def test_detour_waypoints_sit_either_side_of_the_midpoint() -> None:
    origin, destination = (-105.0, 39.0), (-105.0, 41.0)  # due north, 2 degrees
    left, right = detour_waypoints(origin, destination, offset_fraction=0.15)
    trip_m = haversine_m(origin, destination)
    midpoint = (-105.0, 40.0)
    for waypoint in (left, right):
        assert waypoint[1] == pytest.approx(40.0)  # on the perpendicular through the midpoint
        assert haversine_m(midpoint, waypoint) == pytest.approx(0.15 * trip_m, rel=0.01)
    assert left[0] < -105.0 < right[0]  # west of a northbound trip is its left


def _ground_offset_m(p: Coord, a: Coord, b: Coord) -> float:
    """Metres from p to segment a-b, in a flat frame scaled at p's own latitude."""
    x_scale = math.cos(math.radians(p[1])) * math.pi / 180 * EARTH_RADIUS_M
    y_scale = math.pi / 180 * EARTH_RADIUS_M

    def xy(c: Coord) -> tuple[float, float]:
        return ((c[0] - p[0]) * x_scale, (c[1] - p[1]) * y_scale)

    (ax, ay), (bx, by) = xy(a), xy(b)
    dx, dy = bx - ax, by - ay
    t = max(0.0, min(1.0, -(ax * dx + ay * dy) / (dx * dx + dy * dy)))
    return math.hypot(ax + t * dx, ay + t * dy)


def test_planner_tolerance_keeps_a_long_north_south_route_within_10_m() -> None:
    # Laredo-to-Canada span (27.5N to 49N): the flat frame uses the middle latitude, so at the
    # southern end it under-measures east-west offsets by ~11%. Offsets of 0-14 m every ~220 m.
    metres_per_degree_lon_south = math.cos(math.radians(27.5)) * math.pi / 180 * EARTH_RADIUS_M
    points: list[Coord] = [
        (-100.0 + ((i * 7) % 15) * (i % 2) / metres_per_degree_lon_south, 27.5 + i * 0.002)
        for i in range(10_751)
    ]
    kept = simplify(points, GEOMETRY_TOLERANCE_M)
    kept_index = {point: index for index, point in enumerate(points)}
    vertex_indices = [kept_index[point] for point in kept]

    worst = max(
        _ground_offset_m(points[i], points[start], points[end])
        for start, end in pairwise(vertex_indices)
        for i in range(start + 1, end)
    )
    assert len(kept) < len(points)  # it did simplify
    assert worst < 10.0
