"""One trip plan end to end: geocode, route, checkpoints, weather, risk, ranking (CP-5)."""

import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from django.core.cache import cache

from config.env import env
from trips.domain.checkpoints import MAX_FORECAST_GAP, forecast_at, place_checkpoints
from trips.domain.geometry import simplify
from trips.domain.ranking import rank_routes
from trips.domain.risk import assess_risk
from trips.domain.types import (
    Checkpoint,
    CheckpointPosition,
    Coord,
    HourlyForecast,
    RankedRoute,
    Recommendation,
    RoadRoute,
    RouteToRank,
)
from trips.services import http
from trips.services.geocoding import Place, geocode_trip
from trips.services.routing import fetch_routes
from trips.services.weather import (
    ForecastWindow,
    fetch_forecasts,
    forecast_key,
    log_call_weight,
)

logger = logging.getLogger(__name__)

GEOMETRY_TOLERANCE_M = 8.0  # contract limit is 10 m; the 2 m margin covers projection error
HEATMAP_TTL_S = 30 * 60  # contract: heatmap available for 30 minutes after the plan call


@dataclass(frozen=True)
class TripRequest:
    origin: str
    destination: str
    departure: datetime  # UTC
    load_lb: float
    spacing_mi: int


@dataclass(frozen=True)
class PlannedRoute:
    ranked: RankedRoute
    distance_mi: float
    duration_s: int
    arrival: datetime
    geometry: tuple[Coord, ...]  # simplified for display
    checkpoints: tuple[Checkpoint, ...]


@dataclass(frozen=True)
class TripPlan:
    request: TripRequest
    origin: Place
    destination: Place
    routes: tuple[PlannedRoute, ...]  # rank order
    recommendation: Recommendation
    warnings: tuple[str, ...]
    heatmap_id: str


def heatmap_cache_key(heatmap_id: str) -> str:
    return f"heatmap:v1:{heatmap_id}"


def plan_trip(request: TripRequest) -> TripPlan:
    with http.new_client() as client:
        origin, destination = geocode_trip(
            client, request.origin, request.destination, env.here_api_key
        )
        roads, warnings = fetch_routes(
            client, origin.coord, destination.coord, request.departure, env.here_api_key
        )
        positions = [place_checkpoints(r, request.departure, request.spacing_mi) for r in roads]
        # CP-4 picks the hour nearest each ETA within 30 min, so only that window is needed.
        batch = fetch_forecasts(
            client,
            (
                ForecastWindow(p.coord, p.eta - MAX_FORECAST_GAP, p.eta + MAX_FORECAST_GAP)
                for route in positions
                for p in route
            ),
        )
    log_call_weight(batch)

    checkpoints = [
        tuple(_score(p, batch.forecasts[forecast_key(p.coord)], request.load_lb) for p in route)
        for route in positions
    ]
    ranking = rank_routes(
        [
            RouteToRank(distance_mi=cps[-1].mile, duration_s=road.duration_s, checkpoints=cps)
            for road, cps in zip(roads, checkpoints, strict=True)
        ]
    )
    routes = tuple(
        _planned(ranked, roads[ranked.input_index], checkpoints[ranked.input_index], request)
        for ranked in ranking.routes
    )

    unknown = sum(cp.weather is None for route in checkpoints for cp in route)
    if unknown:
        warnings.append(
            "1 checkpoint has no forecast."
            if unknown == 1
            else f"{unknown} checkpoints have no forecast."
        )
    warnings.extend(ranking.warnings)

    heatmap_id = str(uuid.uuid4())
    _store_heatmap_inputs(heatmap_id, request, routes)
    return TripPlan(
        request=request,
        origin=origin,
        destination=destination,
        routes=routes,
        recommendation=ranking.recommendation,
        warnings=tuple(warnings),
        heatmap_id=heatmap_id,
    )


def _score(position: CheckpointPosition, forecast: HourlyForecast, load_lb: float) -> Checkpoint:
    found = forecast_at(forecast, position.eta)
    forecast_time, weather = found if found else (None, None)
    return Checkpoint(
        mile=position.mile,
        coord=position.coord,
        eta=position.eta,
        forecast_time=forecast_time,
        weather=weather,
        risk=assess_risk(weather, load_lb),
    )


def _planned(
    ranked: RankedRoute, road: RoadRoute, checkpoints: tuple[Checkpoint, ...], request: TripRequest
) -> PlannedRoute:
    return PlannedRoute(
        ranked=ranked,
        distance_mi=checkpoints[-1].mile,
        duration_s=road.duration_s,
        arrival=request.departure + timedelta(seconds=road.duration_s),
        geometry=tuple(simplify(road.points, GEOMETRY_TOLERANCE_M)),
        checkpoints=checkpoints,
    )


def _store_heatmap_inputs(
    heatmap_id: str, request: TripRequest, routes: tuple[PlannedRoute, ...]
) -> None:
    """Only the inputs: the heatmap endpoint builds the grid on first request (plan.md §3)."""
    cache.set(
        heatmap_cache_key(heatmap_id),
        {
            "departure": request.departure.isoformat(),
            "load_lb": request.load_lb,
            "routes": [[list(coord) for coord in route.geometry] for route in routes],
        },
        timeout=HEATMAP_TTL_S,
    )
