from datetime import UTC, datetime

import httpx
import pytest

from trips.domain.types import Weather
from trips.services import weather
from trips.services.exceptions import UpstreamError
from trips.services.weather import fetch_forecasts, forecast_key
from trips.tests.fakes import FakeApis, load_fixture

HOST = "api.open-meteo.com"
RECORDED = load_fixture("open_meteo_3_locations")
COORDS = [(-104.99, 39.74), (-108.64, 39.46), (-111.89, 40.76)]


def recorded_client() -> tuple[httpx.Client, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=RECORDED["body"])

    return httpx.Client(transport=httpx.MockTransport(handler)), seen


def test_batched_fetch_converts_units_and_sums_rain_and_showers() -> None:
    client, seen = recorded_client()
    batch = fetch_forecasts(client, COORDS)

    assert len(seen) == 1
    assert seen[0].url.params["latitude"] == "39.74,39.46,40.76"
    assert seen[0].url.params["hourly"] == "wind_speed_10m,wind_gusts_10m,rain,showers,snowfall"
    assert batch.requests == 1 and batch.locations_fetched == 3 and batch.cache_hits == 0

    hourly = RECORDED["body"][1]["hourly"]
    forecast = batch.forecasts[COORDS[1]]
    assert len(forecast.times) == 240
    assert forecast.times[0] == datetime.fromtimestamp(hourly["time"][0], tz=UTC)
    assert forecast.weather[5] == Weather(
        wind_mph=round(hourly["wind_speed_10m"][5] / 1.609344, 1),
        gust_mph=round(hourly["wind_gusts_10m"][5] / 1.609344, 1),
        rain_in_hr=round((hourly["rain"][5] + hourly["showers"][5]) / 25.4, 2),
        snow_in_hr=round(hourly["snowfall"][5] / 2.54, 2),
    )


def test_second_fetch_within_ttl_uses_the_cache() -> None:
    client, seen = recorded_client()
    fetch_forecasts(client, COORDS)
    again = fetch_forecasts(client, [(-104.991, 39.7401), *COORDS])  # rounds to a cached key
    assert len(seen) == 1
    assert again.requests == 0 and again.cache_hits == 3 and again.locations_fetched == 0
    assert again.call_weight == 0


def test_nearby_checkpoints_share_one_location() -> None:
    client, _ = recorded_client()
    batch = fetch_forecasts(client, [(-104.9901, 39.7402), (-104.9904, 39.7398), *COORDS])
    assert batch.locations_fetched == 3
    assert forecast_key((-104.9901, 39.7402)) == (-104.99, 39.74)


def test_locations_are_chunked(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(weather, "LOCATIONS_PER_REQUEST", 2)
    apis = FakeApis()
    batch = fetch_forecasts(apis.client(), COORDS)
    assert [r.url.params["latitude"] for r in apis.requests_to(HOST)] == [
        "39.74,39.46",
        "40.76",  # a single location comes back as a bare object, not a list
    ]
    assert batch.requests == 2
    assert set(batch.forecasts) == set(COORDS)


def test_call_weight_is_one_per_location_fetched() -> None:
    client, _ = recorded_client()
    assert fetch_forecasts(client, COORDS).call_weight == 3


def test_null_values_make_that_hour_missing() -> None:
    body = load_fixture("open_meteo_3_locations")["body"][:1]
    body[0]["hourly"]["snowfall"][3] = None
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=body)))
    forecast = fetch_forecasts(client, COORDS[:1]).forecasts[COORDS[0]]
    assert forecast.weather[3] is None
    assert forecast.weather[4] is not None


def test_missing_gust_keeps_the_hour_with_gust_null() -> None:
    # RK-3: gusts are display only, so a missing gust must not make the checkpoint Unknown.
    body = load_fixture("open_meteo_3_locations")["body"][:1]
    body[0]["hourly"]["wind_gusts_10m"][3] = None
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=body)))
    forecast = fetch_forecasts(client, COORDS[:1]).forecasts[COORDS[0]]
    hour = forecast.weather[3]
    assert hour is not None
    assert hour.gust_mph is None
    assert hour.wind_mph >= 0


def test_wrong_location_count_is_an_upstream_error() -> None:
    client = httpx.Client(
        transport=httpx.MockTransport(lambda r: httpx.Response(200, json=RECORDED["body"][:2]))
    )
    with pytest.raises(UpstreamError, match="wrong number"):
        fetch_forecasts(client, COORDS)


@pytest.mark.parametrize("failure", [500, 429, httpx.ReadTimeout])
def test_failures_raise_upstream_error(failure: int | type[httpx.RequestError]) -> None:
    with pytest.raises(UpstreamError):
        fetch_forecasts(FakeApis(fail={HOST: failure}).client(), COORDS)
