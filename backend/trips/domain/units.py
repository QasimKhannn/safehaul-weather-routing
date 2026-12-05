"""Metric (Open-Meteo) to US units (NF-3)."""

from trips.domain.types import Weather

KM_PER_MILE = 1.609344
METERS_PER_MILE = 1609.344
MM_PER_INCH = 25.4
CM_PER_INCH = 2.54

# Values are rounded to the precision the API returns, so the value scored is the value
# shown: a displayed 0.25 in/hr must score High (RK-1), not Moderate from 0.2499.
MPH_DECIMALS = 1
IN_HR_DECIMALS = 2


def kmh_to_mph(kmh: float) -> float:
    return kmh / KM_PER_MILE


def mm_to_in(mm: float) -> float:
    return mm / MM_PER_INCH


def cm_to_in(cm: float) -> float:
    return cm / CM_PER_INCH


def weather_from_metric(
    wind_kmh: float,
    gust_kmh: float | None,
    rain_mm: float,
    showers_mm: float,
    snowfall_cm: float,
) -> Weather:
    """Build a Weather from one Open-Meteo hour. Rain is `rain` + `showers` (docs/plan.md)."""
    return Weather(
        wind_mph=round(kmh_to_mph(wind_kmh), MPH_DECIMALS),
        gust_mph=None if gust_kmh is None else round(kmh_to_mph(gust_kmh), MPH_DECIMALS),
        rain_in_hr=round(mm_to_in(rain_mm + showers_mm), IN_HR_DECIMALS),
        snow_in_hr=round(cm_to_in(snowfall_cm), IN_HR_DECIMALS),
    )
