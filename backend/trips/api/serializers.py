"""Request validation (contract §2 rules) and the plan response shape."""

import math
from datetime import UTC, datetime, timedelta
from typing import Any

from rest_framework import serializers

from trips.domain.types import Checkpoint, Coord
from trips.services.heatmap import HOURS, Heatmap
from trips.services.planner import PlannedRoute, TripPlan, TripRequest

DEPARTURE_PAST_LIMIT = timedelta(minutes=15)
DEPARTURE_FUTURE_LIMIT = timedelta(days=7)
MAX_LOAD_LB = 120_000
SPACING_CHOICES = (10, 25, 50)
COORD_DECIMALS = 5  # ~1 m
MILE_DECIMALS = 1


class NumberField(serializers.FloatField):
    """A JSON number. DRF's FloatField accepts true/false as 1.0/0.0; a weight cannot be."""

    def to_internal_value(self, data: Any) -> float:
        if isinstance(data, bool):
            self.fail("invalid")
        return super().to_internal_value(data)


class TripRequestSerializer(serializers.Serializer[TripRequest]):
    origin = serializers.CharField(max_length=200)
    destination = serializers.CharField(max_length=200)
    departure = serializers.CharField()
    load_lb = NumberField(max_value=MAX_LOAD_LB)
    spacing_mi = serializers.ChoiceField(choices=SPACING_CHOICES, required=False, default=25)

    def validate_departure(self, value: str) -> datetime:
        try:
            departure = datetime.fromisoformat(value)
        except ValueError:
            raise serializers.ValidationError(
                "Must be an ISO 8601 date-time, e.g. 2026-12-05T08:00:00-07:00."
            ) from None
        if departure.tzinfo is None:
            raise serializers.ValidationError(
                "Must include a UTC offset, e.g. 2026-12-05T08:00:00-07:00."
            )
        now: datetime = self.context["now"]
        if not now - DEPARTURE_PAST_LIMIT <= departure <= now + DEPARTURE_FUTURE_LIMIT:
            raise serializers.ValidationError("Must be between 15 minutes ago and 7 days from now.")
        return departure.astimezone(UTC)

    def validate_load_lb(self, value: float) -> float:
        if not math.isfinite(value) or value <= 0:
            raise serializers.ValidationError("Must be greater than 0.")
        return value

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if attrs["origin"].casefold() == attrs["destination"].casefold():
            raise serializers.ValidationError({"destination": "Must differ from the origin."})
        return attrs

    def trip_request(self) -> TripRequest:
        data = self.validated_data
        return TripRequest(
            origin=data["origin"],
            destination=data["destination"],
            departure=data["departure"],
            load_lb=data["load_lb"],
            spacing_mi=int(data["spacing_mi"]),
        )


class PlaceSuggestQuerySerializer(serializers.Serializer[dict[str, str]]):
    """`?q=` for place suggestions (IN-6). Same length limit as the trip's place fields."""

    q = serializers.CharField(max_length=200, allow_blank=True, trim_whitespace=True)


def utc_iso(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _coord(coord: Coord) -> list[float]:
    return [round(coord[0], COORD_DECIMALS), round(coord[1], COORD_DECIMALS)]


def _whole_as_int(value: float) -> int | float:
    """Echo 42000 as sent, not 42000.0 (contract query.load_lb)."""
    return int(value) if value.is_integer() else value


def plan_response(plan: TripPlan) -> dict[str, Any]:
    request = plan.request
    return {
        "query": {
            "origin": {"label": plan.origin.label, "coord": _coord(plan.origin.coord)},
            "destination": {
                "label": plan.destination.label,
                "coord": _coord(plan.destination.coord),
            },
            "departure": utc_iso(request.departure),
            "load_lb": _whole_as_int(request.load_lb),
            "spacing_mi": request.spacing_mi,
        },
        "recommendation": {
            "route_id": plan.recommendation.route_id,
            "do_not_travel": plan.recommendation.do_not_travel,
            "reason": plan.recommendation.reason,
        },
        "routes": [_route(route) for route in plan.routes],
        "warnings": list(plan.warnings),
        "heatmap_id": plan.heatmap_id,
    }


def _route(route: PlannedRoute) -> dict[str, Any]:
    summary = route.ranked.summary
    return {
        "id": route.ranked.id,
        "rank": route.ranked.rank,
        "distance_mi": round(route.distance_mi, MILE_DECIMALS),
        "duration_s": route.duration_s,
        "arrival": utc_iso(route.arrival),
        "geometry": [_coord(coord) for coord in route.geometry],
        "summary": {
            "no_travel_mi": summary.no_travel_mi,
            "severe_mi": summary.severe_mi,
            "high_mi": summary.high_mi,
            "avg_risk": summary.avg_risk,
            "incomplete": summary.incomplete,
            "worst_checkpoint_index": summary.worst_checkpoint_index,
        },
        "checkpoints": [_checkpoint(i, cp) for i, cp in enumerate(route.checkpoints)],
    }


def _checkpoint(index: int, checkpoint: Checkpoint) -> dict[str, Any]:
    weather = checkpoint.weather
    return {
        "index": index,
        "mile": round(checkpoint.mile, MILE_DECIMALS),
        "coord": _coord(checkpoint.coord),
        "eta": utc_iso(checkpoint.eta),
        "forecast_time": utc_iso(checkpoint.forecast_time) if checkpoint.forecast_time else None,
        "weather": None
        if weather is None
        else {
            "wind_mph": weather.wind_mph,
            "gust_mph": weather.gust_mph,
            "rain_in_hr": weather.rain_in_hr,
            "snow_in_hr": weather.snow_in_hr,
        },
        "risk": checkpoint.risk.level.value,
        "causes": [cause.value for cause in checkpoint.risk.causes],
    }


def heatmap_response(heatmap: Heatmap) -> dict[str, Any]:
    return {
        "start": utc_iso(heatmap.start),
        "hours": HOURS,
        "cell_deg": heatmap.cell_deg,
        "cells": [{"coord": _coord(cell.coord), "risk": list(cell.risk)} for cell in heatmap.cells],
    }
