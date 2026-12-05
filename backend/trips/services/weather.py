"""Open-Meteo hourly forecasts: batched by location, cached 30 minutes (NF-8)."""

import logging
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import httpx
from django.core.cache import cache
from pydantic import BaseModel, ValidationError

from trips.domain.types import Coord, HourlyForecast, Weather
from trips.domain.units import weather_from_metric
from trips.services.exceptions import UpstreamError
from trips.services.http import get_json

logger = logging.getLogger(__name__)

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
SERVICE = "weather"
# Rain is rain + showers (docs/plan.md). Wind is sustained 10 m wind; gusts are display only.
HOURLY_VARIABLES = ("wind_speed_10m", "wind_gusts_10m", "rain", "showers", "snowfall")
FORECAST_DAYS = 10  # departure up to 7 days ahead plus the longest trips
LOCATIONS_PER_REQUEST = 100  # keeps the URL around 2 KB
CACHE_TTL_S = 30 * 60
COORD_DECIMALS = 2  # ~1 km; nearby checkpoints share one forecast and one cache entry


class _Hourly(BaseModel):
    time: list[int]
    wind_speed_10m: list[float | None]
    wind_gusts_10m: list[float | None]
    rain: list[float | None]
    showers: list[float | None]
    snowfall: list[float | None]


class _Location(BaseModel):
    hourly: _Hourly


@dataclass(frozen=True)
class ForecastBatch:
    forecasts: dict[Coord, HourlyForecast]  # keyed by forecast_key(coord)
    requests: int
    locations_fetched: int
    cache_hits: int

    @property
    def call_weight(self) -> float:
        """Open-Meteo quota used, counted conservatively as one call per location fetched.

        Their pricing page counts more than 10 variables or 2 weeks per location as extra
        fractional calls; we stay under both, and it does not say how multi-location
        requests count, so each location is assumed to cost a full call.
        """
        per_location = max(len(HOURLY_VARIABLES) / 10, 1) * max(FORECAST_DAYS / 14, 1)
        return self.locations_fetched * per_location


def forecast_key(coord: Coord) -> Coord:
    return (round(coord[0], COORD_DECIMALS), round(coord[1], COORD_DECIMALS))


def _cache_key(key: Coord) -> str:
    return f"weather:v1:{key[1]:.{COORD_DECIMALS}f},{key[0]:.{COORD_DECIMALS}f}"


def fetch_forecasts(client: httpx.Client, coords: Iterable[Coord]) -> ForecastBatch:
    """Hourly forecasts for every distinct rounded coordinate, from cache when fresh."""
    keys = list(dict.fromkeys(forecast_key(coord) for coord in coords))
    cached: dict[str, dict[str, Any]] = cache.get_many([_cache_key(k) for k in keys])
    raw = {k: cached[_cache_key(k)] for k in keys if _cache_key(k) in cached}
    missing = [k for k in keys if k not in raw]

    chunks = [
        missing[i : i + LOCATIONS_PER_REQUEST]
        for i in range(0, len(missing), LOCATIONS_PER_REQUEST)
    ]
    for chunk in chunks:
        fetched = _request_hourly(client, chunk)
        raw.update(fetched)
        cache.set_many({_cache_key(k): v for k, v in fetched.items()}, timeout=CACHE_TTL_S)

    return ForecastBatch(
        forecasts={k: _parse_hourly(raw[k]) for k in keys},
        requests=len(chunks),
        locations_fetched=len(missing),
        cache_hits=len(keys) - len(missing),
    )


def _request_hourly(client: httpx.Client, keys: list[Coord]) -> dict[Coord, dict[str, Any]]:
    params = {
        "latitude": ",".join(f"{lat:.{COORD_DECIMALS}f}" for _, lat in keys),
        "longitude": ",".join(f"{lon:.{COORD_DECIMALS}f}" for lon, _ in keys),
        "hourly": ",".join(HOURLY_VARIABLES),
        "timezone": "GMT",
        "timeformat": "unixtime",
        "forecast_days": FORECAST_DAYS,
    }
    body = get_json(client, FORECAST_URL, params, SERVICE)
    locations = body if isinstance(body, list) else [body]  # one location comes back bare
    try:
        parsed = [_Location.model_validate(location) for location in locations]
    except ValidationError:
        raise UpstreamError("The weather service returned an unexpected response.") from None
    if len(parsed) != len(keys):
        raise UpstreamError("The weather service returned the wrong number of locations.")
    return {key: location.hourly.model_dump() for key, location in zip(keys, parsed, strict=True)}


def _parse_hourly(raw: dict[str, Any]) -> HourlyForecast:
    hourly = _Hourly.model_validate(raw)
    times = tuple(datetime.fromtimestamp(t, tz=UTC) for t in hourly.time)
    return HourlyForecast(times=times, weather=tuple(_hour(hourly, i) for i in range(len(times))))


def _hour(hourly: _Hourly, i: int) -> Weather | None:
    wind, gust = hourly.wind_speed_10m[i], hourly.wind_gusts_10m[i]
    rain, showers, snow = hourly.rain[i], hourly.showers[i], hourly.snowfall[i]
    # Gusts are display only (RK-3): without one the hour still scores, with gust_mph null.
    if wind is None or rain is None or showers is None or snow is None:
        return None
    try:
        return weather_from_metric(wind, gust, rain, showers, snow)
    except ValueError:
        # A negative or non-finite value is unusable; score the hour Unknown (RK-4).
        logger.warning("Discarding forecast hour with invalid values at index %d", i)
        return None


def log_call_weight(batch: ForecastBatch) -> None:
    logger.info(
        "Open-Meteo: %d requests, %d locations fetched, %d from cache, call weight %.1f",
        batch.requests,
        batch.locations_fetched,
        batch.cache_hits,
        batch.call_weight,
    )
