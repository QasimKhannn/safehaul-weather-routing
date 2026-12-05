"""Checkpoint positions along a route, their ETAs (CP-1..CP-3) and forecast hours (CP-4)."""

from bisect import bisect_left, bisect_right
from collections.abc import Sequence
from datetime import datetime, timedelta
from itertools import pairwise

from trips.domain.geometry import haversine_m
from trips.domain.types import CheckpointPosition, Coord, HourlyForecast, RoadRoute, Weather
from trips.domain.units import METERS_PER_MILE

MIN_GAP_TO_DESTINATION_MI = 1.0  # a spacing mark this close to the end, or closer, is dropped
_FLOAT_SLACK_M = 1e-6
MAX_FORECAST_GAP = timedelta(minutes=30)  # an ETA farther than this from any hour is missing


def place_checkpoints(
    route: RoadRoute, departure: datetime, spacing_mi: float
) -> list[CheckpointPosition]:
    """Origin, every `spacing_mi` along the road, and the destination (CP-1, CP-2).

    A spacing mark 1 mi or less before the destination is dropped: it would duplicate
    the destination's forecast. The origin and destination always stay.
    Distance is the router's road length, not straight-line distance. ETAs interpolate
    linearly inside each routing step (CP-3), so slow and fast stretches keep their speeds.
    """
    if departure.tzinfo is None:
        raise ValueError("departure must be timezone-aware.")
    if spacing_mi <= 0:
        raise ValueError(f"spacing_mi must be positive: {spacing_mi!r}")

    distance_m, time_s = _cumulative_distance_and_time(route)
    total_m = distance_m[-1]
    spacing_m = spacing_mi * METERS_PER_MILE

    last_mark_m = total_m - MIN_GAP_TO_DESTINATION_MI * METERS_PER_MILE - _FLOAT_SLACK_M
    marks = [0.0]
    marks.extend(
        step * spacing_m
        for step in range(1, int(total_m // spacing_m) + 1)
        if step * spacing_m < last_mark_m
    )

    positions = []
    for mark in marks:
        coord, seconds = _interpolate(route.points, distance_m, time_s, mark)
        positions.append(
            CheckpointPosition(
                mile=mark / METERS_PER_MILE,
                coord=coord,
                eta=departure + timedelta(seconds=seconds),
            )
        )
    # The destination's ETA is exactly the route's arrival time, free of float drift.
    positions.append(
        CheckpointPosition(
            mile=total_m / METERS_PER_MILE,
            coord=route.points[-1],
            eta=departure + timedelta(seconds=route.duration_s),
        )
    )
    return positions


def _cumulative_distance_and_time(route: RoadRoute) -> tuple[list[float], list[float]]:
    """Road metres and seconds from the origin at every polyline point.

    Each step's length and duration come from the router; inside a step they are spread
    over its points in proportion to the straight-line length of each piece.
    """
    points = route.points
    distance_m = [0.0] * len(points)
    time_s = [0.0] * len(points)
    starts = [span.start_index for span in route.spans]
    if starts[0] != 0 or any(b <= a for a, b in pairwise(starts)):
        raise ValueError("Spans must start at point 0 and have increasing start indexes.")

    for span_index, span in enumerate(route.spans):
        first = span.start_index
        last = starts[span_index + 1] if span_index + 1 < len(starts) else len(points) - 1
        pieces = [haversine_m(points[i], points[i + 1]) for i in range(first, last)]
        if not pieces:
            if span.length_m or span.duration_s:
                raise ValueError(f"Span at point {first} has length but no polyline points.")
            continue
        geometric = sum(pieces)
        for offset, piece in enumerate(pieces):
            share = piece / geometric if geometric else 1 / len(pieces)
            i = first + offset
            distance_m[i + 1] = distance_m[i] + share * span.length_m
            time_s[i + 1] = time_s[i] + share * span.duration_s
    return distance_m, time_s


def _interpolate(
    points: Sequence[Coord], distance_m: Sequence[float], time_s: Sequence[float], at_m: float
) -> tuple[Coord, float]:
    if at_m >= distance_m[-1]:
        return points[-1], time_s[-1]
    i = max(bisect_right(distance_m, at_m) - 1, 0)
    length = distance_m[i + 1] - distance_m[i]
    f = (at_m - distance_m[i]) / length if length else 0.0
    (lon1, lat1), (lon2, lat2) = points[i], points[i + 1]
    coord = (lon1 + f * (lon2 - lon1), lat1 + f * (lat2 - lat1))
    return coord, time_s[i] + f * (time_s[i + 1] - time_s[i])


def forecast_at(forecast: HourlyForecast | None, eta: datetime) -> tuple[datetime, Weather] | None:
    """The forecast hour nearest `eta` and its weather (CP-4); ties go to the later hour.

    None when there is no forecast within 30 minutes of the ETA or that hour has missing
    values, so the checkpoint is scored Unknown, never Low (RK-4).
    """
    if forecast is None or not forecast.times:
        return None
    i = bisect_left(forecast.times, eta)
    candidates = [j for j in (i - 1, i) if 0 <= j < len(forecast.times)]
    # min() keeps the first of equal keys; the later hour is listed last, so sort it first.
    nearest = min(reversed(candidates), key=lambda j: abs(forecast.times[j] - eta))
    if abs(forecast.times[nearest] - eta) > MAX_FORECAST_GAP:
        return None
    weather = forecast.weather[nearest]
    return None if weather is None else (forecast.times[nearest], weather)
