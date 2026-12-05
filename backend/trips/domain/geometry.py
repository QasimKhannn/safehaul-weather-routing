"""Distances and line simplification on (lon, lat) points. Pure math, no I/O."""

import math
from collections.abc import Sequence

from trips.domain.types import Coord

EARTH_RADIUS_M = 6_371_008.8


def haversine_m(a: Coord, b: Coord) -> float:
    lon1, lat1, lon2, lat2 = map(math.radians, (*a, *b))
    h = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    )
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(h))


def simplify(points: Sequence[Coord], tolerance_m: float) -> list[Coord]:
    """Douglas-Peucker: drop points closer than `tolerance_m` to the simplified line.

    Distances use a local flat projection, accurate to well under a metre at this scale.
    Iterative, so long polylines cannot hit the recursion limit.
    """
    if len(points) < 3:
        return list(points)

    mid_lat = math.radians(sum(lat for _, lat in points) / len(points))
    x_scale = math.cos(mid_lat) * math.pi / 180 * EARTH_RADIUS_M
    y_scale = math.pi / 180 * EARTH_RADIUS_M
    xy = [(lon * x_scale, lat * y_scale) for lon, lat in points]

    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    stack = [(0, len(points) - 1)]
    while stack:
        first, last = stack.pop()
        farthest, max_distance = -1, tolerance_m
        for index in range(first + 1, last):
            distance = _segment_distance(xy[index], xy[first], xy[last])
            if distance > max_distance:
                farthest, max_distance = index, distance
        if farthest != -1:
            keep[farthest] = True
            stack.extend(((first, farthest), (farthest, last)))
    return [point for point, kept in zip(points, keep, strict=True) if kept]


def _segment_distance(
    p: tuple[float, float], a: tuple[float, float], b: tuple[float, float]
) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    length_sq = dx * dx + dy * dy
    if length_sq == 0:
        return math.hypot(p[0] - a[0], p[1] - a[1])
    t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / length_sq))
    return math.hypot(p[0] - (a[0] + t * dx), p[1] - (a[1] + t * dy))


def detour_waypoints(origin: Coord, destination: Coord, offset_fraction: float) -> list[Coord]:
    """Two points beside the trip's midpoint, one each side, `offset_fraction` of the
    straight-line distance away. Used to ask the router for extra alternatives (RT-2).
    """
    mid_lat = math.radians((origin[1] + destination[1]) / 2)
    # Work in a flat frame where one unit is the same distance east-west and north-south.
    dx = (destination[0] - origin[0]) * math.cos(mid_lat)
    dy = destination[1] - origin[1]
    mid = ((origin[0] + destination[0]) / 2, (origin[1] + destination[1]) / 2)
    left = (-dy * offset_fraction / math.cos(mid_lat), dx * offset_fraction)
    return [
        (mid[0] + left[0], mid[1] + left[1]),
        (mid[0] - left[0], mid[1] - left[1]),
    ]
