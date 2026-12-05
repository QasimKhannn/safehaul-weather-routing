"""Heatmap build against the recorded Open-Meteo response; never the live API."""

import copy
import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from django.core.cache import cache

from trips.domain.grid import corridor_grid
from trips.domain.risk import assess_risk, risk_score
from trips.domain.units import weather_from_metric
from trips.services import http
from trips.services.exceptions import HeatmapNotFoundError
from trips.services.heatmap import HOURS, UNKNOWN_SCORE, build_heatmap, get_heatmap
from trips.services.planner import heatmap_cache_key
from trips.tests.fakes import FakeApis, load_fixture

HOST = "api.open-meteo.com"
SERIES = load_fixture("open_meteo_3_locations")["body"][0]  # FakeApis serves it everywhere
ROUTE = [(-105.0, 39.75), (-106.0, 39.75)]
DEPARTURE = datetime(2026, 12, 5, 14, 40, tzinfo=UTC)  # hours 1-2 are Moderate in the recording
LOAD_LB = 42_000.0


@pytest.fixture
def apis(monkeypatch: pytest.MonkeyPatch) -> FakeApis:
    fake = FakeApis()
    monkeypatch.setattr(http, "new_client", fake.client)
    return fake


def serve_series(monkeypatch: pytest.MonkeyPatch, series: dict[str, Any]) -> None:
    """Every location answers with `series`, an edited copy of the recording."""

    def handler(request: httpx.Request) -> httpx.Response:
        count = len(request.url.params["latitude"].split(","))
        return httpx.Response(200, json=[series] * count if count > 1 else series)

    monkeypatch.setattr(
        http, "new_client", lambda: httpx.Client(transport=httpx.MockTransport(handler))
    )


def expected_score(series: dict[str, Any], moment: datetime, load_lb: float) -> int:
    """Score straight from the recorded metric values, to check the build end to end."""
    hourly = series["hourly"]
    i = hourly["time"].index(int(moment.timestamp()))
    weather = weather_from_metric(
        hourly["wind_speed_10m"][i],
        hourly["wind_gusts_10m"][i],
        hourly["rain"][i],
        hourly["showers"][i],
        hourly["snowfall"][i],
    )
    score = risk_score(assess_risk(weather, load_lb).level)
    assert score is not None
    return score


def store_inputs(departure: datetime = DEPARTURE) -> str:
    heatmap_id = str(uuid.uuid4())
    cache.set(
        heatmap_cache_key(heatmap_id),
        {"departure": departure.isoformat(), "load_lb": LOAD_LB, "routes": [ROUTE]},
        timeout=60,
    )
    return heatmap_id


def test_scores_every_cell_for_49_hours_from_the_departure_hour(apis: FakeApis) -> None:
    heatmap = build_heatmap([ROUTE], DEPARTURE, LOAD_LB)

    assert heatmap.start == datetime(2026, 12, 5, 14, tzinfo=UTC)
    assert heatmap.cell_deg == 0.25
    assert [cell.coord for cell in heatmap.cells] == list(corridor_grid([ROUTE]).centres)
    expected = [
        expected_score(SERIES, heatmap.start + timedelta(hours=h), LOAD_LB) for h in range(HOURS)
    ]
    assert len(set(expected)) > 1  # the recording varies, so a constant result would fail
    for cell in heatmap.cells:
        assert list(cell.risk) == expected


def test_departure_with_an_offset_starts_at_its_utc_hour(apis: FakeApis) -> None:
    denver = datetime.fromisoformat("2026-12-06T08:59:00-07:00")
    assert build_heatmap([ROUTE], denver, LOAD_LB).start == datetime(2026, 12, 6, 15, tzinfo=UTC)


def test_hours_past_the_forecast_are_unknown(apis: FakeApis) -> None:
    last = datetime.fromtimestamp(SERIES["hourly"]["time"][-1], tz=UTC)  # 2026-12-14 23:00
    heatmap = build_heatmap([ROUTE], last - timedelta(hours=10), LOAD_LB)
    risk = heatmap.cells[0].risk
    assert len(risk) == HOURS
    assert UNKNOWN_SCORE not in risk[:11]
    assert set(risk[11:]) == {UNKNOWN_SCORE}


def test_a_missing_hour_is_unknown(monkeypatch: pytest.MonkeyPatch) -> None:
    series = copy.deepcopy(SERIES)
    hour = DEPARTURE.replace(minute=0) + timedelta(hours=5)
    series["hourly"]["rain"][series["hourly"]["time"].index(int(hour.timestamp()))] = None
    serve_series(monkeypatch, series)

    risk = build_heatmap([ROUTE], DEPARTURE, LOAD_LB).cells[0].risk
    assert risk[5] == UNKNOWN_SCORE
    assert risk[4] != UNKNOWN_SCORE and risk[6] != UNKNOWN_SCORE


@pytest.mark.parametrize(("load_lb", "score"), [(20_000, 2), (42_000, 3)])
def test_scores_use_the_requests_load(
    monkeypatch: pytest.MonkeyPatch, load_lb: float, score: int
) -> None:
    # 64.4 km/h = 40 mph: High wind, raised to Severe above 40,000 lb (RK load rules).
    series = copy.deepcopy(SERIES)
    hour = DEPARTURE.replace(minute=0)
    i = series["hourly"]["time"].index(int(hour.timestamp()))
    series["hourly"]["wind_speed_10m"][i] = 64.4
    serve_series(monkeypatch, series)
    assert build_heatmap([ROUTE], DEPARTURE, load_lb).cells[0].risk[0] == score


def test_open_meteo_calls_are_batched_and_logged(
    apis: FakeApis, caplog: pytest.LogCaptureFixture
) -> None:
    long_route = [(-120.0, 39.0), (-104.0, 39.0)]  # over 100 cells: more than one request
    cells = len(corridor_grid([long_route]).centres)
    assert 100 < cells <= 300
    with caplog.at_level(logging.INFO):
        build_heatmap([long_route], DEPARTURE, LOAD_LB)
    assert len(apis.requests_to(HOST)) == -(-cells // 100)
    assert f"{cells} locations fetched" in caplog.text
    assert f"call weight {cells:.1f}" in caplog.text


def test_second_get_is_served_from_the_cache(apis: FakeApis) -> None:
    heatmap_id = store_inputs()
    first = get_heatmap(heatmap_id)
    calls = len(apis.requests)
    assert calls > 0
    assert get_heatmap(heatmap_id) == first
    assert len(apis.requests) == calls


def test_grid_is_not_served_after_the_inputs_expire(apis: FakeApis) -> None:
    heatmap_id = store_inputs()
    get_heatmap(heatmap_id)
    cache.delete(heatmap_cache_key(heatmap_id))
    with pytest.raises(HeatmapNotFoundError):
        get_heatmap(heatmap_id)


@pytest.mark.parametrize("heatmap_id", [str(uuid.uuid4()), "not-a-uuid"])
def test_unknown_ids_are_not_found(apis: FakeApis, heatmap_id: str) -> None:
    with pytest.raises(HeatmapNotFoundError):
        get_heatmap(heatmap_id)
    assert apis.requests == []
