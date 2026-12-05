from datetime import UTC, datetime, timedelta, timezone
from itertools import pairwise

import httpx
import pytest

from trips.domain.checkpoints import place_checkpoints
from trips.domain.units import METERS_PER_MILE
from trips.services.exceptions import NoRouteError, UpstreamError
from trips.services.routing import _HereResponse, fetch_routes, parse_route, route_params
from trips.tests.fakes import FakeApis, load_fixture

HOST = "router.hereapi.com"
DENVER = (-104.99202, 39.74001)
SALT_LAKE_CITY = (-111.88822, 40.76031)
DEPARTURE = datetime(2026, 12, 6, 15, tzinfo=UTC)


def recorded_routes(name: str = "here_routes_denver_slc") -> _HereResponse:
    return _HereResponse.model_validate(load_fixture(name)["body"])


def test_parse_route_decodes_full_polyline_and_spans() -> None:
    route = parse_route(recorded_routes().routes[0])
    assert len(route.points) == 5810  # every point of HERE's flexible polyline
    assert route.points[0] == pytest.approx(DENVER)  # (lon, lat)
    assert route.points[-1] == pytest.approx(SALT_LAKE_CITY, abs=1e-3)
    assert route.length_m == 859_926
    assert route.duration_s == 27_509
    assert sum(span.length_m for span in route.spans) == route.length_m
    assert sum(span.duration_s for span in route.spans) == route.duration_s


def test_fetch_routes_adds_a_waypoint_alternative_when_here_returns_two() -> None:
    # Recorded: HERE returned 2 truck routes for Denver -> Salt Lake City (RT-1),
    # and the first detour waypoint produced a distinct third route (RT-2).
    apis = FakeApis()
    routes, warnings = fetch_routes(apis.client(), DENVER, SALT_LAKE_CITY, DEPARTURE, "key")
    assert [round(r.length_m) for r in routes] == [859_926, 845_229, 925_593]
    assert warnings == []
    requests = apis.requests_to(HOST)
    assert len(requests) == 2
    assert requests[0].url.params["alternatives"] == "2"
    assert requests[1].url.params["via"].endswith("!passThrough=true")


def test_request_parameters() -> None:
    params = route_params(DENVER, SALT_LAKE_CITY, DEPARTURE, via=None)
    assert params["transportMode"] == "truck"
    assert params["origin"] == "39.740010,-104.992020"  # HERE wants lat,lng
    assert params["departureTime"] == "2026-12-06T15:00:00Z"
    assert "polyline" in params["return"]
    assert "apiKey" not in params


def test_duplicate_alternatives_are_dropped_and_a_warning_is_added() -> None:
    # Every request (including waypoint ones) returns the same 2 routes: nothing new.
    body = load_fixture("here_routes_denver_slc")["body"]
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=body)))
    routes, warnings = fetch_routes(client, DENVER, SALT_LAKE_CITY, DEPARTURE, "key")
    assert len(routes) == 2
    assert warnings == ["Only 2 routes found."]


def test_failed_waypoint_requests_keep_the_routes_found() -> None:
    main = load_fixture("here_routes_denver_slc")["body"]

    def handler(request: httpx.Request) -> httpx.Response:
        if "via" in request.url.params:
            return httpx.Response(503)
        return httpx.Response(200, json=main)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    routes, warnings = fetch_routes(client, DENVER, SALT_LAKE_CITY, DEPARTURE, "key")
    assert len(routes) == 2
    assert warnings == ["Only 2 routes found."]


def test_no_routes_raises_no_route() -> None:
    empty = {"routes": [], "notices": [{"title": "Route calculation failed", "code": "x"}]}
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=empty)))
    with pytest.raises(NoRouteError):
        fetch_routes(client, DENVER, SALT_LAKE_CITY, DEPARTURE, "key")


@pytest.mark.parametrize("failure", [500, 429, httpx.ReadTimeout])
def test_main_request_failure_raises_upstream_error(
    failure: int | type[httpx.RequestError],
) -> None:
    with pytest.raises(UpstreamError):
        fetch_routes(
            FakeApis(fail={HOST: failure}).client(), DENVER, SALT_LAKE_CITY, DEPARTURE, "key"
        )


@pytest.mark.parametrize("fixture", ["here_routes_denver_slc", "here_routes_denver_slc_via_1"])
def test_checkpoints_on_real_here_routes(fixture: str) -> None:
    # Phase 2 "done when": checkpoints at the spacing incl. both ends, ETAs increasing and
    # ending at the route's arrival time.
    for here_route in recorded_routes(fixture).routes:
        route = parse_route(here_route)
        positions = place_checkpoints(route, DEPARTURE, 25)
        miles = [p.mile for p in positions]
        etas = [p.eta for p in positions]

        assert miles[:-1] == pytest.approx([25 * i for i in range(len(miles) - 1)])
        assert miles[-1] == pytest.approx(route.length_m / METERS_PER_MILE)
        assert 1 < miles[-1] - miles[-2] <= 26  # a mark 1 mi or less from the end is dropped
        assert all(later > earlier for earlier, later in pairwise(etas))
        assert etas[-1] == DEPARTURE + timedelta(seconds=route.duration_s)
        assert positions[0].coord == route.points[0]
        assert positions[-1].coord == route.points[-1]


# --- NF-8: 30 min cache -------------------------------------------------------------


def test_repeat_fetch_makes_no_here_requests_including_fallback() -> None:
    apis = FakeApis()
    first, _ = fetch_routes(apis.client(), DENVER, SALT_LAKE_CITY, DEPARTURE, "key")
    assert len(apis.requests_to(HOST)) == 2  # main + one waypoint alternative

    again_apis = FakeApis(fail={HOST: 503})  # HERE down: only the cache can answer
    nearby = (DENVER[0] + 0.00002, DENVER[1] - 0.00002)  # rounds to the same 4 decimals
    same_hour = DEPARTURE + timedelta(minutes=59)
    again, warnings = fetch_routes(again_apis.client(), nearby, SALT_LAKE_CITY, same_hour, "key")
    assert again == first
    assert warnings == []
    assert again_apis.requests_to(HOST) == []


@pytest.mark.parametrize(
    "departure",
    [
        DEPARTURE + timedelta(hours=1),  # next hour
        DEPARTURE - timedelta(minutes=1),  # previous hour, one minute earlier
        DEPARTURE + timedelta(days=1),  # same clock hour, next day
    ],
    ids=["next-hour", "previous-hour", "next-day"],
)
def test_same_trip_at_a_different_hour_misses_the_cache(departure: datetime) -> None:
    apis = FakeApis()
    fetch_routes(apis.client(), DENVER, SALT_LAKE_CITY, DEPARTURE, "key")
    fetch_routes(apis.client(), DENVER, SALT_LAKE_CITY, departure, "key")
    requests = apis.requests_to(HOST)
    assert len(requests) == 4  # main + fallback, twice
    expected = departure.strftime("%Y-%m-%dT%H:%M:%SZ")
    assert [r.url.params["departureTime"] for r in requests[2:]] == [expected, expected]


def test_same_hour_in_another_offset_hits_the_cache() -> None:
    apis = FakeApis()
    fetch_routes(apis.client(), DENVER, SALT_LAKE_CITY, DEPARTURE, "key")
    denver_time = DEPARTURE.astimezone(timezone(timedelta(hours=-7))) + timedelta(minutes=30)
    fetch_routes(apis.client(), DENVER, SALT_LAKE_CITY, denver_time, "key")  # 08:30-07:00
    assert len(apis.requests_to(HOST)) == 2


def test_departure_time_is_sent_on_every_request() -> None:
    apis = FakeApis()
    fetch_routes(apis.client(), DENVER, SALT_LAKE_CITY, DEPARTURE, "key")
    sent = [r.url.params["departureTime"] for r in apis.requests_to(HOST)]
    assert sent == ["2026-12-06T15:00:00Z", "2026-12-06T15:00:00Z"]  # main and fallback


def test_different_places_are_cached_separately() -> None:
    apis = FakeApis()
    fetch_routes(apis.client(), DENVER, SALT_LAKE_CITY, DEPARTURE, "key")
    fetch_routes(apis.client(), SALT_LAKE_CITY, DENVER, DEPARTURE, "key")  # reversed trip
    assert len(apis.requests_to(HOST)) == 4


def test_failed_requests_are_not_cached() -> None:
    with pytest.raises(UpstreamError):
        fetch_routes(FakeApis(fail={HOST: 500}).client(), DENVER, SALT_LAKE_CITY, DEPARTURE, "key")
    apis = FakeApis()
    fetch_routes(apis.client(), DENVER, SALT_LAKE_CITY, DEPARTURE, "key")
    assert len(apis.requests_to(HOST)) == 2


def test_unparseable_response_is_not_cached() -> None:
    bad = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={})))
    with pytest.raises(UpstreamError):
        fetch_routes(bad, DENVER, SALT_LAKE_CITY, DEPARTURE, "key")
    apis = FakeApis()
    fetch_routes(apis.client(), DENVER, SALT_LAKE_CITY, DEPARTURE, "key")
    assert len(apis.requests_to(HOST)) == 2
