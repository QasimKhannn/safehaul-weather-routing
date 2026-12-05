"""POST /api/trips/plan end to end, with every external API served from recorded fixtures."""

from datetime import UTC, datetime
from typing import Any

import httpx
import pytest
from django.core.cache import cache
from django.test import Client

from trips.api import views
from trips.services import http, planner
from trips.tests.fakes import FakeApis

pytestmark = pytest.mark.django_db

NOW = datetime(2026, 12, 5, 12, tzinfo=UTC)
VALID = {
    "origin": "Denver, CO",
    "destination": "Salt Lake City, UT",
    "departure": "2026-12-06T08:00:00-07:00",
    "load_lb": 42000,
    "spacing_mi": 25,
}


@pytest.fixture
def apis(monkeypatch: pytest.MonkeyPatch) -> FakeApis:
    fake = FakeApis()
    monkeypatch.setattr(http, "new_client", fake.client)
    monkeypatch.setattr(views, "utc_now", lambda: NOW)
    cache.clear()
    return fake


def post(client: Client, body: Any) -> Any:
    return client.post("/api/trips/plan", body, content_type="application/json")


def test_plan_returns_the_contract_shape(client: Client, apis: FakeApis) -> None:
    response = post(client, VALID)
    assert response.status_code == 200
    body = response.json()

    assert set(body) == {"query", "recommendation", "routes", "warnings", "heatmap_id"}
    assert body["query"] == {
        "origin": {"label": "Denver, CO, United States", "coord": [-104.99202, 39.74001]},
        "destination": {
            "label": "Salt Lake City, UT, United States",
            "coord": [-111.88822, 40.76031],
        },
        "departure": "2026-12-06T15:00:00Z",
        "load_lb": 42000,
        "spacing_mi": 25,
    }
    assert set(body["recommendation"]) == {"route_id", "do_not_travel", "reason"}
    assert body["warnings"] == []

    routes = body["routes"]
    assert [r["id"] for r in routes] == ["A", "B", "C"]
    assert [r["rank"] for r in routes] == [1, 2, 3]
    for route in routes:
        assert set(route) == {
            "id", "rank", "distance_mi", "duration_s", "arrival", "geometry", "summary",
            "checkpoints",
        }  # fmt: skip
        assert set(route["summary"]) == {
            "no_travel_mi", "severe_mi", "high_mi", "avg_risk", "incomplete",
            "worst_checkpoint_index",
        }  # fmt: skip
        checkpoints = route["checkpoints"]
        assert checkpoints[0]["mile"] == 0
        assert checkpoints[-1]["mile"] == route["distance_mi"]
        assert checkpoints[0]["coord"] == [-104.99202, 39.74001]
        assert [cp["index"] for cp in checkpoints] == list(range(len(checkpoints)))
        assert checkpoints[0]["eta"] == "2026-12-06T15:00:00Z"
        assert checkpoints[-1]["eta"] == route["arrival"]
        etas = [cp["eta"] for cp in checkpoints]
        assert etas == sorted(etas)
        assert len(route["geometry"]) > 100  # follows the road, not a straight line
        for cp in checkpoints:
            assert set(cp) == {
                "index", "mile", "coord", "eta", "forecast_time", "weather", "risk", "causes",
            }  # fmt: skip
            assert cp["forecast_time"].endswith(":00:00Z")
            assert set(cp["weather"]) == {"wind_mph", "gust_mph", "rain_in_hr", "snow_in_hr"}
            assert cp["risk"] in {"low", "moderate", "high", "severe", "no_travel"}


def test_plan_stores_heatmap_inputs_for_30_minutes(client: Client, apis: FakeApis) -> None:
    body = post(client, VALID).json()
    stored = cache.get(planner.heatmap_cache_key(body["heatmap_id"]))
    assert stored["departure"] == "2026-12-06T15:00:00+00:00"
    assert stored["load_lb"] == 42000
    assert len(stored["routes"]) == 3
    assert stored["routes"][0] == body["routes"][0]["geometry"]


def test_repeat_plan_makes_no_external_requests(client: Client, apis: FakeApis) -> None:
    first = post(client, VALID).json()
    assert len(apis.requests) > 0
    apis.requests.clear()

    again = post(client, VALID).json()
    assert apis.requests == []  # geocodes, routes (incl. fallback) and weather all cached
    assert again["routes"] == first["routes"]
    assert again["heatmap_id"] != first["heatmap_id"]  # each plan gets its own heatmap entry


def test_spacing_defaults_to_25(client: Client, apis: FakeApis) -> None:
    body = post(client, {k: v for k, v in VALID.items() if k != "spacing_mi"}).json()
    assert body["query"]["spacing_mi"] == 25
    assert body["routes"][0]["checkpoints"][1]["mile"] == 25


def test_forecast_beyond_the_data_is_unknown_with_a_warning(
    client: Client, apis: FakeApis, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The recorded forecast ends 2026-12-14 23:00 UTC; a trip leaving at 22:00 runs past it.
    monkeypatch.setattr(views, "utc_now", lambda: datetime(2026, 12, 9, 12, tzinfo=UTC))
    body = post(client, {**VALID, "departure": "2026-12-14T22:00:00Z"}).json()
    unknown = [
        cp for route in body["routes"] for cp in route["checkpoints"] if cp["risk"] == "unknown"
    ]
    assert unknown
    for cp in unknown:
        assert cp["weather"] is None and cp["forecast_time"] is None and cp["causes"] == []
    assert f"{len(unknown)} checkpoints have no forecast." in body["warnings"]
    assert all(route["summary"]["incomplete"] for route in body["routes"])
    assert "Every route has missing weather data; ranking may be incomplete." in body["warnings"]


@pytest.mark.parametrize(("sent", "echoed"), [(42000, 42000), (42000.0, 42000), (4200.5, 4200.5)])
def test_load_is_echoed_as_an_integer_when_whole(
    client: Client, apis: FakeApis, sent: float, echoed: float
) -> None:
    response = post(client, {**VALID, "load_lb": sent})
    assert response.status_code == 200
    load = response.json()["query"]["load_lb"]
    # json parses "42000" as int and "42000.0" as float; 42000 == 42000.0, so check the type.
    assert load == echoed
    assert type(load) is type(echoed)


# --- Errors ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("change", "field", "message"),
    [
        ({"load_lb": 0}, "load_lb", "Must be greater than 0."),
        ({"load_lb": -5}, "load_lb", "Must be greater than 0."),
        ({"load_lb": 120001}, "load_lb", "less than or equal to 120000"),
        ({"load_lb": True}, "load_lb", "A valid number is required."),
        ({"load_lb": False}, "load_lb", "A valid number is required."),
        ({"spacing_mi": 30}, "spacing_mi", "not a valid choice"),
        ({"origin": ""}, "origin", "may not be blank"),
        ({"origin": "x" * 201}, "origin", "no more than 200 characters"),
        ({"destination": "denver, co"}, "destination", "Must differ from the origin."),
        ({"departure": "2026-12-06T08:00:00"}, "departure", "Must include a UTC offset"),
        ({"departure": "tomorrow"}, "departure", "Must be an ISO 8601"),
        ({"departure": "2026-12-05T11:44:00Z"}, "departure", "15 minutes ago and 7 days"),
        ({"departure": "2026-12-12T12:01:00Z"}, "departure", "15 minutes ago and 7 days"),
    ],
)
def test_validation_errors(
    client: Client, apis: FakeApis, change: dict[str, Any], field: str, message: str
) -> None:
    response = post(client, {**VALID, **change})
    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert error["message"] == "Some fields are invalid."
    assert message in error["fields"][field]
    assert apis.requests == []  # nothing external is called for a bad request


@pytest.mark.parametrize(
    "departure", ["2026-12-05T11:45:00Z", "2026-12-12T12:00:00Z"], ids=["now-15m", "now+7d"]
)
def test_departure_range_edges_are_allowed(client: Client, apis: FakeApis, departure: str) -> None:
    assert post(client, {**VALID, "departure": departure}).status_code == 200


def test_missing_fields(client: Client, apis: FakeApis) -> None:
    error = post(client, {}).json()["error"]
    assert set(error["fields"]) == {"origin", "destination", "departure", "load_lb"}


@pytest.mark.parametrize(
    ("body", "content_type"),
    [("{not json", "application/json"), ("origin=Denver", "application/x-www-form-urlencoded")],
)
def test_body_that_is_not_json(
    client: Client, apis: FakeApis, body: str, content_type: str
) -> None:
    response = client.post("/api/trips/plan", body, content_type=content_type)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "validation_error"


def test_geocode_failed_names_the_field(client: Client, apis: FakeApis) -> None:
    response = post(client, {**VALID, "destination": "Qzxqzx Nowhereville"})
    assert response.status_code == 422
    assert response.json() == {
        "error": {
            "code": "geocode_failed",
            "message": "Could not find the destination.",
            "fields": {"destination": "Place not found."},
        }
    }


def test_weakly_matched_place_is_geocode_failed(client: Client, apis: FakeApis) -> None:
    # IN-5: HERE fuzzy-matches this to "Nowhere Pl, Edina, MO" with queryScore 0.67.
    response = post(client, {**VALID, "origin": "Qxzqxz Nowhereplace"})
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "geocode_failed"
    assert error["fields"] == {"origin": "Place not found."}
    assert apis.requests_to("router.hereapi.com") == []  # no trip is planned


def test_no_route(client: Client, apis: FakeApis) -> None:
    def empty(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"routes": []})

    apis.handlers["router.hereapi.com"] = empty
    response = post(client, VALID)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "no_route"
    assert "fields" not in response.json()["error"]


@pytest.mark.parametrize(
    "host", ["geocode.search.hereapi.com", "router.hereapi.com", "api.open-meteo.com"]
)
def test_upstream_timeout_is_502(client: Client, apis: FakeApis, host: str) -> None:
    apis.fail[host] = httpx.ReadTimeout
    response = post(client, VALID)
    assert response.status_code == 502
    assert response.json()["error"]["code"] == "upstream_error"
    assert "timed out" in response.json()["error"]["message"]


def test_unexpected_error_is_500_without_details(
    client: Client, apis: FakeApis, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(request: planner.TripRequest) -> planner.TripPlan:
        raise RuntimeError("secret internal detail")

    monkeypatch.setattr(views, "plan_trip", broken)
    response = post(client, VALID)
    assert response.status_code == 500
    assert response.json() == {
        "error": {"code": "internal_error", "message": "Something went wrong."}
    }


def test_unknown_path_is_json_404(client: Client) -> None:
    response = client.get("/api/nope")
    assert response.status_code == 404
    assert response["Content-Type"] == "application/json"
    assert response.json()["error"]["code"] == "not_found"


def test_wrong_method_is_json_405(client: Client) -> None:
    response = client.get("/api/trips/plan")
    assert response.status_code == 405
    assert response.json()["error"]["code"] == "method_not_allowed"


def test_cors_allows_configured_origin(client: Client, settings: Any) -> None:
    settings.CORS_ALLOWED_ORIGINS = ["http://localhost:5173"]
    response = client.get("/api/health", HTTP_ORIGIN="http://localhost:5173")
    assert response["Access-Control-Allow-Origin"] == "http://localhost:5173"
    other = client.get("/api/health", HTTP_ORIGIN="https://evil.example")
    assert "Access-Control-Allow-Origin" not in other
