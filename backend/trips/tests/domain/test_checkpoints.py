from datetime import UTC, datetime, timedelta

import pytest

from trips.domain.checkpoints import forecast_at, place_checkpoints
from trips.domain.geometry import haversine_m
from trips.domain.types import HourlyForecast, RoadRoute, Span, Weather
from trips.domain.units import METERS_PER_MILE

DEPARTURE = datetime(2026, 12, 6, 15, tzinfo=UTC)
CALM = Weather(wind_mph=5, gust_mph=8, rain_in_hr=0, snow_in_hr=0)


def straight_route(miles: float, spans: list[tuple[float, float]] | None = None) -> RoadRoute:
    """A due-north route with a point every mile. `spans` are (miles, hours) steps in order;
    default is one step at 50 mph. Road length equals the line's length.
    """
    lat_per_mile = METERS_PER_MILE / haversine_m((-105.0, 0.0), (-105.0, 1.0))
    count = round(miles)
    points = tuple((-105.0, 39.0 + i * lat_per_mile) for i in range(count + 1))
    steps = spans or [(miles, miles / 50)]
    span_objects, start = [], 0
    for step_miles, hours in steps:
        span_objects.append(Span(start, step_miles * METERS_PER_MILE, hours * 3600))
        start += round(step_miles)
    return RoadRoute(
        points=points,
        spans=tuple(span_objects),
        length_m=miles * METERS_PER_MILE,
        duration_s=round(sum(h for _, h in steps) * 3600),
    )


# --- CP-1, CP-2: positions ----------------------------------------------------------


@pytest.mark.parametrize(
    ("miles", "spacing", "expected"),
    [
        pytest.param(200, 50, [0, 50, 100, 150, 200], id="prd-200mi-at-50"),
        pytest.param(120, 50, [0, 50, 100, 120], id="destination-after-last-mark"),
        pytest.param(60, 25, [0, 25, 50, 60], id="25mi-spacing"),
        pytest.param(30, 10, [0, 10, 20, 30], id="10mi-spacing-exact"),
        pytest.param(8, 10, [0, 8], id="shorter-than-spacing"),
        pytest.param(100.5, 25, [0, 25, 50, 75, 100.5], id="mark-0.5mi-before-end-dropped"),
        pytest.param(100.06, 25, [0, 25, 50, 75, 100.06], id="mark-0.06mi-before-end-dropped"),
        pytest.param(101, 25, [0, 25, 50, 75, 101], id="mark-exactly-1mi-before-end-dropped"),
        pytest.param(101.1, 25, [0, 25, 50, 75, 100, 101.1], id="mark-1.1mi-before-end-kept"),
        pytest.param(0.8, 10, [0, 0.8], id="route-under-1mi-keeps-both-ends"),
    ],
)
def test_checkpoints_at_spacing_plus_origin_and_destination(
    miles: float, spacing: int, expected: list[float]
) -> None:
    positions = place_checkpoints(straight_route(miles), DEPARTURE, spacing)
    assert [p.mile for p in positions] == pytest.approx(expected)
    assert positions[0].coord == straight_route(miles).points[0]
    assert positions[-1].coord == straight_route(miles).points[-1]


def test_checkpoint_coords_follow_the_road() -> None:
    route = straight_route(100)
    positions = place_checkpoints(route, DEPARTURE, 25)
    for position in positions:
        along = haversine_m(route.points[0], position.coord) / METERS_PER_MILE
        assert along == pytest.approx(position.mile, abs=0.01)


# --- CP-3: ETAs ---------------------------------------------------------------------


def test_eta_interpolates_within_each_step_not_by_average_speed() -> None:
    # 100 mi at 25 mph (4 h), then 100 mi at 100 mph (1 h). Average speed would put
    # mile 100 at 2.5 h; per-step interpolation puts it at 4 h.
    route = straight_route(200, spans=[(100, 4), (100, 1)])
    positions = place_checkpoints(route, DEPARTURE, 50)
    hours = [(p.eta - DEPARTURE) / timedelta(hours=1) for p in positions]
    assert hours == pytest.approx([0, 2, 4, 4.5, 5])


def test_destination_eta_is_departure_plus_route_duration() -> None:
    route = straight_route(137, spans=[(37, 1), (100, 1.5)])
    positions = place_checkpoints(route, DEPARTURE, 25)
    assert positions[-1].eta == DEPARTURE + timedelta(seconds=route.duration_s)


def test_naive_departure_is_rejected() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        place_checkpoints(straight_route(10), datetime(2026, 12, 6, 15), 10)  # noqa: DTZ001


# --- CP-4: nearest forecast hour ----------------------------------------------------

HOURS = tuple(DEPARTURE + timedelta(hours=h) for h in range(4))
WINDY = Weather(wind_mph=40, gust_mph=50, rain_in_hr=0, snow_in_hr=0)


@pytest.mark.parametrize(
    ("minutes_after_departure", "expected_hour"),
    [
        pytest.param(0, 0, id="on-the-hour"),
        pytest.param(29, 0, id="29-min-rounds-down"),
        pytest.param(30, 1, id="tie-goes-to-later-hour"),
        pytest.param(31, 1, id="31-min-rounds-up"),
        pytest.param(150, 3, id="2h30-tie-later"),
        pytest.param(-30, 0, id="30-min-before-first-hour"),
        pytest.param(210, 3, id="30-min-after-last-hour"),
    ],
)
def test_forecast_hour_nearest_eta(minutes_after_departure: int, expected_hour: int) -> None:
    forecast = HourlyForecast(times=HOURS, weather=(CALM, WINDY, CALM, WINDY))
    found = forecast_at(forecast, DEPARTURE + timedelta(minutes=minutes_after_departure))
    assert found == (HOURS[expected_hour], forecast.weather[expected_hour])


@pytest.mark.parametrize(
    ("forecast", "minutes"),
    [
        pytest.param(None, 0, id="no-forecast-for-location"),
        pytest.param(HourlyForecast((), ()), 0, id="empty-series"),
        pytest.param(HourlyForecast(HOURS, (CALM,) * 4), -31, id="before-range"),
        pytest.param(HourlyForecast(HOURS, (CALM,) * 4), 211, id="after-range"),
        pytest.param(HourlyForecast(HOURS, (CALM, None, CALM, CALM)), 60, id="missing-values"),
    ],
)
def test_missing_forecast_is_none(forecast: HourlyForecast | None, minutes: int) -> None:
    assert forecast_at(forecast, DEPARTURE + timedelta(minutes=minutes)) is None
