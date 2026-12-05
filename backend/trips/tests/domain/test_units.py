from collections.abc import Callable

import pytest

from trips.domain.risk import assess_risk
from trips.domain.types import RiskLevel, Weather
from trips.domain.units import cm_to_in, kmh_to_mph, mm_to_in, weather_from_metric


@pytest.mark.parametrize(
    ("convert", "metric", "expected"),
    [
        (kmh_to_mph, 1.609344, 1.0),
        (kmh_to_mph, 88.51392, 55.0),
        (kmh_to_mph, 0.0, 0.0),
        (mm_to_in, 25.4, 1.0),
        (mm_to_in, 2.54, 0.1),
        (cm_to_in, 2.54, 1.0),
        (cm_to_in, 7.62, 3.0),
    ],
)
def test_conversions(convert: Callable[[float], float], metric: float, expected: float) -> None:
    assert convert(metric) == pytest.approx(expected)


def test_weather_from_metric_converts_and_sums_rain_and_showers() -> None:
    result = weather_from_metric(
        wind_kmh=40.0, gust_kmh=64.0, rain_mm=1.0, showers_mm=1.54, snowfall_cm=1.27
    )
    assert result == Weather(wind_mph=24.9, gust_mph=39.8, rain_in_hr=0.1, snow_in_hr=0.5)


def test_rounded_value_is_the_value_scored() -> None:
    # 6.35 mm is 0.25 in; float division alone can land a hair either side of the edge.
    result = weather_from_metric(
        wind_kmh=0.0, gust_kmh=0.0, rain_mm=3.0, showers_mm=3.35, snowfall_cm=0.0
    )
    assert result.rain_in_hr == 0.25
    assert assess_risk(result, 10_000).level is RiskLevel.HIGH


def test_wind_just_under_25_mph_rounds_to_display_precision_before_scoring() -> None:
    # 40.2 km/h is 24.98 mph, shown as 25.0, so it must score Moderate, not Low.
    result = weather_from_metric(
        wind_kmh=40.2, gust_kmh=0.0, rain_mm=0.0, showers_mm=0.0, snowfall_cm=0.0
    )
    assert result.wind_mph == 25.0
    assert assess_risk(result, 10_000).level is RiskLevel.MODERATE


def test_weather_from_metric_passes_a_missing_gust_through() -> None:
    result = weather_from_metric(
        wind_kmh=40.0, gust_kmh=None, rain_mm=0.0, showers_mm=0.0, snowfall_cm=0.0
    )
    assert result == Weather(wind_mph=24.9, gust_mph=None, rain_in_hr=0.0, snow_in_hr=0.0)
