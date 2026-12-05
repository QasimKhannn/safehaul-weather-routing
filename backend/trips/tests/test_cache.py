import pytest
from django.core.cache import cache

from config.settings import DATABASE_CACHE_MAX_ENTRIES, DATABASE_CACHE_TABLE, build_caches


def test_redis_is_used_when_configured_and_errors_are_ignored() -> None:
    default = build_caches("redis://localhost:6379/0")["default"]
    assert default["BACKEND"] == "django_redis.cache.RedisCache"
    assert default["LOCATION"] == "redis://localhost:6379/0"
    assert default["OPTIONS"]["IGNORE_EXCEPTIONS"] is True
    assert default["OPTIONS"]["SOCKET_CONNECT_TIMEOUT"] > 0
    assert default["OPTIONS"]["SOCKET_TIMEOUT"] > 0


@pytest.mark.parametrize("redis_url", [None, ""])
def test_database_cache_is_the_fallback(redis_url: str | None) -> None:
    default = build_caches(redis_url)["default"]
    assert default == {
        "BACKEND": "django.core.cache.backends.db.DatabaseCache",
        "LOCATION": DATABASE_CACHE_TABLE,
        "OPTIONS": {"MAX_ENTRIES": DATABASE_CACHE_MAX_ENTRIES},
    }


@pytest.mark.django_db
def test_database_cache_round_trip() -> None:
    # The test database gets the cache table from Django's own createcachetable step.
    cache.set("safehaul:test", {"risk": 3}, timeout=60)
    assert cache.get("safehaul:test") == {"risk": 3}
