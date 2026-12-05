"""Every failure becomes the contract's error JSON here, and only here."""

import logging
from typing import Any

from django.http import HttpRequest, JsonResponse
from rest_framework import exceptions as drf
from rest_framework.response import Response

from trips.services.exceptions import (
    GeocodeFailedError,
    HeatmapNotFoundError,
    NoRouteError,
    UpstreamError,
)

logger = logging.getLogger(__name__)


def error_body(code: str, message: str, fields: dict[str, str] | None = None) -> dict[str, Any]:
    error: dict[str, Any] = {"code": code, "message": message}
    if fields is not None:
        error["fields"] = fields
    return {"error": error}


def _first_messages(detail: Any) -> dict[str, str]:
    """DRF's {field: [messages]} as {field: first message}, as the contract shows."""
    if not isinstance(detail, dict):
        return {"body": str(detail[0] if isinstance(detail, list) else detail)}
    fields = {}
    for field, messages in detail.items():
        name = "body" if field == "non_field_errors" else str(field)
        fields[name] = str(messages[0] if isinstance(messages, list) else messages)
    return fields


def exception_handler(exc: Exception, context: dict[str, Any]) -> Response:
    """DRF calls this for every exception raised in a view, expected or not."""
    match exc:
        case drf.ValidationError():
            body = error_body(
                "validation_error", "Some fields are invalid.", _first_messages(exc.detail)
            )
            return Response(body, status=400)
        case drf.ParseError() | drf.UnsupportedMediaType():
            body = error_body(
                "validation_error", "The request body must be JSON.", {"body": str(exc.detail)}
            )
            return Response(body, status=400)
        case GeocodeFailedError():
            return Response(error_body("geocode_failed", str(exc), exc.fields), status=422)
        case NoRouteError():
            return Response(error_body("no_route", str(exc)), status=422)
        case UpstreamError():
            return Response(error_body("upstream_error", str(exc)), status=502)
        case HeatmapNotFoundError():
            return Response(error_body("heatmap_not_found", str(exc)), status=404)
        case drf.NotFound():
            return Response(error_body("not_found", "Not found."), status=404)
        case drf.MethodNotAllowed():
            return Response(error_body("method_not_allowed", str(exc.detail)), status=405)
        case _:
            logger.exception("Unhandled error in %s", context.get("view"))
            return Response(error_body("internal_error", "Something went wrong."), status=500)


def not_found(request: HttpRequest, *args: Any, **kwargs: Any) -> JsonResponse:
    """Catch-all for unknown paths, so Django never serves its HTML 404 page."""
    return JsonResponse(error_body("not_found", "Not found."), status=404)


def server_error(request: HttpRequest) -> JsonResponse:
    """handler500 for errors outside DRF views."""
    return JsonResponse(error_body("internal_error", "Something went wrong."), status=500)
