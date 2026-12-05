"""PRD section 6 acceptance criteria, checked through POST /api/trips/plan (Reviewer/QA).

Every external call is answered in-process; nothing touches the network:
- HERE geocoding: the recorded Denver and Salt Lake City responses.
- HERE routing: the recorded Denver -> Salt Lake City response, with each route's polyline,
  summary and spans replaced so a test controls its road length, step times and checkpoint
  positions. Each step (span) is one polyline leg, so the checkpoint at the end of a leg sits
  exactly on that leg's end point.
- Open-Meteo: the recorded response shape, with hourly values chosen per location, so a test
  sets the weather at each checkpoint.

The last criterion ("moving the heatmap slider makes no network request") is frontend
behaviour (Phase 5) and is not testable through this API.
"""

import copy
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import flexpolyline  # type: ignore[import-untyped]  # HERE's official encoder ships no types
import httpx
import pytest
from django.core.cache import cache
from django.test import Client

from trips.api import views
from trips.services import http
from trips.tests.fakes import load_fixture

pytestmark = pytest.mark.django_db

NOW = datetime(2026, 12, 5, 12, tzinfo=UTC)
DEPARTURE = "2026-12-06T08:00:00-07:00"  # 15:00 UTC
DEPARTURE_UTC = datetime(2026, 12, 6, 15, tzinfo=UTC)
HOUR_S = 3600
METERS_PER_MILE = 1609.344
KMH_PER_MPH = 1.609344
MM_PER_INCH = 25.4
LIGHT_LOAD_LB = 10_000  # below both load thresholds

# The recorded geocodes, (lon, lat).
DENVER = (-104.99202, 39.74001)
SALT_LAKE_CITY = (-111.88822, 40.76031)

type Coord = tuple[float, float]


# --- Weather, in the API's US units, sent to the app as Open-Meteo's metric values ----------


@dataclass(frozen=True)
class Conditions:
    wind_mph: float = 0.0
    rain_in_hr: float = 0.0
    snow_in_hr: float = 0.0


CALM = Conditions()
MISSING = None  # Open-Meteo returns nulls for the location: the checkpoint is Unknown

HIGH_RAIN = Conditions(rain_in_hr=0.30)  # High (0.25-0.50)
SEVERE_RAIN = Conditions(rain_in_hr=0.60)  # Severe (0.50-1.00)
NO_TRAVEL_WIND = Conditions(wind_mph=60)  # No Travel for any load


def _rounded(coord: Coord) -> Coord:
    return (round(coord[0], 2), round(coord[1], 2))


def _hourly(conditions: Conditions | None) -> dict[str, list[Any]]:
    """72 hours from the departure day's midnight UTC, the same values every hour."""
    start = int(DEPARTURE_UTC.replace(hour=0).timestamp())
    hours = 72
    if conditions is None:
        values: dict[str, Any] = dict.fromkeys(
            ("wind_speed_10m", "wind_gusts_10m", "rain", "showers", "snowfall"), None
        )
    else:
        values = {
            "wind_speed_10m": conditions.wind_mph * KMH_PER_MPH,
            "wind_gusts_10m": conditions.wind_mph * KMH_PER_MPH,
            "rain": conditions.rain_in_hr * MM_PER_INCH,
            "showers": 0.0,
            "snowfall": conditions.snow_in_hr * MM_PER_INCH / 10,  # Open-Meteo snowfall is cm
        }
    return {
        "time": [start + h * HOUR_S for h in range(hours)],
        **{name: [value] * hours for name, value in values.items()},
    }


# --- Routes -----------------------------------------------------------------------------


@dataclass(frozen=True)
class Road:
    """A route as HERE would return it: points joined by legs of a given road length.

    `points` has one more entry than `legs_mi`. Leg i runs from points[i] to points[i + 1].
    """

    points: Sequence[Coord]
    legs_mi: Sequence[float]
    duration_s: int

    def here_route(self, template: dict[str, Any]) -> dict[str, Any]:
        route = copy.deepcopy(template)
        section = route["sections"][0]
        length_m = [mi * METERS_PER_MILE for mi in self.legs_mi]
        total_m = sum(length_m)
        # Each leg's share of the time is its share of the length, so speed is constant.
        durations = [self.duration_s * m / total_m for m in length_m]
        section["polyline"] = flexpolyline.encode([(lat, lon) for lon, lat in self.points])
        section["summary"] = {**section["summary"], "length": total_m, "duration": self.duration_s}
        section["spans"] = [
            {"offset": i, "length": m, "duration": d}
            for i, (m, d) in enumerate(zip(length_m, durations, strict=True))
        ]
        route["sections"] = [section]
        return route


def road_via(
    inner_lat_offset: float,
    legs_mi: Sequence[float],
    duration_s: int,
    end: Coord = SALT_LAKE_CITY,
) -> tuple[Road, list[Coord]]:
    """Denver -> inner points -> `end`. Inner points are spread between the two ends and
    shifted north by `inner_lat_offset` degrees, so each route's checkpoints have their own
    weather. Returns the road and its inner points, in order.
    """
    count = len(legs_mi) - 1
    inner = [
        (
            DENVER[0] + (end[0] - DENVER[0]) * (i + 1) / len(legs_mi),
            DENVER[1] + (end[1] - DENVER[1]) * (i + 1) / len(legs_mi) + inner_lat_offset,
        )
        for i in range(count)
    ]
    return Road([DENVER, *inner, end], legs_mi, duration_s), inner


# --- Fake upstream APIs -----------------------------------------------------------------


@dataclass
class Upstream:
    """Answers HERE and Open-Meteo for one test. Every routing request gets `roads`."""

    roads: list[Road] = field(default_factory=list)
    weather: dict[Coord, Conditions | None] = field(default_factory=dict)
    requests: list[httpx.Request] = field(default_factory=list)

    def at(self, coord: Coord, conditions: Conditions | None) -> None:
        self.weather[_rounded(coord)] = conditions

    def client(self) -> httpx.Client:
        return httpx.Client(transport=httpx.MockTransport(self._handle))

    def _handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        handlers: dict[str, Callable[[httpx.Request], httpx.Response]] = {
            "geocode.search.hereapi.com": self._geocode,
            "router.hereapi.com": self._routes,
            "api.open-meteo.com": self._forecast,
        }
        return handlers[request.url.host](request)

    def _geocode(self, request: httpx.Request) -> httpx.Response:
        name = {
            "Denver, CO": "here_geocode_denver",
            "Salt Lake City, UT": "here_geocode_salt_lake_city",
        }[request.url.params["q"]]
        return httpx.Response(200, json=load_fixture(name)["body"])

    def _routes(self, request: httpx.Request) -> httpx.Response:
        body = load_fixture("here_routes_denver_slc")["body"]
        template = body["routes"][0]
        body["routes"] = [road.here_route(template) for road in self.roads]
        return httpx.Response(200, json=body)

    def _forecast(self, request: httpx.Request) -> httpx.Response:
        template = load_fixture("open_meteo_3_locations")["body"][0]
        lats = request.url.params["latitude"].split(",")
        lons = request.url.params["longitude"].split(",")
        locations = []
        for lat, lon in zip(lats, lons, strict=True):
            conditions = self.weather.get((float(lon), float(lat)), CALM)
            locations.append({**template, "hourly": _hourly(conditions)})
        return httpx.Response(200, json=locations if len(locations) > 1 else locations[0])


@pytest.fixture
def upstream(monkeypatch: pytest.MonkeyPatch) -> Upstream:
    fake = Upstream()
    monkeypatch.setattr(http, "new_client", fake.client)
    monkeypatch.setattr(views, "utc_now", lambda: NOW)
    cache.clear()
    return fake


def plan(client: Client, load_lb: float, spacing_mi: int) -> dict[str, Any]:
    response = client.post(
        "/api/trips/plan",
        {
            "origin": "Denver, CO",
            "destination": "Salt Lake City, UT",
            "departure": DEPARTURE,
            "load_lb": load_lb,
            "spacing_mi": spacing_mi,
        },
        content_type="application/json",
    )
    assert response.status_code == 200, response.content
    body: dict[str, Any] = response.json()
    return body


def route_by_duration(body: dict[str, Any], duration_s: int) -> dict[str, Any]:
    matches: list[dict[str, Any]] = [r for r in body["routes"] if r["duration_s"] == duration_s]
    assert len(matches) == 1
    return matches[0]


# --- PRD section 6 ----------------------------------------------------------------------


def test_200_mile_route_at_50_mile_spacing_has_checkpoints_every_50_miles(
    client: Client, upstream: Upstream
) -> None:
    road, _ = road_via(0.5, [50, 50, 50, 50], 4 * HOUR_S)
    upstream.roads = [road]

    body = plan(client, LIGHT_LOAD_LB, spacing_mi=50)

    [route] = body["routes"]
    assert route["distance_mi"] == 200
    assert [cp["mile"] for cp in route["checkpoints"]] == [0, 50, 100, 150, 200]
    assert route["checkpoints"][0]["coord"] == list(DENVER)
    assert route["checkpoints"][-1]["coord"] == list(SALT_LAKE_CITY)
    assert route["checkpoints"][-1]["eta"] == route["arrival"] == "2026-12-06T19:00:00Z"
    # RT-2: one distinct route even after the waypoint requests, and the response says so.
    assert body["warnings"] == ["Only 1 route found."]


@pytest.mark.parametrize(
    ("conditions", "load_lb", "risk", "causes"),
    [
        pytest.param(Conditions(wind_mph=38), 42_000, "severe", ["wind_load"], id="42000lb-38mph"),
        pytest.param(Conditions(wind_mph=50), 30_000, "severe", ["wind"], id="30000lb-50mph"),
        pytest.param(
            Conditions(wind_mph=50), 30_001, "no_travel", ["wind_load"], id="30001lb-50mph"
        ),
        pytest.param(Conditions(wind_mph=55), 1, "no_travel", ["wind"], id="1lb-55mph"),
        pytest.param(Conditions(wind_mph=55), 120_000, "no_travel", ["wind"], id="120000lb-55mph"),
        pytest.param(Conditions(rain_in_hr=0.25), LIGHT_LOAD_LB, "high", ["rain"], id="rain-0.25"),
        pytest.param(
            Conditions(rain_in_hr=1.00), LIGHT_LOAD_LB, "severe", ["rain"], id="rain-1.00"
        ),
        pytest.param(
            Conditions(rain_in_hr=1.01), LIGHT_LOAD_LB, "no_travel", ["rain"], id="rain-1.01"
        ),
    ],
)
def test_risk_rules(
    client: Client,
    upstream: Upstream,
    conditions: Conditions,
    load_lb: float,
    risk: str,
    causes: list[str],
) -> None:
    road, inner = road_via(0.5, [50, 50], 2 * HOUR_S)
    upstream.roads = [road]
    for coord in (DENVER, *inner, SALT_LAKE_CITY):
        upstream.at(coord, conditions)

    body = plan(client, load_lb, spacing_mi=50)

    checkpoints = body["routes"][0]["checkpoints"]
    assert len(checkpoints) == 3
    assert [cp["risk"] for cp in checkpoints] == [risk] * 3
    assert all(cp["causes"] == causes for cp in checkpoints)
    assert body["recommendation"]["do_not_travel"] is (risk == "no_travel")


def test_ranking_a_beats_c_beats_b(client: Client, upstream: Upstream) -> None:
    # 100 mi at 25 mi spacing: checkpoints 0/25/50/75/100 cover 12.5/25/25/25/12.5 mi.
    route_a, inner_a = road_via(0.5, [25] * 4, 7 * HOUR_S)  # 0 Severe, 50 High, 7 h
    route_b, inner_b = road_via(1.0, [25] * 4, 5 * HOUR_S)  # 25 Severe, 0 High, 5 h
    route_c, inner_c = road_via(1.5, [25] * 4, 6 * HOUR_S)  # 0 Severe, 75 High, 6 h
    upstream.roads = [route_b, route_c, route_a]  # HERE's order is not the ranking
    for coord in inner_a[:2]:
        upstream.at(coord, HIGH_RAIN)
    upstream.at(inner_b[0], SEVERE_RAIN)
    for coord in inner_c:
        upstream.at(coord, HIGH_RAIN)

    body = plan(client, LIGHT_LOAD_LB, spacing_mi=25)

    ranked = [
        (r["duration_s"] // HOUR_S, r["summary"]["severe_mi"], r["summary"]["high_mi"])
        for r in body["routes"]
    ]
    assert ranked == [(7, 0, 50), (6, 0, 75), (5, 25, 0)]  # A, then C, then B
    assert [r["id"] for r in body["routes"]] == ["A", "B", "C"]
    assert body["recommendation"]["route_id"] == "A"
    assert body["recommendation"]["do_not_travel"] is False


def test_complete_route_with_10_severe_miles_beats_incomplete_route_with_none(
    client: Client, upstream: Upstream
) -> None:
    # 40 mi at 10 mi spacing: checkpoints 0/10/20/30/40 cover 5/10/10/10/5 mi.
    complete, complete_inner = road_via(0.5, [10] * 4, 3 * HOUR_S)
    incomplete, incomplete_inner = road_via(1.0, [10] * 4, 1 * HOUR_S)  # faster, too
    upstream.roads = [incomplete, complete]
    upstream.at(complete_inner[1], SEVERE_RAIN)
    upstream.at(incomplete_inner[1], MISSING)

    body = plan(client, LIGHT_LOAD_LB, spacing_mi=10)

    first, second = body["routes"]
    assert first["duration_s"] == 3 * HOUR_S
    assert first["summary"]["severe_mi"] == 10
    assert first["summary"]["incomplete"] is False
    assert second["summary"]["severe_mi"] == 0
    assert second["summary"]["incomplete"] is True
    unknown = second["checkpoints"][2]
    assert unknown["risk"] == "unknown"
    assert unknown["weather"] is None
    assert unknown["forecast_time"] is None
    assert body["recommendation"]["route_id"] == first["id"]
    assert "1 checkpoint has no forecast." in body["warnings"]


def test_incomplete_route_without_no_travel_beats_complete_route_with_50_no_travel_miles(
    client: Client, upstream: Upstream
) -> None:
    complete, complete_inner = road_via(0.5, [25] * 4, 2 * HOUR_S)
    incomplete, incomplete_inner = road_via(1.0, [25] * 4, 3 * HOUR_S)
    upstream.roads = [complete, incomplete]
    for coord in complete_inner[:2]:
        upstream.at(coord, NO_TRAVEL_WIND)  # 25 + 25 = 50 No Travel miles
    upstream.at(incomplete_inner[1], MISSING)
    # Also worse on Severe miles, so only RC-4 step 1 (No Travel first) can rank it on top.
    upstream.at(incomplete_inner[0], SEVERE_RAIN)

    body = plan(client, LIGHT_LOAD_LB, spacing_mi=25)

    first, second = body["routes"]
    assert (first["duration_s"], first["summary"]["incomplete"]) == (3 * HOUR_S, True)
    assert (first["summary"]["no_travel_mi"], first["summary"]["severe_mi"]) == (0, 25)
    assert (second["summary"]["no_travel_mi"], second["summary"]["incomplete"]) == (50, False)
    assert body["recommendation"]["route_id"] == first["id"] == "A"
    assert body["recommendation"]["do_not_travel"] is False
    assert body["recommendation"]["reason"].startswith("Avoids No Travel conditions")


# CP-2 drops a spacing mark 1 mi or less before the destination, so the shortest final gap
# the planner keeps is just over 1 mi, and the destination checkpoint covers just over half
# of it. 1.01 mi (16 m past the cut-off) leaves room for the router's float lengths.
SHORTEST_FINAL_GAP_MI = 1.01  # destination covers 0.505 mi, reported as 0.5


@pytest.mark.parametrize(
    ("final_gap_mi", "expected_miles"),
    [
        (0.4, [0, 25, 50, 75, 100.4]),  # mark at 100 dropped
        (1.0, [0, 25, 50, 75, 101]),  # exactly 1 mi: still dropped
        (SHORTEST_FINAL_GAP_MI, [0, 25, 50, 75, 100, 101]),  # kept
    ],
)
def test_spacing_mark_within_1_mi_of_destination_is_dropped(
    client: Client, upstream: Upstream, final_gap_mi: float, expected_miles: list[float]
) -> None:
    road, _ = road_via(0.5, [25, 25, 25, 25, final_gap_mi], 2 * HOUR_S)
    upstream.roads = [road]

    body = plan(client, LIGHT_LOAD_LB, spacing_mi=25)

    checkpoints = body["routes"][0]["checkpoints"]
    assert [cp["mile"] for cp in checkpoints] == expected_miles
    assert datetime.fromisoformat(checkpoints[0]["eta"]) == DEPARTURE_UTC
    assert datetime.fromisoformat(checkpoints[-1]["eta"]) == DEPARTURE_UTC + timedelta(hours=2)


def test_shortest_no_travel_stretch_at_destination_still_counts(
    client: Client, upstream: Upstream
) -> None:
    # Route X's only No Travel checkpoint is its destination, covering the least road the
    # planner can give it (0.5 mi). Route Y has 25 Severe miles: it must still rank first.
    x_end = (SALT_LAKE_CITY[0], SALT_LAKE_CITY[1] + 0.5)
    y_end = (SALT_LAKE_CITY[0], SALT_LAKE_CITY[1] + 1.0)
    route_x, _ = road_via(0.5, [25, 25, 25, 25, SHORTEST_FINAL_GAP_MI], 2 * HOUR_S, end=x_end)
    route_y, y_inner = road_via(1.0, [25, 25, 25, 26.01], 3 * HOUR_S, end=y_end)
    upstream.roads = [route_x, route_y]
    upstream.at(x_end, NO_TRAVEL_WIND)
    upstream.at(y_inner[0], SEVERE_RAIN)  # Y is worse on every later step

    body = plan(client, LIGHT_LOAD_LB, spacing_mi=25)

    x = route_by_duration(body, 2 * HOUR_S)
    y = route_by_duration(body, 3 * HOUR_S)
    assert x["checkpoints"][-1]["risk"] == "no_travel"
    assert x["summary"]["no_travel_mi"] == 0.5
    assert y["summary"]["severe_mi"] == 25
    assert [r["duration_s"] for r in body["routes"]] == [3 * HOUR_S, 2 * HOUR_S]
    assert body["recommendation"]["route_id"] == y["id"]
    assert body["recommendation"]["do_not_travel"] is False
    assert body["recommendation"]["reason"].startswith(
        f"Avoids No Travel conditions (Route {x['id']} has a No Travel checkpoint)"
    )


def test_every_route_with_the_shortest_no_travel_stretch_means_do_not_travel(
    client: Client, upstream: Upstream
) -> None:
    road, _ = road_via(0.5, [25, 25, 25, 25, SHORTEST_FINAL_GAP_MI], 2 * HOUR_S)
    upstream.roads = [road]
    upstream.at(SALT_LAKE_CITY, NO_TRAVEL_WIND)

    body = plan(client, LIGHT_LOAD_LB, spacing_mi=25)

    assert body["routes"][0]["summary"]["no_travel_mi"] == 0.5
    assert body["recommendation"]["do_not_travel"] is True
    assert body["recommendation"]["route_id"] is None


def test_departure_used_for_etas_is_the_requested_time(client: Client, upstream: Upstream) -> None:
    # Guards the fixtures above: every ETA they score falls inside the fake forecast hours.
    road, _ = road_via(0.5, [25] * 4, 7 * HOUR_S)
    upstream.roads = [road]
    body = plan(client, LIGHT_LOAD_LB, spacing_mi=25)
    etas = [datetime.fromisoformat(cp["eta"]) for cp in body["routes"][0]["checkpoints"]]
    assert etas[0] == DEPARTURE_UTC
    assert etas[-1] == DEPARTURE_UTC + timedelta(hours=7)
