import math

import pytest

from trips.domain.risk import assess_risk, rain_level, risk_score, snow_level, wind_level
from trips.domain.types import Cause, RiskLevel, Weather

LOW = RiskLevel.LOW
MOD = RiskLevel.MODERATE
HIGH = RiskLevel.HIGH
SEV = RiskLevel.SEVERE
NT = RiskLevel.NO_TRAVEL

LIGHT_LOAD = 10_000  # below both load thresholds, so wind is scored on its own


def weather(wind: float = 0.0, rain: float = 0.0, snow: float = 0.0, gust: float = 0.0) -> Weather:
    return Weather(wind_mph=wind, gust_mph=gust, rain_in_hr=rain, snow_in_hr=snow)


# Every band edge, from just below to just above. RK-1: a lower bound belongs to its band.
@pytest.mark.parametrize(
    ("wind_mph", "expected"),
    [
        (0, LOW),
        (24.9, LOW),
        (25, MOD),
        (34.9, MOD),
        (35, HIGH),
        (44.9, HIGH),
        (45, SEV),
        (54.9, SEV),
        (55, NT),
        (90, NT),
    ],
)
def test_wind_bands(wind_mph: float, expected: RiskLevel) -> None:
    assert wind_level(wind_mph) is expected


# RK-2: rain exactly 1.00 stays Severe; No Travel is strictly above.
@pytest.mark.parametrize(
    ("rain_in_hr", "expected"),
    [
        (0, LOW),
        (0.09, LOW),
        (0.10, MOD),
        (0.24, MOD),
        (0.25, HIGH),
        (0.49, HIGH),
        (0.50, SEV),
        (0.99, SEV),
        (1.00, SEV),
        (1.01, NT),
    ],
)
def test_rain_bands(rain_in_hr: float, expected: RiskLevel) -> None:
    assert rain_level(rain_in_hr) is expected


# RK-2: snow exactly 3.0 stays Severe; No Travel is strictly above.
@pytest.mark.parametrize(
    ("snow_in_hr", "expected"),
    [
        (0, LOW),
        (0.49, LOW),
        (0.5, MOD),
        (0.99, MOD),
        (1.0, HIGH),
        (1.99, HIGH),
        (2.0, SEV),
        (2.99, SEV),
        (3.0, SEV),
        (3.01, NT),
    ],
)
def test_snow_bands(snow_in_hr: float, expected: RiskLevel) -> None:
    assert snow_level(snow_in_hr) is expected


@pytest.mark.parametrize(
    ("wind_mph", "load_lb", "expected_level", "expected_causes"),
    [
        # PRD section 6
        pytest.param(38, 42_000, SEV, (Cause.WIND_LOAD,), id="prd-42000lb-38mph-severe"),
        pytest.param(50, 30_000, SEV, (Cause.WIND,), id="prd-30000lb-50mph-severe"),
        pytest.param(50, 30_001, NT, (Cause.WIND_LOAD,), id="prd-30001lb-50mph-no-travel"),
        # 45-54 mph band, 30,000 lb threshold (strictly greater raises)
        pytest.param(45, 30_000, SEV, (Cause.WIND,), id="45mph-30000lb"),
        pytest.param(45, 30_001, NT, (Cause.WIND_LOAD,), id="45mph-30001lb"),
        pytest.param(54.9, 30_001, NT, (Cause.WIND_LOAD,), id="54.9mph-30001lb"),
        pytest.param(44.9, 30_001, HIGH, (Cause.WIND,), id="44.9mph-30001lb-rule-not-hit"),
        # 35-44 mph band, 40,000 lb threshold
        pytest.param(35, 40_000, HIGH, (Cause.WIND,), id="35mph-40000lb"),
        pytest.param(35, 40_001, SEV, (Cause.WIND_LOAD,), id="35mph-40001lb"),
        pytest.param(44.9, 40_001, SEV, (Cause.WIND_LOAD,), id="44.9mph-40001lb"),
        pytest.param(34.9, 40_001, MOD, (Cause.WIND,), id="34.9mph-40001lb-rule-not-hit"),
        # A heavy load in the 45-54 band takes the stronger rule
        pytest.param(45, 40_001, NT, (Cause.WIND_LOAD,), id="45mph-40001lb"),
        # Light load: wind scored on its own
        pytest.param(38, LIGHT_LOAD, HIGH, (Cause.WIND,), id="38mph-light"),
        pytest.param(50, LIGHT_LOAD, SEV, (Cause.WIND,), id="50mph-light"),
    ],
)
def test_load_rules(
    wind_mph: float, load_lb: float, expected_level: RiskLevel, expected_causes: tuple[Cause, ...]
) -> None:
    risk = assess_risk(weather(wind=wind_mph), load_lb)
    assert risk.level is expected_level
    assert risk.causes == expected_causes


@pytest.mark.parametrize("load_lb", [1, 30_000, 30_001, 40_001, 120_000])
@pytest.mark.parametrize("wind_mph", [55, 70])
def test_wind_55_or_more_is_no_travel_for_any_load(wind_mph: float, load_lb: float) -> None:
    risk = assess_risk(weather(wind=wind_mph), load_lb)
    assert risk.level is NT
    assert risk.causes == (Cause.WIND,)  # already No Travel; no load rule raised it


@pytest.mark.parametrize(
    ("conditions", "expected_level", "expected_causes"),
    [
        pytest.param({"rain": 0.25}, HIGH, (Cause.RAIN,), id="prd-rain-0.25-high"),
        pytest.param({"rain": 1.00}, SEV, (Cause.RAIN,), id="prd-rain-1.00-severe"),
        pytest.param({"rain": 1.01}, NT, (Cause.RAIN,), id="prd-rain-1.01-no-travel"),
        pytest.param({"snow": 3.0}, SEV, (Cause.SNOW,), id="snow-3.0-severe"),
        pytest.param({"snow": 3.01}, NT, (Cause.SNOW,), id="snow-3.01-no-travel"),
        pytest.param({}, LOW, (), id="calm-low-no-causes"),
        pytest.param({"wind": 24.9, "rain": 0.09, "snow": 0.49}, LOW, (), id="all-just-below"),
        pytest.param({"wind": 30, "rain": 0.6}, SEV, (Cause.RAIN,), id="worst-is-rain"),
        pytest.param({"wind": 40, "snow": 0.5}, HIGH, (Cause.WIND,), id="worst-is-wind"),
        pytest.param(
            {"wind": 36, "rain": 0.3, "snow": 1.5},
            HIGH,
            (Cause.WIND, Cause.RAIN, Cause.SNOW),
            id="three-way-tie-lists-all",
        ),
        pytest.param({"rain": 0.5, "snow": 2.5}, SEV, (Cause.RAIN, Cause.SNOW), id="rain-snow-tie"),
        # Gusts are displayed, never scored (RK-3)
        pytest.param({"wind": 10, "gust": 80}, LOW, (), id="gusts-not-scored"),
    ],
)
def test_worst_factor_and_causes(
    conditions: dict[str, float], expected_level: RiskLevel, expected_causes: tuple[Cause, ...]
) -> None:
    risk = assess_risk(weather(**conditions), LIGHT_LOAD)
    assert risk.level is expected_level
    assert risk.causes == expected_causes


def test_load_raised_wind_ties_with_rain_lists_both() -> None:
    risk = assess_risk(weather(wind=38, rain=0.7), 42_000)
    assert risk.level is SEV
    assert risk.causes == (Cause.WIND_LOAD, Cause.RAIN)


@pytest.mark.parametrize("load_lb", [1, 42_000])
def test_missing_weather_is_unknown_never_low(load_lb: float) -> None:
    risk = assess_risk(None, load_lb)
    assert risk.level is RiskLevel.UNKNOWN
    assert risk.causes == ()


@pytest.mark.parametrize("load_lb", [0, -1])
def test_non_positive_load_is_rejected(load_lb: float) -> None:
    with pytest.raises(ValueError, match="load_lb"):
        assess_risk(weather(), load_lb)


@pytest.mark.parametrize(
    "bad",
    [{"wind": -1}, {"rain": math.nan}, {"snow": math.inf}, {"gust": -0.1}],
)
def test_weather_rejects_negative_or_non_finite_values(bad: dict[str, float]) -> None:
    with pytest.raises(ValueError, match="finite, non-negative"):
        weather(**bad)


def test_missing_gust_is_valid_and_scored_on_the_other_values() -> None:
    reading = Weather(wind_mph=50, gust_mph=None, rain_in_hr=0, snow_in_hr=0)
    assert assess_risk(reading, 20_000).level is SEV


@pytest.mark.parametrize(
    ("level", "score"),
    [(LOW, 0), (MOD, 1), (HIGH, 2), (SEV, 3), (NT, 4), (RiskLevel.UNKNOWN, None)],
)
def test_risk_scores(level: RiskLevel, score: int | None) -> None:
    assert risk_score(level) == score
