"""Checkpoint risk from weather and load (PRD 4.4, RK-1..RK-4).

Band edges: a value equal to a lower bound belongs to that band (RK-1), except No Travel
for rain and snow, which starts strictly above 1.00 and 3.0 (RK-2).
"""

from trips.domain.types import Cause, Risk, RiskLevel, Weather

RISK_SCORES: dict[RiskLevel, int] = {
    RiskLevel.LOW: 0,
    RiskLevel.MODERATE: 1,
    RiskLevel.HIGH: 2,
    RiskLevel.SEVERE: 3,
    RiskLevel.NO_TRAVEL: 4,
}

NO_TRAVEL_LOAD_LB = 30_000  # above this, wind 45-54 mph is No Travel
SEVERE_LOAD_LB = 40_000  # above this, wind 35-44 mph is Severe


def risk_score(level: RiskLevel) -> int | None:
    """RC-3 score; None for unknown, which is excluded from averages."""
    return RISK_SCORES.get(level)


def wind_level(wind_mph: float) -> RiskLevel:
    if wind_mph >= 55:
        return RiskLevel.NO_TRAVEL
    if wind_mph >= 45:
        return RiskLevel.SEVERE
    if wind_mph >= 35:
        return RiskLevel.HIGH
    if wind_mph >= 25:
        return RiskLevel.MODERATE
    return RiskLevel.LOW


def rain_level(rain_in_hr: float) -> RiskLevel:
    if rain_in_hr > 1.00:
        return RiskLevel.NO_TRAVEL
    if rain_in_hr >= 0.50:
        return RiskLevel.SEVERE
    if rain_in_hr >= 0.25:
        return RiskLevel.HIGH
    if rain_in_hr >= 0.10:
        return RiskLevel.MODERATE
    return RiskLevel.LOW


def snow_level(snow_in_hr: float) -> RiskLevel:
    if snow_in_hr > 3.0:
        return RiskLevel.NO_TRAVEL
    if snow_in_hr >= 2.0:
        return RiskLevel.SEVERE
    if snow_in_hr >= 1.0:
        return RiskLevel.HIGH
    if snow_in_hr >= 0.5:
        return RiskLevel.MODERATE
    return RiskLevel.LOW


def wind_level_for_load(wind_mph: float, load_lb: float) -> RiskLevel:
    """Wind level after the load rules. Wind >= 55 mph is already No Travel for any load."""
    level = wind_level(wind_mph)
    if level is RiskLevel.SEVERE and load_lb > NO_TRAVEL_LOAD_LB:
        return RiskLevel.NO_TRAVEL
    if level is RiskLevel.HIGH and load_lb > SEVERE_LOAD_LB:
        return RiskLevel.SEVERE
    return level


def assess_risk(weather: Weather | None, load_lb: float) -> Risk:
    """Worst of wind (after load rules), rain and snow. Gusts are not scored (RK-3)."""
    if load_lb <= 0:
        raise ValueError(f"load_lb must be positive: {load_lb!r}")
    if weather is None:
        return Risk(RiskLevel.UNKNOWN, ())

    wind = wind_level_for_load(weather.wind_mph, load_lb)
    wind_cause = Cause.WIND_LOAD if wind is not wind_level(weather.wind_mph) else Cause.WIND
    factors = (
        (wind_cause, wind),
        (Cause.RAIN, rain_level(weather.rain_in_hr)),
        (Cause.SNOW, snow_level(weather.snow_in_hr)),
    )

    worst = max((level for _, level in factors), key=RISK_SCORES.__getitem__)
    if worst is RiskLevel.LOW:
        return Risk(RiskLevel.LOW, ())
    return Risk(worst, tuple(cause for cause, level in factors if level is worst))
