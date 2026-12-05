"""GET /api/trips/heatmap/{id} after a real plan call, with external APIs from fixtures."""

import uuid
from datetime import UTC, datetime
from typing import Any

import pytest
from django.core.cache import cache
from django.test import Client

from trips.api import views
from trips.services import http
from trips.tests.fakes import FakeApis

pytestmark = pytest.mark.django_db

HOST = "api.open-meteo.com"
PLAN = {
    "origin": "Denver, CO",
    "destination": "Salt Lake City, UT",
    "departure": "2026-12-06T08:30:00-07:00",
    "load_lb": 42000,
}


@pytest.fixture
def apis(monkeypatch: pytest.MonkeyPatch) -> FakeApis:
    fake = FakeApis()
    monkeypatch.setattr(http, "new_client", fake.client)
    monkeypatch.setattr(views, "utc_now", lambda: datetime(2026, 12, 5, 12, tzinfo=UTC))
    cache.clear()
    return fake


def plan_heatmap_id(client: Client, body: dict[str, Any]) -> str:
    response = client.post("/api/trips/plan", body, content_type="application/json")
    assert response.status_code == 200
    heatmap_id: str = response.json()["heatmap_id"]
    return heatmap_id


def test_heatmap_returns_the_contract_shape(client: Client, apis: FakeApis) -> None:
    response = client.get(f"/api/trips/heatmap/{plan_heatmap_id(client, PLAN)}")
    assert response.status_code == 200
    body = response.json()

    assert set(body) == {"start", "hours", "cell_deg", "cells"}
    assert body["start"] == "2026-12-06T15:00:00Z"  # 08:30 -07:00, rounded down to the hour
    assert body["hours"] == 49
    assert body["cell_deg"] == 0.25
    assert 0 < len(body["cells"]) <= 300
    for cell in body["cells"]:
        assert set(cell) == {"coord", "risk"}
        lon, lat = cell["coord"]
        assert -113 < lon < -103 and 38 < lat < 42.5  # the Denver to Salt Lake City corridor
        assert len(cell["risk"]) == 49
        assert all(isinstance(r, int) and -1 <= r <= 4 for r in cell["risk"])


def test_second_get_makes_no_external_calls(client: Client, apis: FakeApis) -> None:
    url = f"/api/trips/heatmap/{plan_heatmap_id(client, PLAN)}"
    first = client.get(url).json()
    calls = len(apis.requests)
    assert client.get(url).json() == first
    assert len(apis.requests) == calls


def test_hours_without_a_forecast_are_minus_one(
    client: Client, apis: FakeApis, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The recording ends 2026-12-14 23:00 UTC, so from 2026-12-14 00:00 hours 24-48 are unknown.
    monkeypatch.setattr(views, "utc_now", lambda: datetime(2026, 12, 10, 12, tzinfo=UTC))
    late = {**PLAN, "departure": "2026-12-14T00:00:00Z"}
    body = client.get(f"/api/trips/heatmap/{plan_heatmap_id(client, late)}").json()
    for cell in body["cells"]:
        assert -1 not in cell["risk"][:24]
        assert cell["risk"][24:] == [-1] * 25


@pytest.mark.parametrize("heatmap_id", [str(uuid.uuid4()), "not-a-uuid"])
def test_unknown_heatmap_is_404_heatmap_not_found(
    client: Client, apis: FakeApis, heatmap_id: str
) -> None:
    response = client.get(f"/api/trips/heatmap/{heatmap_id}")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "heatmap_not_found"
    assert set(response.json()["error"]) == {"code", "message"}
    assert apis.requests == []


def test_heatmap_only_allows_get(client: Client, apis: FakeApis) -> None:
    response = client.post(f"/api/trips/heatmap/{uuid.uuid4()}")
    assert response.status_code == 405
    assert response.json()["error"]["code"] == "method_not_allowed"
