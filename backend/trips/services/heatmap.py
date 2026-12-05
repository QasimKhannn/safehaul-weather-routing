"""The corridor heatmap: 49 hourly risk scores per grid cell, built once per plan (HM-1..4)."""

import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from django.core.cache import cache

from trips.domain.grid import corridor_grid
from trips.domain.risk import assess_risk, risk_score
from trips.domain.types import Coord, HourlyForecast
from trips.services import http
from trips.services.exceptions import HeatmapNotFoundError
from trips.services.planner import HEATMAP_TTL_S, heatmap_cache_key
from trips.services.weather import (
    ForecastWindow,
    fetch_forecasts,
    forecast_key,
    log_call_weight,
)

logger = logging.getLogger(__name__)

HOURS = 49  # contract: hour 0 is the departure hour, then 48 more
UNKNOWN_SCORE = -1


@dataclass(frozen=True)
class HeatmapCell:
    coord: Coord  # cell centre
    risk: tuple[int, ...]  # HOURS scores, 0-4, or UNKNOWN_SCORE


@dataclass(frozen=True)
class Heatmap:
    start: datetime  # UTC, on the hour
    cell_deg: float
    cells: tuple[HeatmapCell, ...]


def grid_cache_key(heatmap_id: str) -> str:
    return f"heatmap-grid:v1:{heatmap_id}"


def get_heatmap(heatmap_id: str) -> Heatmap:
    """The finished grid for a plan's heatmap_id, built on the first request and then cached.

    The grid is only served while the plan's inputs are still cached, so it expires with
    them even though Django's cache cannot say how long the inputs have left.
    """
    try:
        uuid.UUID(heatmap_id)
    except ValueError:
        raise HeatmapNotFoundError() from None
    # One cache round trip for both: on a remote Redis each trip costs a network hop.
    inputs_key, grid_key = heatmap_cache_key(heatmap_id), grid_cache_key(heatmap_id)
    found = cache.get_many([inputs_key, grid_key])
    inputs: dict[str, Any] | None = found.get(inputs_key)
    if inputs is None:
        raise HeatmapNotFoundError()
    cached: Heatmap | None = found.get(grid_key)
    if cached is not None:
        return cached
    heatmap = build_heatmap(
        routes=[[(lon, lat) for lon, lat in route] for route in inputs["routes"]],
        departure=datetime.fromisoformat(inputs["departure"]),
        load_lb=inputs["load_lb"],
    )
    cache.set(grid_key, heatmap, timeout=HEATMAP_TTL_S)
    return heatmap


def build_heatmap(routes: list[list[Coord]], departure: datetime, load_lb: float) -> Heatmap:
    start = departure.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
    grid = corridor_grid(routes)
    with http.new_client() as client:
        last_hour = start + timedelta(hours=HOURS - 1)
        batch = fetch_forecasts(
            client, (ForecastWindow(centre, start, last_hour) for centre in grid.centres)
        )
    logger.info("Heatmap grid: %d cells of %.2f deg", len(grid.centres), grid.cell_deg)
    log_call_weight(batch)

    hours = [start + timedelta(hours=h) for h in range(HOURS)]
    cells = tuple(
        HeatmapCell(
            coord=centre,
            risk=_hourly_scores(batch.forecasts[forecast_key(centre)], hours, load_lb),
        )
        for centre in grid.centres
    )
    return Heatmap(start=start, cell_deg=grid.cell_deg, cells=cells)


def _hourly_scores(
    forecast: HourlyForecast, hours: list[datetime], load_lb: float
) -> tuple[int, ...]:
    by_time = dict(zip(forecast.times, forecast.weather, strict=True))
    scores = []
    for hour in hours:
        score = risk_score(assess_risk(by_time.get(hour), load_lb).level)
        scores.append(UNKNOWN_SCORE if score is None else score)
    return tuple(scores)
