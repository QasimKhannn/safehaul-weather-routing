"""GET /api/places/suggest with HERE answered from recorded fixtures (IN-6)."""

import pytest
from django.core.cache import cache
from django.test import Client

from trips.services import http
from trips.tests.fakes import FakeApis

pytestmark = pytest.mark.django_db

URL = "/api/places/suggest"


@pytest.fixture
def apis(monkeypatch: pytest.MonkeyPatch) -> FakeApis:
    fake = FakeApis()
    monkeypatch.setattr(http, "new_client", fake.client)
    cache.clear()
    return fake


def test_returns_labels(client: Client, apis: FakeApis) -> None:
    response = client.get(URL, {"q": "chica"})
    assert response.status_code == 200
    suggestions = response.json()["suggestions"]
    assert suggestions[0] == {"label": "Chicago, IL, United States"}
    assert all(set(s) == {"label"} for s in suggestions)


def test_short_query_is_an_empty_list(client: Client, apis: FakeApis) -> None:
    response = client.get(URL, {"q": "ch"})
    assert response.status_code == 200
    assert response.json() == {"suggestions": []}


def test_missing_q_is_a_validation_error(client: Client, apis: FakeApis) -> None:
    response = client.get(URL)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "validation_error"
    assert "q" in response.json()["error"]["fields"]


def test_too_long_q_is_a_validation_error(client: Client, apis: FakeApis) -> None:
    response = client.get(URL, {"q": "x" * 201})
    assert response.status_code == 400
    assert response.json()["error"]["fields"]["q"]


def test_here_failure_is_upstream_error(client: Client, monkeypatch: pytest.MonkeyPatch) -> None:
    failing = FakeApis(fail={"autocomplete.search.hereapi.com": 503})
    monkeypatch.setattr(http, "new_client", failing.client)
    cache.clear()
    response = client.get(URL, {"q": "chica"})
    assert response.status_code == 502
    assert response.json()["error"]["code"] == "upstream_error"


def test_post_is_not_allowed(client: Client, apis: FakeApis) -> None:
    assert client.post(URL, {"q": "chica"}).status_code == 405
