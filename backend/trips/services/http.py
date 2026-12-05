"""The one place external HTTP calls are made, so timeouts and failures are handled alike."""

import logging
from typing import Any

import httpx

from trips.services.exceptions import UpstreamError

logger = logging.getLogger(__name__)

TIMEOUT_S = 10.0


def new_client() -> httpx.Client:
    return httpx.Client(timeout=TIMEOUT_S)


def get_json(client: httpx.Client, url: str, params: dict[str, Any], service: str) -> Any:
    """GET `url` and return its JSON body, or raise UpstreamError naming `service`.

    Messages and logs never include the URL: HERE takes its API key as a query parameter.
    """
    try:
        response = client.get(url, params=params)
    except httpx.TimeoutException:
        logger.warning("%s timed out after %.0f s", service, TIMEOUT_S)
        raise UpstreamError(f"The {service} service timed out. Try again.") from None
    except httpx.HTTPError as exc:
        logger.warning("%s request failed: %s", service, type(exc).__name__)
        raise UpstreamError(f"Could not reach the {service} service. Try again.") from None

    if response.status_code == 429:
        # The body says which limit was hit (minute, hour or day); it never holds the URL.
        logger.warning("%s rate limit reached (429): %.200s", service, response.text)
        raise UpstreamError(f"The {service} service is busy (rate limit). Try again shortly.")
    if response.status_code >= 400:
        logger.warning("%s answered HTTP %d", service, response.status_code)
        raise UpstreamError(f"The {service} service returned an error. Try again.")
    try:
        return response.json()
    except ValueError:
        logger.warning("%s answered with invalid JSON", service)
        raise UpstreamError(f"The {service} service returned an invalid response.") from None
