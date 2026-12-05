"""Route summaries, ranking and the recommendation reason (PRD 4.5, RC-1..RC-7)."""

import math
from collections.abc import Sequence
from itertools import pairwise
from string import ascii_uppercase

from trips.domain.risk import risk_score
from trips.domain.types import (
    Checkpoint,
    RankedRoute,
    Ranking,
    Recommendation,
    RiskLevel,
    RouteSummary,
    RouteToRank,
)

MILE_DECIMALS = 1
AVG_RISK_DECIMALS = 2

ALL_INCOMPLETE_WARNING = "Every route has missing weather data; ranking may be incomplete."


def coverage_miles(miles: Sequence[float], distance_mi: float) -> list[float]:
    """Road length each checkpoint stands for: halfway to each neighbour (RC-1).

    The first checkpoint covers from the origin, the last up to the destination, so the
    result always sums to `distance_mi`.
    """
    if len(miles) < 2:
        raise ValueError("A route needs at least an origin and a destination checkpoint.")
    if miles[0] != 0:
        raise ValueError(f"The first checkpoint must be at mile 0, got {miles[0]!r}.")
    if not math.isclose(miles[-1], distance_mi, abs_tol=1e-6):
        raise ValueError(f"The last checkpoint must be at {distance_mi!r}, got {miles[-1]!r}.")
    if any(later <= earlier for earlier, later in pairwise(miles)):
        raise ValueError("Checkpoint miles must be strictly increasing.")

    edges = [0.0, *((a + b) / 2 for a, b in pairwise(miles)), distance_mi]
    return [end - start for start, end in pairwise(edges)]


def summarize_route(checkpoints: Sequence[Checkpoint], distance_mi: float) -> RouteSummary:
    """RC-2, RC-3, RC-6. Unknown checkpoints add no risk miles and are left out of avg_risk."""
    covered = coverage_miles([cp.mile for cp in checkpoints], distance_mi)

    miles_at = dict.fromkeys(RiskLevel, 0.0)
    weighted_score = 0.0
    known_miles = 0.0
    worst_index: int | None = None
    worst_score = -1

    for index, (checkpoint, length) in enumerate(zip(checkpoints, covered, strict=True)):
        level = checkpoint.risk.level
        miles_at[level] += length
        score = risk_score(level)
        if score is None:
            continue
        weighted_score += score * length
        known_miles += length
        if score > worst_score:  # strict: ties keep the earliest mile
            worst_score, worst_index = score, index

    avg_risk = round(weighted_score / known_miles, AVG_RISK_DECIMALS) if known_miles else None
    return RouteSummary(
        no_travel_mi=round(miles_at[RiskLevel.NO_TRAVEL], MILE_DECIMALS),
        severe_mi=round(miles_at[RiskLevel.SEVERE], MILE_DECIMALS),
        high_mi=round(miles_at[RiskLevel.HIGH], MILE_DECIMALS),
        unknown_mi=round(miles_at[RiskLevel.UNKNOWN], MILE_DECIMALS),
        avg_risk=avg_risk,
        has_no_travel=any(cp.risk.level is RiskLevel.NO_TRAVEL for cp in checkpoints),
        incomplete=any(cp.risk.level is RiskLevel.UNKNOWN for cp in checkpoints),
        worst_checkpoint_index=worst_index,
    )


def _format_miles(miles: float) -> str:
    return f"{miles:.1f}".removesuffix(".0")


def _format_no_travel_miles(miles: float) -> str:
    # has_no_travel can be true while the rounded total is 0 (RC-6).
    return _format_miles(miles) if miles > 0 else "under 0.1"


def _format_duration(seconds: int) -> str:
    hours, minutes = divmod(round(seconds / 60), 60)
    if not hours:
        return f"{minutes} m"
    return f"{hours} h {minutes} m" if minutes else f"{hours} h"


def _rank_key(s: RouteSummary, duration_s: int) -> tuple[float, ...]:
    """RC-4 steps 1-6, in order. Lower sorts first."""
    # Only an all-unknown route has no average; step 2 already ranks it below known routes.
    avg_risk = math.inf if s.avg_risk is None else s.avg_risk
    return (
        s.has_no_travel,
        s.no_travel_mi,
        s.incomplete,
        s.unknown_mi,
        s.severe_mi,
        s.high_mi,
        avg_risk,
        duration_s,
    )


def _deciding_reason(best: RankedRoute, other: RankedRoute) -> tuple[str, bool] | None:
    """Why `best` ranks above `other`: (text, decided by travel time), or None on a full tie.

    RC-7: the text compares the two routes only, never claims "fewest" or "fastest": a
    route ranked lower can still beat the winner on a later measure.
    No Travel miles are never the deciding step here: when the best route has No Travel,
    every route does, and RC-5 replaces the recommendation.
    """
    b, o = best.summary, other.summary
    than = f"than Route {other.id}"
    if b.has_no_travel != o.has_no_travel:
        return f"Avoids No Travel conditions (Route {other.id} has a No Travel checkpoint)", False
    if b.incomplete != o.incomplete:
        return f"Complete weather data (Route {other.id} has checkpoints with no forecast)", False
    if b.unknown_mi != o.unknown_mi:
        text = f"{_format_miles(b.unknown_mi)} vs {_format_miles(o.unknown_mi)}"
        return f"Fewer miles with no forecast {than} ({text})", False
    if b.severe_mi != o.severe_mi:
        text = f"{_format_miles(b.severe_mi)} vs {_format_miles(o.severe_mi)}"
        return f"Fewer Severe miles {than} ({text})", False
    if b.high_mi != o.high_mi:
        text = f"{_format_miles(b.high_mi)} vs {_format_miles(o.high_mi)}"
        return f"Fewer High miles {than} ({text})", False
    if b.avg_risk != o.avg_risk:
        other_avg = "unknown" if o.avg_risk is None else f"{o.avg_risk:.2f}"
        return f"Lower average risk {than} ({b.avg_risk:.2f} vs {other_avg})", False
    if best.duration_s != other.duration_s:
        text = f"{_format_duration(best.duration_s)} vs {_format_duration(other.duration_s)}"
        return f"Faster {than} ({text})", True
    return None


def _recommend(ranked: Sequence[RankedRoute]) -> Recommendation:
    best = ranked[0]

    if best.summary.has_no_travel:  # RC-5: step 1 puts No Travel routes last, so all have it
        no_travel = _format_no_travel_miles(best.summary.no_travel_mi)
        if len(ranked) == 1:
            reason = f"Route {best.id} crosses {no_travel} miles of No Travel conditions."
        else:
            reason = (
                "Every route crosses No Travel conditions; "
                f"the least affected is Route {best.id} ({no_travel} mi)."
            )
        return Recommendation(route_id=None, do_not_travel=True, reason=reason)

    if len(ranked) == 1:
        return Recommendation(best.id, False, "Only one route was found.")

    runner_up = ranked[1]
    deciding = _deciding_reason(best, runner_up)
    if deciding is None:
        return Recommendation(best.id, False, f"Ties Route {runner_up.id} on every measure.")

    reason, decided_by_duration = deciding
    extra_s = best.duration_s - runner_up.duration_s
    if not decided_by_duration and round(extra_s / 60) > 0:
        reason += f", but {_format_duration(extra_s)} longer"
    return Recommendation(best.id, False, reason + ".")


def rank_routes(routes: Sequence[RouteToRank]) -> Ranking:
    """Summarise, rank (RC-4) and recommend (RC-5, RC-7). Full ties keep input order."""
    if not routes:
        raise ValueError("rank_routes needs at least one route.")

    summaries = [summarize_route(r.checkpoints, r.distance_mi) for r in routes]
    order = sorted(range(len(routes)), key=lambda i: _rank_key(summaries[i], routes[i].duration_s))
    ranked = tuple(
        RankedRoute(
            id=ascii_uppercase[position],
            rank=position + 1,
            input_index=index,
            duration_s=routes[index].duration_s,
            summary=summaries[index],
        )
        for position, index in enumerate(order)
    )
    warnings = (ALL_INCOMPLETE_WARNING,) if all(r.summary.incomplete for r in ranked) else ()
    return Ranking(routes=ranked, recommendation=_recommend(ranked), warnings=warnings)
