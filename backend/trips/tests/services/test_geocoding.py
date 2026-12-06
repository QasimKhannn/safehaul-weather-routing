import httpx
import pytest

from trips.services.exceptions import GeocodeFailedError, UpstreamError
from trips.services.geocoding import (
    MAX_SUGGESTIONS,
    MIN_QUERY_SCORE,
    geocode,
    geocode_trip,
    suggest_places,
)
from trips.tests.fakes import FakeApis, load_fixture

HOST = "geocode.search.hereapi.com"


def test_geocode_returns_label_and_lon_lat() -> None:
    apis = FakeApis()
    place = geocode(apis.client(), "Denver, CO", "key")
    assert place is not None
    assert place.label == "Denver, CO, United States"
    assert place.coord == (-104.99202, 39.74001)  # (lon, lat): HERE gives lat/lng
    assert apis.requests_to(HOST)[0].url.params["q"] == "Denver, CO"


def test_geocode_not_found_is_none() -> None:
    assert geocode(FakeApis().client(), "Qzxqzx Nowhereville 99999", "key") is None


@pytest.mark.parametrize(
    ("origin", "destination", "fields"),
    [
        ("Qzxqzx", "Salt Lake City, UT", {"origin": "Place not found."}),
        ("Denver, CO", "Qzxqzx", {"destination": "Place not found."}),
        ("Qzxqzx", "Qzxqzx 2", {"origin": "Place not found.", "destination": "Place not found."}),
    ],
)
def test_geocode_trip_names_every_place_not_found(
    origin: str, destination: str, fields: dict[str, str]
) -> None:
    with pytest.raises(GeocodeFailedError) as excinfo:
        geocode_trip(FakeApis().client(), origin, destination, "key")
    assert excinfo.value.fields == fields


def test_geocode_trip_returns_both_places() -> None:
    origin, destination = geocode_trip(
        FakeApis().client(), "Denver, CO", "Salt Lake City, UT", "key"
    )
    assert origin.label.startswith("Denver")
    assert destination.label.startswith("Salt Lake City")


# --- IN-5: weak matches ------------------------------------------------------------


@pytest.mark.parametrize(
    ("query", "fixture", "score", "label"),
    [
        ("Denver, CO", "here_geocode_denver", 1.0, "Denver, CO, United States"),
        (
            "Salt Lake City, UT",
            "here_geocode_salt_lake_city",
            1.0,
            "Salt Lake City, UT, United States",
        ),
        (
            "1600 Pennsylvania Ave NW, Washington, DC 20500",
            "here_geocode_street_address",
            1.0,
            "1600 Pennsylvania Ave NW, Washington, DC 20500-0005, United States",
        ),
    ],
)
def test_recorded_real_queries_score_above_the_threshold(
    query: str, fixture: str, score: float, label: str
) -> None:
    assert load_fixture(fixture)["body"]["items"][0]["scoring"]["queryScore"] == score
    place = geocode(FakeApis().client(), query, "key")
    assert place is not None
    assert place.label == label


@pytest.mark.parametrize(
    ("query", "fixture", "score"),
    [
        # HERE's fuzzy matches: "Nowhere Pl, Edina, MO" and "Cape Town, South Africa".
        ("Qxzqxz Nowhereplace", "here_geocode_nonsense_nowhereplace", 0.67),
        ("Blorptown Zzyzzx", "here_geocode_nonsense_blorptown", 0.4),
    ],
)
def test_recorded_nonsense_queries_score_below_the_threshold(
    query: str, fixture: str, score: float
) -> None:
    assert load_fixture(fixture)["body"]["items"][0]["scoring"]["queryScore"] == score
    assert geocode(FakeApis().client(), query, "key") is None


def scored_client(score: float) -> httpx.Client:
    body = load_fixture("here_geocode_denver")["body"]
    body["items"][0]["scoring"]["queryScore"] = score
    return httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=body)))


@pytest.mark.parametrize(
    ("score", "found"),
    [(MIN_QUERY_SCORE, True), (MIN_QUERY_SCORE - 0.01, False), (0.99, True), (0.0, False)],
)
def test_threshold_boundary(score: float, found: bool) -> None:
    assert MIN_QUERY_SCORE == 0.8
    assert (geocode(scored_client(score), "Denver, CO", "key") is not None) is found


def test_weak_match_names_the_field_and_is_not_cached() -> None:
    apis = FakeApis()
    with pytest.raises(GeocodeFailedError) as excinfo:
        geocode_trip(apis.client(), "Denver, CO", "Qxzqxz Nowhereplace", "key")
    assert excinfo.value.fields == {"destination": "Place not found."}
    geocode(apis.client(), "Qxzqxz Nowhereplace", "key")
    nonsense = [r for r in apis.requests_to(HOST) if r.url.params["q"] == "Qxzqxz Nowhereplace"]
    assert len(nonsense) == 2  # asked again, not served from the cache


def test_missing_scoring_is_an_unexpected_response() -> None:
    body = load_fixture("here_geocode_denver")["body"]
    del body["items"][0]["scoring"]
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=body)))
    with pytest.raises(UpstreamError, match="unexpected response"):
        geocode(client, "Denver, CO", "key")


@pytest.mark.parametrize(
    ("failure", "message"),
    [
        (500, "returned an error"),
        (401, "returned an error"),
        (429, "rate limit"),
        (httpx.ReadTimeout, "timed out"),
        (httpx.ConnectError, "Could not reach"),
    ],
)
def test_upstream_failures_raise_upstream_error(
    failure: int | type[httpx.RequestError], message: str
) -> None:
    with pytest.raises(UpstreamError, match=message) as excinfo:
        geocode(FakeApis(fail={HOST: failure}).client(), "Denver, CO", "secret-key")
    assert "secret-key" not in str(excinfo.value)


def test_unexpected_body_raises_upstream_error() -> None:
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={})))
    with pytest.raises(UpstreamError, match="unexpected response"):
        geocode(client, "Denver, CO", "key")


# --- NF-8: 24 h cache ---------------------------------------------------------------


def test_repeat_geocode_is_served_from_cache_by_normalised_query() -> None:
    apis = FakeApis()
    first = geocode(apis.client(), "Denver, CO", "key")
    again = geocode(apis.client(), "  denver,   co ", "key")  # same place, other spacing/case
    assert again == first
    assert len(apis.requests_to(HOST)) == 1


def test_cached_place_survives_an_upstream_outage() -> None:
    geocode(FakeApis().client(), "Denver, CO", "key")
    down = FakeApis(fail={HOST: 503})
    assert geocode(down.client(), "Denver, CO", "key") is not None
    assert down.requests_to(HOST) == []


def test_not_found_is_not_cached() -> None:
    apis = FakeApis()
    geocode(apis.client(), "Qzxqzx Nowhereville 99999", "key")
    geocode(apis.client(), "Qzxqzx Nowhereville 99999", "key")
    assert len(apis.requests_to(HOST)) == 2


def test_geocode_cache_lasts_24_hours(monkeypatch: pytest.MonkeyPatch) -> None:
    from django.core.cache import cache

    timeouts: list[float | None] = []
    real_set = cache.set

    def recording_set(key: str, value: object, timeout: float | None = None) -> None:
        timeouts.append(timeout)
        real_set(key, value, timeout=timeout)

    monkeypatch.setattr(cache, "set", recording_set)
    geocode(FakeApis().client(), "Denver, CO", "key")
    assert timeouts == [24 * 60 * 60]


# --- IN-6: place suggestions --------------------------------------------------------

SUGGEST_HOST = "autocomplete.search.hereapi.com"


def test_suggest_places_returns_labels_in_here_order() -> None:
    apis = FakeApis()
    labels = suggest_places(apis.client(), "chica", "key")
    assert labels[:3] == [
        "Chicago, IL, United States",
        "Chicago Heights, IL, United States",
        "Chicago Ridge, IL, United States",
    ]
    assert len(labels) <= MAX_SUGGESTIONS
    params = apis.requests_to(SUGGEST_HOST)[0].url.params
    assert params["in"] == "countryCode:USA,CAN"
    assert params["limit"] == str(MAX_SUGGESTIONS)


def test_suggest_places_with_no_match_is_empty() -> None:
    assert suggest_places(FakeApis().client(), "qxzqxzq", "key") == []


@pytest.mark.parametrize("query", ["", "ch", "  ch  "])
def test_short_queries_get_no_suggestions_and_no_here_call(query: str) -> None:
    apis = FakeApis()
    assert suggest_places(apis.client(), query, "key") == []
    assert apis.requests_to(SUGGEST_HOST) == []


def test_repeated_query_is_served_from_cache() -> None:
    apis = FakeApis()
    first = suggest_places(apis.client(), "chica", "key")
    again = suggest_places(apis.client(), "  CHICA ", "key")
    assert again == first
    assert len(apis.requests_to(SUGGEST_HOST)) == 1


def test_suggest_places_maps_here_failure_to_upstream_error() -> None:
    apis = FakeApis(fail={SUGGEST_HOST: 503})
    with pytest.raises(UpstreamError):
        suggest_places(apis.client(), "chica", "key")
