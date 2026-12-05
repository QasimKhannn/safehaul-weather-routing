"""HERE Routing v8 truck routes, with waypoint alternatives when HERE returns fewer (RT-1..3)."""

import logging
from datetime import UTC, datetime
from typing import Any

import flexpolyline  # type: ignore[import-untyped]  # HERE's official decoder ships no types
import httpx
from django.core.cache import cache
from pydantic import BaseModel, ValidationError

from trips.domain.geometry import detour_waypoints
from trips.domain.types import Coord, RoadRoute, Span
from trips.services.exceptions import NoRouteError, UpstreamError
from trips.services.http import get_json

logger = logging.getLogger(__name__)

ROUTES_URL = "https://router.hereapi.com/v8/routes"
SERVICE = "routing"
TARGET_ROUTES = 3
DETOUR_OFFSET_FRACTION = 0.15  # waypoint distance from the midpoint, as a share of the trip
MAX_DETOUR_RATIO = 1.5  # drop generated routes longer than this times the shortest route
SAME_ROUTE_TOLERANCE = 0.01  # within 1% on both length and time counts as the same route
CACHE_TTL_S = 30 * 60  # NF-8; same lifetime as cached weather
CACHE_COORD_DECIMALS = 4  # ~11 m: the same geocoded places always hit the same entry


class _HereSpan(BaseModel):
    offset: int
    length: float
    duration: float


class _HereSummary(BaseModel):
    length: float
    duration: int


class _HereSection(BaseModel):
    polyline: str
    summary: _HereSummary
    spans: list[_HereSpan]


class _HereRoute(BaseModel):
    sections: list[_HereSection]


class _HereResponse(BaseModel):
    routes: list[_HereRoute]


def fetch_routes(
    client: httpx.Client, origin: Coord, destination: Coord, departure: datetime, api_key: str
) -> tuple[list[RoadRoute], list[str]]:
    """Up to 3 distinct truck routes and any warnings. Raises NoRouteError if there are none."""
    routes = _request_routes(client, origin, destination, departure, api_key, via=None)
    if not routes:
        raise NoRouteError()

    # From the rounded ends, so the waypoints (and their cache keys) are stable too.
    rounded_ends = (_rounded(origin), _rounded(destination))
    for waypoint in detour_waypoints(*rounded_ends, DETOUR_OFFSET_FRACTION):
        if len(routes) >= TARGET_ROUTES:
            break
        try:
            candidates = _request_routes(
                client, origin, destination, departure, api_key, via=waypoint
            )
        except UpstreamError:
            # RT-2: alternatives are best effort; the routes already found still answer.
            logger.warning("Waypoint alternative request failed; keeping %d routes", len(routes))
            continue
        shortest = min(route.length_m for route in routes)
        routes.extend(
            route
            for route in candidates
            if route.length_m <= MAX_DETOUR_RATIO * shortest
            and not any(_same_route(route, known) for known in routes)
        )

    routes = routes[:TARGET_ROUTES]
    warnings = [] if len(routes) >= TARGET_ROUTES else [_only_found(len(routes))]
    return routes, warnings


def _only_found(count: int) -> str:
    return "Only 1 route found." if count == 1 else f"Only {count} routes found."


def _same_route(a: RoadRoute, b: RoadRoute) -> bool:
    return (
        abs(a.length_m - b.length_m) <= SAME_ROUTE_TOLERANCE * b.length_m
        and abs(a.duration_s - b.duration_s) <= SAME_ROUTE_TOLERANCE * b.duration_s
    )


def route_params(
    origin: Coord, destination: Coord, departure: datetime, via: Coord | None
) -> dict[str, Any]:
    """Query parameters for one HERE request, without the API key."""
    params: dict[str, Any] = {
        "transportMode": "truck",
        "origin": _lat_lng(origin),
        "destination": _lat_lng(destination),
        "departureTime": departure.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "return": "polyline,summary",
        # speedLimit is requested only because it splits spans wherever the limit changes,
        # giving ETA steps of a few miles instead of one span for the whole route.
        "spans": "length,duration,speedLimit",
        "alternatives": 0 if via else TARGET_ROUTES - 1,
    }
    if via:
        params["via"] = f"{_lat_lng(via)}!passThrough=true"
    return params


def _lat_lng(coord: Coord) -> str:
    return f"{coord[1]:.6f},{coord[0]:.6f}"


def _request_routes(
    client: httpx.Client,
    origin: Coord,
    destination: Coord,
    departure: datetime,
    api_key: str,
    via: Coord | None,
) -> list[RoadRoute]:
    """One HERE request, cached as its raw response (compact encoded polylines) for 30 min.

    The key includes the departure hour: HERE's durations depend on departureTime, so a
    different hour must not reuse them (CP-3, CP-5). Within one hour the first answer is
    reused.
    """
    key = _cache_key(origin, destination, via, departure)
    body = cache.get(key)
    from_cache = body is not None
    if not from_cache:
        params = {**route_params(origin, destination, departure, via), "apiKey": api_key}
        body = get_json(client, ROUTES_URL, params, SERVICE)
    try:
        routes = [parse_route(route) for route in _HereResponse.model_validate(body).routes]
    except (ValidationError, ValueError):
        raise UpstreamError("The routing service returned an unexpected response.") from None
    if not from_cache:
        cache.set(key, body, timeout=CACHE_TTL_S)  # only responses that parsed are cached
    return routes


def _rounded(coord: Coord) -> Coord:
    return (round(coord[0], CACHE_COORD_DECIMALS), round(coord[1], CACHE_COORD_DECIMALS))


def _cache_key(origin: Coord, destination: Coord, via: Coord | None, departure: datetime) -> str:
    def text(coord: Coord) -> str:
        lon, lat = _rounded(coord)
        return f"{lat:.{CACHE_COORD_DECIMALS}f},{lon:.{CACHE_COORD_DECIMALS}f}"

    hour = departure.astimezone(UTC).strftime("%Y-%m-%dT%HZ")  # rounded down to the hour
    via_text = text(via) if via else "-"
    return f"routes:v2:{text(origin)}:{text(destination)}:{via_text}:{hour}"


def parse_route(route: _HereRoute) -> RoadRoute:
    """Join a route's sections into one polyline with spans indexed into it."""
    points: list[Coord] = []
    spans: list[Span] = []
    for section in route.sections:
        offset = len(points)
        points.extend((lng, lat) for lat, lng, *_ in flexpolyline.decode(section.polyline))
        spans.extend(Span(offset + s.offset, s.length, s.duration) for s in section.spans)
    return RoadRoute(
        points=tuple(points),
        spans=tuple(spans),
        length_m=sum(section.summary.length for section in route.sections),
        duration_s=sum(section.summary.duration for section in route.sections),
    )
