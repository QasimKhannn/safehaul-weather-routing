from datetime import UTC, datetime

from rest_framework.decorators import api_view
from rest_framework.request import Request
from rest_framework.response import Response

from config.env import env
from trips.api.serializers import (
    PlaceSuggestQuerySerializer,
    TripRequestSerializer,
    heatmap_response,
    plan_response,
)
from trips.services import http
from trips.services.geocoding import suggest_places
from trips.services.heatmap import get_heatmap
from trips.services.planner import plan_trip


def utc_now() -> datetime:
    return datetime.now(UTC)


@api_view(["GET"])
def health(request: Request) -> Response:
    return Response({"status": "ok"})


@api_view(["POST"])
def plan(request: Request) -> Response:
    serializer = TripRequestSerializer(data=request.data, context={"now": utc_now()})
    serializer.is_valid(raise_exception=True)
    return Response(plan_response(plan_trip(serializer.trip_request())))


@api_view(["GET"])
def heatmap(request: Request, heatmap_id: str) -> Response:
    return Response(heatmap_response(get_heatmap(heatmap_id)))


@api_view(["GET"])
def place_suggestions(request: Request) -> Response:
    serializer = PlaceSuggestQuerySerializer(data=request.query_params)
    serializer.is_valid(raise_exception=True)
    with http.new_client() as client:
        labels = suggest_places(client, serializer.validated_data["q"], env.here_api_key)
    return Response({"suggestions": [{"label": label} for label in labels]})
