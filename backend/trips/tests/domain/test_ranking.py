from collections.abc import Sequence
from datetime import UTC, datetime

import pytest

from trips.domain.ranking import (
    ALL_INCOMPLETE_WARNING,
    coverage_miles,
    rank_routes,
    summarize_route,
)
from trips.domain.types import Checkpoint, Risk, RiskLevel, RouteSummary, RouteToRank

LOW = RiskLevel.LOW
MOD = RiskLevel.MODERATE
HIGH = RiskLevel.HIGH
SEV = RiskLevel.SEVERE
NT = RiskLevel.NO_TRAVEL
UNK = RiskLevel.UNKNOWN

HOUR = 3600


DEPARTURE = datetime(2026, 12, 5, 15, tzinfo=UTC)


def checkpoints(*points: tuple[float, RiskLevel]) -> tuple[Checkpoint, ...]:
    """Ranking reads only mile and risk; the other fields are filler."""
    return tuple(
        Checkpoint(
            mile=mile,
            coord=(0.0, 0.0),
            eta=DEPARTURE,
            forecast_time=None,
            weather=None,
            risk=Risk(level, ()),
        )
        for mile, level in points
    )


def route(levels: Sequence[RiskLevel], spacing: float, duration_s: int) -> RouteToRank:
    """Evenly spaced checkpoints, so each inner one covers `spacing` miles, the ends half."""
    distance = spacing * (len(levels) - 1)
    return RouteToRank(
        distance_mi=distance,
        duration_s=duration_s,
        checkpoints=checkpoints(*((i * spacing, level) for i, level in enumerate(levels))),
    )


# --- RC-1: halfway rule -------------------------------------------------------------


@pytest.mark.parametrize(
    ("miles", "distance", "expected"),
    [
        pytest.param([0, 50, 100, 150, 200], 200, [25, 50, 50, 50, 25], id="200mi-at-50"),
        pytest.param([0, 25, 50, 60], 60, [12.5, 25, 17.5, 5], id="short-last-leg"),
        pytest.param([0, 7.5], 7.5, [3.75, 3.75], id="origin-and-destination-only"),
    ],
)
def test_each_checkpoint_covers_halfway_to_its_neighbours(
    miles: list[float], distance: float, expected: list[float]
) -> None:
    covered = coverage_miles(miles, distance)
    assert covered == pytest.approx(expected)
    assert sum(covered) == pytest.approx(distance)


@pytest.mark.parametrize(
    ("miles", "distance", "message"),
    [
        pytest.param([0], 0, "at least", id="single-checkpoint"),
        pytest.param([5, 50, 100], 100, "mile 0", id="not-starting-at-origin"),
        pytest.param([0, 50, 90], 100, "last checkpoint", id="not-ending-at-destination"),
        pytest.param([0, 60, 50, 100], 100, "strictly increasing", id="out-of-order"),
        pytest.param([0, 50, 50, 100], 100, "strictly increasing", id="duplicate-mile"),
    ],
)
def test_coverage_rejects_malformed_checkpoint_lists(
    miles: list[float], distance: float, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        coverage_miles(miles, distance)


# --- RC-2, RC-3, RC-6: summaries ----------------------------------------------------


@pytest.mark.parametrize(
    ("points", "distance", "expected"),
    [
        pytest.param(
            [(0, LOW), (50, LOW), (100, LOW)],
            100,
            RouteSummary(0, 0, 0, 0, 0.0, False, False, 0),
            id="all-low",
        ),
        pytest.param(
            # Coverage 25 / 50 / 25: the middle checkpoint owns 50 miles.
            [(0, LOW), (50, HIGH), (100, LOW)],
            100,
            RouteSummary(0, 0, 50, 0, 1.0, False, False, 1),
            id="halfway-rule-assigns-miles",
        ),
        pytest.param(
            # Coverage 25 / 50 / 50 / 50 / 25.
            [(0, SEV), (50, NT), (100, HIGH), (150, MOD), (200, LOW)],
            200,
            RouteSummary(50, 25, 50, 0, (3 * 25 + 4 * 50 + 2 * 50 + 1 * 50) / 200, True, False, 1),
            id="every-level",
        ),
        pytest.param(
            # Known coverage 25 (low) + 25 (high) = 50; unknown's 50 mi left out of the average.
            [(0, LOW), (50, UNK), (100, HIGH)],
            100,
            RouteSummary(0, 0, 25, 50, 1.0, False, True, 2),
            id="average-excludes-unknown",
        ),
        pytest.param(
            [(0, UNK), (50, UNK), (100, UNK)],
            100,
            RouteSummary(0, 0, 0, 100, None, False, True, None),
            id="all-unknown",
        ),
        pytest.param(
            # Unknown checkpoints contribute no risk miles even where neighbours are severe.
            [(0, SEV), (50, UNK), (100, SEV)],
            100,
            RouteSummary(0, 50, 0, 50, 3.0, False, True, 0),
            id="unknown-adds-no-risk-miles",
        ),
        pytest.param(
            # Coverage 12.5 / 15 / 2.5 (short last leg): 2 * 2.5 / 30 = 0.1667 -> 0.17.
            [(0, LOW), (25, LOW), (30, HIGH)],
            30,
            RouteSummary(0, 0, 2.5, 0, 0.17, False, False, 2),
            id="avg-rounded-to-2dp",
        ),
        pytest.param(
            # Three severe checkpoints: the earliest is the worst. Coverage 12.5/25/25/25/12.5.
            [(0, LOW), (25, SEV), (50, SEV), (75, SEV), (100, MOD)],
            100,
            RouteSummary(0, 75, 0, 0, (3 * 75 + 1 * 12.5) / 100, False, False, 1),
            id="worst-tie-goes-to-earliest",
        ),
    ],
)
def test_summarize_route(
    points: list[tuple[float, RiskLevel]], distance: float, expected: RouteSummary
) -> None:
    summary = summarize_route(checkpoints(*points), distance)
    assert summary.no_travel_mi == pytest.approx(expected.no_travel_mi)
    assert summary.severe_mi == pytest.approx(expected.severe_mi)
    assert summary.high_mi == pytest.approx(expected.high_mi)
    assert summary.unknown_mi == pytest.approx(expected.unknown_mi)
    if expected.avg_risk is None:
        assert summary.avg_risk is None
    else:
        assert summary.avg_risk == round(expected.avg_risk, 2)
    assert summary.has_no_travel is expected.has_no_travel
    assert summary.incomplete is expected.incomplete
    assert summary.worst_checkpoint_index == expected.worst_checkpoint_index


def tiny_no_travel_route(duration_s: int) -> RouteToRank:
    """100.06 mi; the destination is No Travel and covers half the 0.06 mi last leg: 0.03 mi."""
    return RouteToRank(
        distance_mi=100.06,
        duration_s=duration_s,
        checkpoints=checkpoints((0, LOW), (50, LOW), (100, LOW), (100.06, NT)),
    )


def test_flags_come_from_levels_not_rounded_miles() -> None:
    tiny_no_travel = summarize_route(tiny_no_travel_route(HOUR).checkpoints, 100.06)
    assert tiny_no_travel.no_travel_mi == 0  # 0.03 rounds to 0.0 ...
    assert tiny_no_travel.has_no_travel is True  # ... but the checkpoint still counts

    tiny_unknown = summarize_route(
        checkpoints((0, LOW), (50, LOW), (100, LOW), (100.06, UNK)), 100.06
    )
    assert tiny_unknown.unknown_mi == 0
    assert tiny_unknown.incomplete is True


def test_summary_miles_are_rounded_to_a_tenth() -> None:
    # 0.1 + 0.2 style float noise must not leak into the miles shown and ranked.
    summary = summarize_route(checkpoints((0, HIGH), (0.2, HIGH), (0.6, LOW)), 0.6)
    assert summary.high_mi == 0.4


# --- RC-4: ranking ------------------------------------------------------------------


def test_prd_ranking_example() -> None:
    # PRD section 6: A (0 Severe, 50 High, 7 h) beats C (0 Severe, 75 High, 6 h),
    # which beats B (25 Severe, 0 High, 5 h). Each route is 100 mi at 50 mi spacing,
    # so the ends cover 25 mi each and the middle checkpoint 50 mi.
    prd_a = route([LOW, HIGH, LOW], spacing=50, duration_s=7 * HOUR)
    prd_b = route([SEV, LOW, LOW], spacing=50, duration_s=5 * HOUR)
    prd_c = route([HIGH, HIGH, LOW], spacing=50, duration_s=6 * HOUR)

    ranking = rank_routes([prd_b, prd_c, prd_a])

    assert [r.input_index for r in ranking.routes] == [2, 1, 0]  # A, C, B
    assert [(r.summary.severe_mi, r.summary.high_mi) for r in ranking.routes] == [
        (0, 50),
        (0, 75),
        (25, 0),
    ]
    assert [r.id for r in ranking.routes] == ["A", "B", "C"]
    assert [r.rank for r in ranking.routes] == [1, 2, 3]
    assert ranking.recommendation.route_id == "A"
    assert ranking.recommendation.do_not_travel is False


@pytest.mark.parametrize(
    ("better", "worse"),
    [
        pytest.param(
            route([LOW, SEV, SEV, LOW], 50, 1 * HOUR),  # 0 NT, 100 Severe
            route([NT, LOW, LOW, LOW], 50, 9 * HOUR),  # 25 NT
            id="no-travel-miles-first",
        ),
        pytest.param(
            route([LOW, HIGH, HIGH, LOW], 50, 1 * HOUR),  # 0 Severe, 100 High
            route([SEV, LOW, LOW, LOW], 50, 9 * HOUR),  # 25 Severe
            id="then-severe-miles",
        ),
        pytest.param(
            route([MOD, MOD, MOD, MOD], 50, 9 * HOUR),  # 0 High, avg 1.0
            route([HIGH, LOW, LOW, LOW], 50, 1 * HOUR),  # 25 High, avg 0.33
            id="then-high-miles",
        ),
        pytest.param(
            route([LOW, MOD, LOW, LOW], 50, 9 * HOUR),  # avg 0.33
            route([LOW, MOD, MOD, LOW], 50, 1 * HOUR),  # avg 0.67
            id="then-average-risk",
        ),
        pytest.param(
            route([LOW, MOD, LOW, LOW], 50, 5 * HOUR),
            route([LOW, LOW, MOD, LOW], 50, 6 * HOUR),  # same avg, slower
            id="then-travel-time",
        ),
        pytest.param(
            route([LOW, LOW, LOW], 50, 9 * HOUR),  # avg 0.0
            route([UNK, UNK, UNK], 50, 1 * HOUR),  # avg unknown
            id="unknown-average-ranks-last",
        ),
    ],
)
def test_ranking_criteria_in_order(better: RouteToRank, worse: RouteToRank) -> None:
    for routes in ([better, worse], [worse, better]):
        ranking = rank_routes(routes)
        assert routes[ranking.routes[0].input_index] is better


def test_full_tie_keeps_input_order() -> None:
    first = route([LOW, MOD, LOW], 50, 5 * HOUR)
    second = route([LOW, MOD, LOW], 50, 5 * HOUR)
    ranking = rank_routes([first, second])
    assert [r.input_index for r in ranking.routes] == [0, 1]
    assert ranking.recommendation.reason == "Ties Route B on every measure."


def test_rank_routes_needs_a_route() -> None:
    with pytest.raises(ValueError, match="at least one route"):
        rank_routes([])


# --- RC-6: incomplete routes rank after complete ones -------------------------------


def test_incomplete_route_without_no_travel_beats_complete_route_with_it() -> None:
    # PRD section 6: RC-4 step 1 (No Travel) comes before step 2 (missing data).
    incomplete = route([LOW, UNK, LOW], 50, 6 * HOUR)  # 50 unknown miles, no No Travel
    complete = route([LOW, NT, LOW], 50, 5 * HOUR)  # 50 No Travel miles
    for routes in ([complete, incomplete], [incomplete, complete]):
        ranking = rank_routes(routes)
        assert routes[ranking.routes[0].input_index] is incomplete
        assert ranking.routes[1].summary.no_travel_mi == 50
        assert ranking.recommendation.do_not_travel is False
        assert ranking.recommendation.route_id == "A"
        assert ranking.recommendation.reason == (
            "Avoids No Travel conditions (Route B has a No Travel checkpoint), but 1 h longer."
        )


def test_complete_route_with_severe_miles_beats_incomplete_route_without() -> None:
    complete = route([SEV, LOW], 20, 5 * HOUR)  # 10 Severe miles
    incomplete = route([LOW, UNK, LOW], 50, 3 * HOUR)  # 0 Severe miles, one unknown
    for routes in ([complete, incomplete], [incomplete, complete]):
        ranking = rank_routes(routes)
        assert routes[ranking.routes[0].input_index] is complete
        assert ranking.routes[0].summary.severe_mi == 10
        assert ranking.routes[1].summary.severe_mi == 0
        assert ranking.routes[1].summary.incomplete is True
        assert ranking.warnings == ()
        assert ranking.recommendation.route_id == "A"
        assert ranking.recommendation.reason == (
            "Complete weather data (Route B has checkpoints with no forecast), but 2 h longer."
        )


def test_each_group_is_ordered_by_rc4() -> None:
    routes = [
        route([LOW, UNK, LOW], 50, 1 * HOUR),  # 0: incomplete, clean
        route([LOW, HIGH, LOW], 50, 2 * HOUR),  # 1: complete, 50 High
        route([SEV, UNK, LOW], 50, 1 * HOUR),  # 2: incomplete, 25 Severe
        route([LOW, MOD, LOW], 50, 9 * HOUR),  # 3: complete, 0 High
    ]
    ranking = rank_routes(routes)
    assert [r.input_index for r in ranking.routes] == [3, 1, 0, 2]
    assert [r.summary.incomplete for r in ranking.routes] == [False, False, True, True]
    assert ranking.warnings == ()


def test_all_incomplete_ranks_by_rc4_and_warns() -> None:
    routes = [
        route([SEV, UNK, LOW], 50, 1 * HOUR),  # 25 Severe
        route([LOW, UNK, HIGH], 50, 9 * HOUR),  # 0 Severe, 25 High
        route([UNK, UNK, UNK], 50, 1 * HOUR),  # nothing known: 100 unknown miles
    ]
    ranking = rank_routes(routes)
    # RC-6: fewest unknown miles first. Routes 0 and 1 tie at 50, so RC-4 orders them; the
    # all-unknown route ranks last despite having 0 Severe and 0 High miles.
    assert [r.input_index for r in ranking.routes] == [1, 0, 2]
    assert ranking.warnings == (ALL_INCOMPLETE_WARNING,)
    assert ALL_INCOMPLETE_WARNING == (
        "Every route has missing weather data; ranking may be incomplete."
    )
    assert ranking.recommendation.route_id == "A"
    assert ranking.recommendation.reason == (
        "Fewer Severe miles than Route B (0 vs 25), but 8 h longer."
    )


def test_incomplete_routes_differing_only_in_unknown_miles() -> None:
    fewer_unknown = route([UNK, LOW, LOW, LOW], 50, 5 * HOUR)  # 25 unknown miles
    more_unknown = route([LOW, UNK, LOW, LOW], 50, 5 * HOUR)  # 50 unknown miles
    for routes in ([fewer_unknown, more_unknown], [more_unknown, fewer_unknown]):
        ranking = rank_routes(routes)
        assert routes[ranking.routes[0].input_index] is fewer_unknown
        assert [r.summary.unknown_mi for r in ranking.routes] == [25, 50]
        assert ranking.recommendation.reason == (
            "Fewer miles with no forecast than Route B (25 vs 50)."
        )


def test_unknown_miles_outrank_rc4_among_incomplete_routes() -> None:
    severe_but_better_known = route([SEV, LOW, UNK], 50, 5 * HOUR)  # 25 Severe, 25 unknown
    clean_but_less_known = route([LOW, UNK, LOW], 50, 5 * HOUR)  # 0 Severe, 50 unknown
    ranking = rank_routes([clean_but_less_known, severe_but_better_known])
    assert [r.input_index for r in ranking.routes] == [1, 0]


def test_single_incomplete_route_warns() -> None:
    ranking = rank_routes([route([LOW, UNK], 50, HOUR)])
    assert ranking.warnings == (ALL_INCOMPLETE_WARNING,)


def test_complete_routes_have_no_warning() -> None:
    assert rank_routes([route([LOW, LOW], 50, HOUR)]).warnings == ()


# --- RC-5: do not travel ------------------------------------------------------------


def test_every_route_with_no_travel_miles_means_do_not_travel() -> None:
    routes = [
        route([LOW, NT, LOW], 50, 5 * HOUR),  # 50 NT
        route([NT, LOW, LOW], 50, 6 * HOUR),  # 25 NT
        route([LOW, LOW, NT], 50, 4 * HOUR),  # 25 NT, faster
    ]
    ranking = rank_routes(routes)

    assert ranking.recommendation.do_not_travel is True
    assert ranking.recommendation.route_id is None
    assert ranking.recommendation.reason == (
        "Every route crosses No Travel conditions; the least affected is Route A (25 mi)."
    )
    # Routes are still returned and ranked.
    assert [r.input_index for r in ranking.routes] == [2, 1, 0]
    assert [r.rank for r in ranking.routes] == [1, 2, 3]


def test_single_route_with_no_travel_miles_means_do_not_travel() -> None:
    ranking = rank_routes([route([LOW, NT, LOW], 50, 5 * HOUR)])
    assert ranking.recommendation.do_not_travel is True
    assert ranking.recommendation.route_id is None
    assert ranking.recommendation.reason == "Route A crosses 50 miles of No Travel conditions."


def test_one_clear_route_is_recommended_even_if_others_have_no_travel() -> None:
    ranking = rank_routes(
        [
            route([LOW, NT, LOW], 50, 3 * HOUR),
            route([LOW, SEV, LOW], 50, 8 * HOUR),
        ]
    )
    assert ranking.recommendation.do_not_travel is False
    assert ranking.recommendation.route_id == "A"
    assert ranking.routes[0].input_index == 1


def test_fewer_no_travel_miles_outrank_completeness() -> None:
    # RC-4 step 1 comes before step 2: known danger outranks missing data.
    ranking = rank_routes(
        [
            route([LOW, NT, LOW], 50, 5 * HOUR),  # complete, 50 NT
            route([NT, UNK, LOW], 50, 5 * HOUR),  # incomplete, 25 NT
        ]
    )
    assert ranking.routes[0].input_index == 1
    assert ranking.recommendation.do_not_travel is True
    assert ranking.recommendation.reason == (
        "Every route crosses No Travel conditions; the least affected is Route A (25 mi)."
    )


def test_tiny_no_travel_checkpoint_blocks_a_recommendation() -> None:
    # PRD section 6: a No Travel checkpoint covering under 0.05 mi still counts (RC-5).
    ranking = rank_routes([tiny_no_travel_route(4 * HOUR), route([LOW, NT, LOW], 50, 5 * HOUR)])
    assert ranking.routes[0].input_index == 0  # fewest No Travel miles
    assert ranking.recommendation.do_not_travel is True
    assert ranking.recommendation.route_id is None
    assert ranking.recommendation.reason == (
        "Every route crosses No Travel conditions; the least affected is Route A (under 0.1 mi)."
    )


def test_tiny_no_travel_checkpoint_ranks_below_a_route_without_one() -> None:
    clean_but_severe = route([SEV, SEV, LOW], 50, 9 * HOUR)
    ranking = rank_routes([tiny_no_travel_route(HOUR), clean_but_severe])
    assert ranking.routes[0].input_index == 1
    assert ranking.recommendation.do_not_travel is False


def test_unknown_only_route_does_not_trigger_do_not_travel() -> None:
    ranking = rank_routes([route([UNK, UNK, UNK], 50, 5 * HOUR)])
    assert ranking.recommendation.do_not_travel is False
    assert ranking.routes[0].summary.incomplete is True


# --- RC-7: reason -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("routes", "reason"),
    [
        pytest.param(
            [route([LOW, LOW], 50, 7 * HOUR), route([NT, LOW], 50, 5 * HOUR)],
            "Avoids No Travel conditions (Route B has a No Travel checkpoint), but 2 h longer.",
            id="no-travel-slower",
        ),
        pytest.param(
            [route([LOW, HIGH, LOW], 50, 7 * HOUR), route([SEV, LOW, LOW], 50, 5 * HOUR + 600)],
            "Fewer Severe miles than Route B (0 vs 25), but 1 h 50 m longer.",
            id="severe-slower-matches-prd-example",
        ),
        pytest.param(
            [route([HIGH, LOW], 50, 5 * HOUR), route([HIGH, HIGH], 50, 6 * HOUR)],
            "Fewer High miles than Route B (25 vs 50).",
            id="high-faster-no-time-clause",
        ),
        pytest.param(
            [route([LOW, MOD, LOW], 50, 5 * HOUR + 1800), route([MOD, MOD, LOW], 50, 5 * HOUR)],
            "Lower average risk than Route B (0.50 vs 0.75), but 30 m longer.",
            id="average-risk",
        ),
        pytest.param(
            [route([LOW, LOW], 50, 5 * HOUR), route([LOW, LOW], 50, 6 * HOUR + 900)],
            "Faster than Route B (5 h vs 6 h 15 m).",
            id="travel-time",
        ),
        pytest.param(
            [route([LOW, LOW], 50, 5 * HOUR)],
            "Only one route was found.",
            id="single-route",
        ),
    ],
)
def test_recommendation_reason(routes: list[RouteToRank], reason: str) -> None:
    assert rank_routes(routes).recommendation.reason == reason


def test_reason_compares_with_runner_up_only_when_a_third_route_is_faster() -> None:
    winner = route([LOW, LOW], 50, 8 * HOUR + 4 * 60)
    runner_up = route([LOW, LOW], 50, 10 * HOUR + 7 * 60)
    fastest_but_severe = route([SEV, LOW], 50, 6 * HOUR)
    ranking = rank_routes([fastest_but_severe, runner_up, winner])
    assert [r.input_index for r in ranking.routes] == [2, 1, 0]
    # Route C is the fastest, so the reason must not claim the winner is.
    assert ranking.recommendation.reason == "Faster than Route B (8 h 4 m vs 10 h 7 m)."


def test_reason_names_no_superlative_when_a_third_route_has_fewer_high_miles() -> None:
    winner = route([HIGH, LOW, LOW], 50, 5 * HOUR)  # 25 High (an end covers half)
    runner_up = route([HIGH, HIGH, LOW], 50, 5 * HOUR)  # 75 High
    fewest_high_but_severe = route([SEV, LOW, LOW], 50, 5 * HOUR)  # 0 High, 25 Severe
    ranking = rank_routes([fewest_high_but_severe, runner_up, winner])
    assert [r.input_index for r in ranking.routes] == [2, 1, 0]
    assert ranking.recommendation.reason == "Fewer High miles than Route B (25 vs 75)."
