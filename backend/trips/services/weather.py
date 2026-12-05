"""Open-Meteo hourly forecasts: only the UTC days a call needs, batched, cached per day (NF-8)."""

import logging
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta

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
HOURS_PER_DAY = 24
LOCATIONS_PER_REQUEST = 100  # keeps the URL around 2 KB
CACHE_TTL_S = 30 * 60
COORD_DECIMALS = 2  # ~1 km; nearby checkpoints share one forecast and one cache entry
# Open-Meteo counts a location as more than one call above 10 variables or 14 days.
FREE_VARIABLES, FREE_DAYS = 10, 14

type DayValues = dict[str, list[float | None]]  # HOURLY_VARIABLES -> 24 values, hour 0-23 UTC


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
class ForecastWindow:
    """Forecast hours needed at one place, from `start` to `end` inclusive (aware datetimes)."""

    coord: Coord
    start: datetime
    end: datetime


@dataclass(frozen=True)
class ForecastBatch:
    forecasts: dict[Coord, HourlyForecast]  # keyed by forecast_key(coord); the needed days only
    requests: int
    locations_fetched: int  # one per location per request
    days_fetched: int
    days_from_cache: int
    call_weight: float


def forecast_key(coord: Coord) -> Coord:
    return (round(coord[0], COORD_DECIMALS), round(coord[1], COORD_DECIMALS))


def _cache_key(key: Coord, day: date) -> str:
    return f"weather:v2:{key[1]:.{COORD_DECIMALS}f},{key[0]:.{COORD_DECIMALS}f}:{day.isoformat()}"


def _utc_days(start: datetime, end: datetime) -> list[date]:
    first, last = start.astimezone(UTC).date(), end.astimezone(UTC).date()
    return [first + timedelta(days=n) for n in range((last - first).days + 1)]


def _runs(days: list[date]) -> list[tuple[date, date]]:
    """Sorted days grouped into (first, last) runs of consecutive days."""
    runs: list[tuple[date, date]] = []
    for day in days:
        if runs and day - runs[-1][1] == timedelta(days=1):
            runs[-1] = (runs[-1][0], day)
        else:
            runs.append((day, day))
    return runs


def fetch_forecasts(client: httpx.Client, windows: Iterable[ForecastWindow]) -> ForecastBatch:
    """Hourly forecasts covering every window, by rounded coordinate.

    The cache holds one entry per rounded coordinate per UTC day, so a plan and a heatmap
    that need the same place and day share it. Only missing days are requested: locations
    missing the same run of days go in one request, up to 100 locations each.
    """
    needed: dict[Coord, set[date]] = defaultdict(set)
    for window in windows:
        needed[forecast_key(window.coord)].update(_utc_days(window.start, window.end))

    wanted = [(key, day) for key, days in needed.items() for day in sorted(days)]
    cached: dict[str, DayValues] = cache.get_many([_cache_key(k, d) for k, d in wanted])
    values = {(k, d): cached[_cache_key(k, d)] for k, d in wanted if _cache_key(k, d) in cached}

    by_run: dict[tuple[date, date], list[Coord]] = defaultdict(list)
    for key, days in needed.items():
        for run in _runs([day for day in sorted(days) if (key, day) not in values]):
            by_run[run].append(key)

    requests = locations_fetched = days_fetched = 0
    call_weight = 0.0
    for (first, last), keys in by_run.items():
        run_days = (last - first).days + 1
        for i in range(0, len(keys), LOCATIONS_PER_REQUEST):
            chunk = keys[i : i + LOCATIONS_PER_REQUEST]
            fetched = _request_days(client, chunk, first, last)
            cache.set_many(
                {_cache_key(k, d): day_values for (k, d), day_values in fetched.items()},
                timeout=CACHE_TTL_S,
            )
            values.update(fetched)
            requests += 1
            locations_fetched += len(chunk)
            days_fetched += len(chunk) * run_days
            call_weight += len(chunk) * _location_weight(run_days)

    return ForecastBatch(
        forecasts={key: _forecast(key, sorted(days), values) for key, days in needed.items()},
        requests=requests,
        locations_fetched=locations_fetched,
        days_fetched=days_fetched,
        days_from_cache=len(cached),
        call_weight=call_weight,
    )


def _location_weight(days: int) -> float:
    """Open-Meteo's fractional call count for one location, counted conservatively.

    Their pricing page counts over 10 variables or over 2 weeks as extra fractional calls.
    It does not say how multi-location requests count, so each location costs at least one.
    """
    return max(len(HOURLY_VARIABLES) / FREE_VARIABLES, 1) * max(days / FREE_DAYS, 1)


def _request_days(
    client: httpx.Client, keys: list[Coord], first: date, last: date
) -> dict[tuple[Coord, date], DayValues]:
    """Whole UTC days `first`..`last` for each location, split into per-day values."""
    params = {
        "latitude": ",".join(f"{lat:.{COORD_DECIMALS}f}" for _, lat in keys),
        "longitude": ",".join(f"{lon:.{COORD_DECIMALS}f}" for lon, _ in keys),
        "hourly": ",".join(HOURLY_VARIABLES),
        "timezone": "GMT",  # start_hour and end_hour are read in this zone
        "timeformat": "unixtime",
        "start_hour": f"{first.isoformat()}T00:00",
        "end_hour": f"{last.isoformat()}T23:00",  # inclusive
    }
    body = get_json(client, FORECAST_URL, params, SERVICE)
    locations = body if isinstance(body, list) else [body]  # one location comes back bare
    try:
        parsed = [_Location.model_validate(location) for location in locations]
    except ValidationError:
        raise UpstreamError("The weather service returned an unexpected response.") from None
    if len(parsed) != len(keys):
        raise UpstreamError("The weather service returned the wrong number of locations.")

    days = [first + timedelta(days=n) for n in range((last - first).days + 1)]
    result: dict[tuple[Coord, date], DayValues] = {}
    for key, location in zip(keys, parsed, strict=True):
        for day, day_values in _split_days(location.hourly, days).items():
            result[(key, day)] = day_values
    return result


def _split_days(hourly: _Hourly, days: list[date]) -> dict[date, DayValues]:
    """Place each returned hour in its day's slot. An hour not returned stays None (RK-4)."""
    split: dict[date, DayValues] = {
        day: {name: [None] * HOURS_PER_DAY for name in HOURLY_VARIABLES} for day in days
    }
    for i, timestamp in enumerate(hourly.time):
        moment = datetime.fromtimestamp(timestamp, tz=UTC)
        slots = split.get(moment.date())
        if slots is None or moment.minute or moment.second:
            continue  # outside the requested days or off the hour: not a usable hour
        for name in HOURLY_VARIABLES:
            values: list[float | None] = getattr(hourly, name)
            slots[name][moment.hour] = values[i]
    return split


def _forecast(
    key: Coord, days: list[date], values: dict[tuple[Coord, date], DayValues]
) -> HourlyForecast:
    times: list[datetime] = []
    weather: list[Weather | None] = []
    for day in days:
        midnight = datetime.combine(day, time(), tzinfo=UTC)
        day_values = values[(key, day)]
        for hour in range(HOURS_PER_DAY):
            times.append(midnight + timedelta(hours=hour))
            weather.append(_hour(day_values, hour))
    return HourlyForecast(times=tuple(times), weather=tuple(weather))


def _hour(day_values: DayValues, hour: int) -> Weather | None:
    wind, gust, rain, showers, snow = (day_values[name][hour] for name in HOURLY_VARIABLES)
    # Gusts are display only (RK-3): without one the hour still scores, with gust_mph null.
    if wind is None or rain is None or showers is None or snow is None:
        return None
    try:
        return weather_from_metric(wind, gust, rain, showers, snow)
    except ValueError:
        # A negative or non-finite value is unusable; score the hour Unknown (RK-4).
        logger.warning("Discarding forecast hour with invalid values at hour %d", hour)
        return None


def log_call_weight(batch: ForecastBatch) -> None:
    logger.info(
        "Open-Meteo: %d requests, %d locations fetched (%d location-days), "
        "%d location-days from cache, call weight %.1f",
        batch.requests,
        batch.locations_fetched,
        batch.days_fetched,
        batch.days_from_cache,
        batch.call_weight,
    )
