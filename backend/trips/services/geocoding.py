"""HERE Geocoding & Search v7 (IN-1)."""

import hashlib
from dataclasses import dataclass

import httpx
from django.core.cache import cache
from pydantic import BaseModel, ValidationError

from trips.domain.types import Coord
from trips.services.exceptions import GeocodeFailedError, UpstreamError
from trips.services.http import get_json

GEOCODE_URL = "https://geocode.search.hereapi.com/v1/geocode"
SERVICE = "geocoding"
CACHE_TTL_S = 24 * 60 * 60  # places do not move; a day keeps repeat searches off HERE (NF-8)


class _Position(BaseModel):
    lat: float
    lng: float


class _Address(BaseModel):
    label: str


class _Item(BaseModel):
    address: _Address
    position: _Position


class _GeocodeResponse(BaseModel):
    items: list[_Item]


@dataclass(frozen=True)
class Place:
    label: str
    coord: Coord


def normalise_query(query: str) -> str:
    """Case and spacing do not change the place: "  denver,  CO" is "denver, co"."""
    return " ".join(query.split()).casefold()


def _cache_key(query: str) -> str:
    # Hashed: user text can hold spaces and symbols that some cache backends reject.
    digest = hashlib.sha256(normalise_query(query).encode()).hexdigest()
    return f"geocode:v1:{digest}"


def geocode(client: httpx.Client, query: str, api_key: str) -> Place | None:
    """The best match for `query`, or None when HERE finds nothing.

    Found places are cached for 24 h. "Not found" is not cached, so a fixed typo or a
    new HERE entry is picked up on the next try.
    """
    cached = cache.get(_cache_key(query))
    if cached is not None:
        return Place(label=cached["label"], coord=(cached["lon"], cached["lat"]))

    body = get_json(client, GEOCODE_URL, {"q": query, "limit": 1, "apiKey": api_key}, SERVICE)
    try:
        items = _GeocodeResponse.model_validate(body).items
    except ValidationError:
        raise UpstreamError("The geocoding service returned an unexpected response.") from None
    if not items:
        return None
    best = items[0]
    place = Place(label=best.address.label, coord=(best.position.lng, best.position.lat))
    cache.set(
        _cache_key(query),
        {"label": place.label, "lon": place.coord[0], "lat": place.coord[1]},
        timeout=CACHE_TTL_S,
    )
    return place


def geocode_trip(
    client: httpx.Client, origin: str, destination: str, api_key: str
) -> tuple[Place, Place]:
    """Both ends of the trip. Raises GeocodeFailedError naming every place not found."""
    found = {
        "origin": geocode(client, origin, api_key),
        "destination": geocode(client, destination, api_key),
    }
    missing = {field: "Place not found." for field, place in found.items() if place is None}
    origin_place, destination_place = found["origin"], found["destination"]
    if missing or origin_place is None or destination_place is None:
        raise GeocodeFailedError(missing)
    return origin_place, destination_place
