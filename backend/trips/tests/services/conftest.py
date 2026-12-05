import pytest
from django.core.cache import cache


@pytest.fixture(autouse=True)
def empty_cache(db: None) -> None:
    """Services cache through Django's cache (the database cache in tests); start clean."""
    cache.clear()
