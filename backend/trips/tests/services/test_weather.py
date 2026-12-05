from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest

from trips.domain.checkpoints import forecast_at
from trips.domain.risk import assess_risk
from trips.domain.types import Coord, RiskLevel, Weather
from trips.services import weather
from trips.services.exceptions import UpstreamError
from trips.services.weather import ForecastWindow, fetch_forecasts, forecast_key
from trips.tests.fakes import FakeApis, load_fixture, windowed

HOST = "api.open-meteo.com"
# Recorded with the exact request the service sends for a window inside Dec 6-7 UTC.
RECORDED = load_fixture("open_meteo_3_locations_2026-12-06_to_07")
COORDS: list[Coord] = [(-104.99, 39.74), (-108.64, 39.46), (-111.89, 40.76)]
DEC_6 = datetime(2026, 12, 6, tzinfo=UTC)


def window(coord: Coord, start: datetime, hours: float) -> ForecastWindow:
    return ForecastWindow(coord, start, start + timedelta(hours=hours))


def recorded_client(
    body: list[dict[str, Any]] | None = None,
) -> tuple[httpx.Client, list[httpx.Request]]:
    """Serves the recording, cut to each request's locations and start_hour..end_hour."""
    locations = body or RECORDED["body"]
    by_latitude = dict(zip(RECORDED["params"]["latitude"].split(","), locations, strict=True))
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        params = request.url.params
        answer = [
            windowed(by_latitude[lat], params["start_hour"], params["end_hour"])
            for lat in params["latitude"].split(",")
        ]
        return httpx.Response(200, json=answer if len(answer) > 1 else answer[0])

    return httpx.Client(transport=httpx.MockTransport(handler)), seen


def test_window_crossing_midnight_fetches_both_whole_utc_days_in_one_request() -> None:
    client, seen = recorded_client()
    late_evening = DEC_6 + timedelta(hours=22, minutes=30)
    batch = fetch_forecasts(client, [window(c, late_evening, 3) for c in COORDS])

    assert len(seen) == 1
    assert dict(seen[0].url.params) == RECORDED["params"]  # the recorded request shape
    assert batch.requests == 1
    assert batch.locations_fetched == 3
    assert batch.days_fetched == 6
    assert batch.days_from_cache == 0

    forecast = batch.forecasts[COORDS[1]]
    assert forecast.times[0] == DEC_6
    assert forecast.times[-1] == DEC_6 + timedelta(hours=47)
    assert len(forecast.times) == 48


@pytest.mark.parametrize("hour", [5, 23, 24, 47])  # either side of midnight UTC
def test_hours_convert_units_and_sum_rain_and_showers(hour: int) -> None:
    client, _ = recorded_client()
    batch = fetch_forecasts(client, [window(c, DEC_6, 47) for c in COORDS])
    hourly = RECORDED["body"][1]["hourly"]
    forecast = batch.forecasts[COORDS[1]]
    assert forecast.times[hour] == datetime.fromtimestamp(hourly["time"][hour], tz=UTC)
    assert forecast.weather[hour] == Weather(
        wind_mph=round(hourly["wind_speed_10m"][hour] / 1.609344, 1),
        gust_mph=round(hourly["wind_gusts_10m"][hour] / 1.609344, 1),
        rain_in_hr=round((hourly["rain"][hour] + hourly["showers"][hour]) / 25.4, 2),
        snow_in_hr=round(hourly["snowfall"][hour] / 2.54, 2),
    )


def test_only_the_needed_days_are_requested() -> None:
    client, seen = recorded_client()
    batch = fetch_forecasts(client, [window(COORDS[0], DEC_6 + timedelta(hours=10), 2)])
    assert seen[0].url.params["start_hour"] == "2026-12-06T00:00"
    assert seen[0].url.params["end_hour"] == "2026-12-06T23:00"
    assert len(batch.forecasts[COORDS[0]].times) == 24


def test_second_fetch_within_ttl_uses_the_cache() -> None:
    client, seen = recorded_client()
    windows = [window(c, DEC_6 + timedelta(hours=22), 4) for c in COORDS]
    first = fetch_forecasts(client, windows)
    again = fetch_forecasts(client, [window((-104.991, 39.7401), DEC_6, 1), *windows])
    assert len(seen) == 1
    assert again.requests == 0
    assert again.locations_fetched == 0
    assert again.days_from_cache == 6
    assert again.call_weight == 0
    assert again.forecasts == first.forecasts


def test_partial_cache_hit_requests_only_the_missing_days() -> None:
    client, seen = recorded_client()
    dec_6_only = fetch_forecasts(client, [window(COORDS[0], DEC_6 + timedelta(hours=9), 1)])

    # Now the same place over midnight, plus a place with nothing cached.
    batch = fetch_forecasts(
        client,
        [
            window(COORDS[0], DEC_6 + timedelta(hours=22), 4),
            window(COORDS[1], DEC_6 + timedelta(hours=22), 4),
        ],
    )

    requested = sorted(
        (r.url.params["latitude"], r.url.params["start_hour"], r.url.params["end_hour"])
        for r in seen[1:]
    )
    assert requested == [
        ("39.46", "2026-12-06T00:00", "2026-12-07T23:00"),  # nothing cached: both days
        ("39.74", "2026-12-07T00:00", "2026-12-07T23:00"),  # Dec 6 came from the cache
    ]
    assert batch.days_from_cache == 1
    assert batch.days_fetched == 3
    cached_then_fetched = batch.forecasts[COORDS[0]]
    assert len(cached_then_fetched.times) == 48
    assert cached_then_fetched.weather[:24] == dec_6_only.forecasts[COORDS[0]].weather
    assert all(w is not None for w in cached_then_fetched.weather)


def test_an_hour_missing_from_the_response_is_scored_unknown() -> None:
    body = [dict(location) for location in RECORDED["body"]]
    hourly = dict(body[0]["hourly"])
    body[0] = {**body[0], "hourly": {name: v[:23] + v[24:] for name, v in hourly.items()}}
    client, _ = recorded_client(body)

    forecast = fetch_forecasts(client, [window(COORDS[0], DEC_6 + timedelta(hours=22), 4)])
    hours = forecast.forecasts[COORDS[0]]
    eleven_pm = DEC_6 + timedelta(hours=23)

    assert hours.weather[23] is None  # the slot stays, empty
    assert hours.weather[22] is not None and hours.weather[24] is not None
    assert forecast_at(hours, eleven_pm) is None
    assert assess_risk(None, 42_000).level is RiskLevel.UNKNOWN


def test_null_values_make_that_hour_missing() -> None:
    body = [dict(location) for location in RECORDED["body"]]
    snowfall = list(body[0]["hourly"]["snowfall"])
    snowfall[3] = None
    body[0] = {**body[0], "hourly": {**body[0]["hourly"], "snowfall": snowfall}}
    client, _ = recorded_client(body)
    forecast = fetch_forecasts(client, [window(COORDS[0], DEC_6, 5)]).forecasts[COORDS[0]]
    assert forecast.weather[3] is None
    assert forecast.weather[4] is not None


def test_missing_gust_keeps_the_hour_with_gust_null() -> None:
    # RK-3: gusts are display only, so a missing gust must not make the checkpoint Unknown.
    body = [dict(location) for location in RECORDED["body"]]
    gusts = list(body[0]["hourly"]["wind_gusts_10m"])
    gusts[3] = None
    body[0] = {**body[0], "hourly": {**body[0]["hourly"], "wind_gusts_10m": gusts}}
    client, _ = recorded_client(body)
    hour = fetch_forecasts(client, [window(COORDS[0], DEC_6, 5)]).forecasts[COORDS[0]].weather[3]
    assert hour is not None
    assert hour.gust_mph is None
    assert hour.wind_mph >= 0


def test_nearby_checkpoints_share_one_location() -> None:
    client, _ = recorded_client()
    nearby = [(-104.9901, 39.7402), (-104.9904, 39.7398)]
    batch = fetch_forecasts(client, [window(c, DEC_6, 1) for c in [*nearby, *COORDS]])
    assert batch.locations_fetched == 3
    assert forecast_key(nearby[0]) == (-104.99, 39.74)


def test_locations_are_chunked(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(weather, "LOCATIONS_PER_REQUEST", 2)
    apis = FakeApis()
    batch = fetch_forecasts(apis.client(), [window(c, DEC_6, 1) for c in COORDS])
    assert [r.url.params["latitude"] for r in apis.requests_to(HOST)] == [
        "39.74,39.46",
        "40.76",  # a single location comes back as a bare object, not a list
    ]
    assert batch.requests == 2
    assert set(batch.forecasts) == set(COORDS)


@pytest.mark.parametrize(
    ("days", "weight"),
    [
        pytest.param(1, 3.0, id="one-day"),
        pytest.param(3, 3.0, id="heatmap-three-days"),
        pytest.param(15, 3 * 15 / 14, id="over-two-weeks-counts-extra"),
    ],
)
def test_call_weight_is_one_per_location_up_to_two_weeks(days: int, weight: float) -> None:
    batch = fetch_forecasts(FakeApis().client(), [window(c, DEC_6, days * 24 - 1) for c in COORDS])
    assert batch.call_weight == pytest.approx(weight)


def test_wrong_location_count_is_an_upstream_error() -> None:
    client = httpx.Client(
        transport=httpx.MockTransport(lambda r: httpx.Response(200, json=RECORDED["body"][:2]))
    )
    with pytest.raises(UpstreamError, match="wrong number"):
        fetch_forecasts(client, [window(c, DEC_6, 1) for c in COORDS])


@pytest.mark.parametrize("failure", [500, 429, httpx.ReadTimeout])
def test_failures_raise_upstream_error(failure: int | type[httpx.RequestError]) -> None:
    with pytest.raises(UpstreamError):
        fetch_forecasts(
            FakeApis(fail={HOST: failure}).client(), [window(c, DEC_6, 1) for c in COORDS]
        )
