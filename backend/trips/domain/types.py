"""Value types shared by the domain modules. Pure data: no Django, no I/O."""

import math
from dataclasses import dataclass, fields
from datetime import datetime
from enum import StrEnum

type Coord = tuple[float, float]  # (lon, lat), GeoJSON order, like the API contract


class RiskLevel(StrEnum):
    LOW = "low"
    MODERATE = "moderate"
    HIGH = "high"
    SEVERE = "severe"
    NO_TRAVEL = "no_travel"
    UNKNOWN = "unknown"


class Cause(StrEnum):
    WIND = "wind"
    RAIN = "rain"
    SNOW = "snow"
    WIND_LOAD = "wind_load"  # a load rule raised the wind level


@dataclass(frozen=True)
class Weather:
    """One forecast hour at one point, in mph and in/hr."""

    wind_mph: float
    gust_mph: float | None  # display only (RK-3), so a missing gust is not a missing forecast
    rain_in_hr: float
    snow_in_hr: float

    def __post_init__(self) -> None:
        # A NaN or negative value would silently fall into some band and be scored as real.
        for field in fields(self):
            value = getattr(self, field.name)
            if value is None and field.name == "gust_mph":
                continue
            if not math.isfinite(value) or value < 0:
                raise ValueError(f"{field.name} must be a finite, non-negative number: {value!r}")


@dataclass(frozen=True)
class Risk:
    level: RiskLevel
    causes: tuple[Cause, ...]  # every factor at the final level; empty for low and unknown


@dataclass(frozen=True)
class Span:
    """One routing step: polyline points from `start_index` to the next span's start."""

    start_index: int
    length_m: float
    duration_s: float


@dataclass(frozen=True)
class RoadRoute:
    """One route from the routing API, before checkpoints and weather."""

    points: tuple[Coord, ...]  # full decoded polyline
    spans: tuple[Span, ...]
    length_m: float
    duration_s: int


@dataclass(frozen=True)
class CheckpointPosition:
    mile: float  # distance along the road from the origin
    coord: Coord
    eta: datetime  # UTC


@dataclass(frozen=True)
class HourlyForecast:
    """One location's forecast. `weather[i]` is None when any value for `times[i]` is missing."""

    times: tuple[datetime, ...]  # UTC, ascending, on the hour
    weather: tuple[Weather | None, ...]


@dataclass(frozen=True)
class Checkpoint:
    mile: float  # distance along the route from the origin
    coord: Coord
    eta: datetime  # UTC
    forecast_time: datetime | None  # forecast hour nearest eta; None when missing (RK-4)
    weather: Weather | None
    risk: Risk


@dataclass(frozen=True)
class RouteToRank:
    distance_mi: float
    duration_s: int
    checkpoints: tuple[Checkpoint, ...]  # origin first (mile 0), destination last


@dataclass(frozen=True)
class RouteSummary:
    """RC-2 values. Miles rounded to 0.1, avg_risk to 0.01, so ranking uses what is shown."""

    no_travel_mi: float
    severe_mi: float
    high_mi: float
    unknown_mi: float  # not in the API response; ranks incomplete routes (RC-4 step 2)
    avg_risk: float | None  # None when every checkpoint is unknown
    # Flags come from checkpoint levels, never rounded miles (RC-6): a No Travel checkpoint
    # covering 0.03 mi rounds to 0.0 mi but still counts.
    has_no_travel: bool  # not in the API response; RC-4 step 1 and RC-5
    incomplete: bool  # any unknown checkpoint
    worst_checkpoint_index: int | None  # None when every checkpoint is unknown


@dataclass(frozen=True)
class RankedRoute:
    id: str  # "A", "B", "C" in rank order
    rank: int  # 1 = best
    input_index: int  # position in the list passed to rank_routes
    duration_s: int
    summary: RouteSummary


@dataclass(frozen=True)
class Recommendation:
    route_id: str | None  # None when do_not_travel
    do_not_travel: bool
    reason: str


@dataclass(frozen=True)
class Ranking:
    routes: tuple[RankedRoute, ...]  # sorted by rank
    recommendation: Recommendation
    warnings: tuple[str, ...]  # ranking-level warnings for the response's `warnings` list
