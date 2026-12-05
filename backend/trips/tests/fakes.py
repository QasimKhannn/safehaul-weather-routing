"""Recorded API responses served through httpx.MockTransport. No live network in tests."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx

FIXTURES = Path(__file__).parent / "fixtures"


def load_fixture(name: str) -> dict[str, Any]:
    """A recording: {"host", "path", "params" (no apiKey), "status", "body"}."""
    recording: dict[str, Any] = json.loads((FIXTURES / f"{name}.json").read_text())
    return recording


GEOCODE_FIXTURES = {
    "Denver, CO": "here_geocode_denver",
    "Salt Lake City, UT": "here_geocode_salt_lake_city",
}

type Failure = int | type[httpx.RequestError]  # an HTTP status, or an exception to raise


class FakeApis:
    """Answers HERE and Open-Meteo requests from the recorded fixtures.

    `fail` maps a host to a failure, to exercise error handling. Open-Meteo answers every
    requested location with the first recorded location's real hourly series.
    """

    def __init__(self, fail: dict[str, Failure] | None = None) -> None:
        self.fail = fail or {}
        self.requests: list[httpx.Request] = []
        self.handlers: dict[str, Callable[[httpx.Request], httpx.Response]] = {
            "geocode.search.hereapi.com": self._geocode,
            "router.hereapi.com": self._routes,
            "api.open-meteo.com": self._weather,
        }

    def client(self) -> httpx.Client:
        return httpx.Client(transport=httpx.MockTransport(self._handle))

    def requests_to(self, host: str) -> list[httpx.Request]:
        return [r for r in self.requests if r.url.host == host]

    def _handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        failure = self.fail.get(request.url.host)
        if isinstance(failure, int):
            return httpx.Response(failure, json={"error": "fake failure"})
        if failure is not None:
            raise failure("fake failure", request=request)
        return self.handlers[request.url.host](request)

    def _geocode(self, request: httpx.Request) -> httpx.Response:
        name = GEOCODE_FIXTURES.get(request.url.params["q"], "here_geocode_not_found")
        return httpx.Response(200, json=load_fixture(name)["body"])

    def _routes(self, request: httpx.Request) -> httpx.Response:
        recorded = load_fixture(
            "here_routes_denver_slc_via_1"
            if "via" in request.url.params
            else "here_routes_denver_slc"
        )
        return httpx.Response(200, json=recorded["body"])

    def _weather(self, request: httpx.Request) -> httpx.Response:
        series = load_fixture("open_meteo_3_locations")["body"][0]
        count = len(request.url.params["latitude"].split(","))
        return httpx.Response(200, json=[series] * count if count > 1 else series)
