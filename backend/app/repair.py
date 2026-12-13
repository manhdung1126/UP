"""Bounded Selective Repair + Full Greedy; no database, threads or solver daemon.

At most 3 activities x 3 variants and two passes = 54 placements. A missing
solution means not found within these candidates, never a proof of infeasibility.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from itertools import product


@dataclass(frozen=True)
class Variant:
    key: str
    minutes: int
    penalty: int
    content: dict


@dataclass(frozen=True)
class Activity:
    key: str
    kind: str
    start: datetime
    end: datetime
    earliest: datetime
    deadline: datetime
    movable: bool
    variants: tuple[Variant, ...]


def overlaps(a, b):
    return a[0] < b[1] and a[1] > b[0]


def merge_windows(windows):
    result = []
    for at, end in sorted(windows):
        if at >= end:
            continue
        if result and at <= result[-1][1]:
            result[-1] = (result[-1][0], max(end, result[-1][1]))
        else:
            result.append((at, end))
    return result


def inside(interval, availability):
    return any(a <= interval[0] < interval[1] <= b for a, b in availability)


def free_gaps(availability, busy, earliest, deadline):
    result = []
    busy = merge_windows(busy)
    for at, end in availability:
        at, end = max(at, earliest), min(end, deadline)
        if at >= end:
            continue
        for left, right in busy:
            if right <= at:
                continue
            if left >= end:
                break
            if left > at:
                result.append((at, min(left, end)))
            at = max(at, right)
            if at >= end:
                break
        if at < end:
            result.append((at, end))
    return result


def slot(activity, variant, availability, busy):
    if variant.minutes == 0:
        return activity.start
    duration = timedelta(minutes=variant.minutes)
    options = []
    for left, right in free_gaps(
        availability, busy, activity.earliest, activity.deadline
    ):
        if right - left < duration:
            continue
        candidate = max(left, min(activity.start, right - duration))
        if not activity.movable and candidate != activity.start:
            continue
        options.append(candidate)
    return (
        min(options, key=lambda t: (abs((t - activity.start).total_seconds()), t))
        if options
        else None
    )


def solve(
    activities,
    availability,
    fixed,
    mode="preserve_goals",
    *,
    strategies=("selective", "full"),
):
    if (
        not strategies
        or len(set(strategies)) != len(strategies)
        or any(s not in {"selective", "full"} for s in strategies)
    ):
        raise ValueError("Unknown or duplicate repair strategy.")
    if not 1 <= len(activities) <= 3 or any(
        not 1 <= len(a.variants) <= 3 for a in activities
    ):
        raise ValueError("Repair bound exceeded.")
    availability = merge_windows(availability)
    if any(overlaps(a, b) for i, a in enumerate(fixed) for b in fixed[i + 1 :]):
        return [], 0
    candidates = {}
    attempts = 0
    for variants in product(*(a.variants for a in activities)):
        selected = dict(zip((a.key for a in activities), variants))
        for strategy in strategies:
            attempts += 1
            busy = list(fixed)
            assigned = {}
            if strategy == "selective":
                # Preserve only valid unchanged blocks. All other activities can
                # move; their previous intervals do not become artificial locks.
                for a in sorted(activities, key=lambda a: (a.start, a.key)):
                    v = selected[a.key]
                    if (
                        v.key == "keep"
                        and a.earliest <= a.start < a.end <= a.deadline
                        and inside((a.start, a.end), availability)
                        and not any(overlaps((a.start, a.end), b) for b in busy)
                    ):
                        assigned[a.key] = a.start
                        busy.append((a.start, a.end))
                order = sorted(activities, key=lambda a: (a.start, a.key))
            else:
                order = sorted(
                    activities,
                    key=lambda a: (
                        a.deadline,
                        0 if a.kind == "meal" else 1,
                        a.start,
                        a.key,
                    ),
                )
            for a in order:
                if a.key in assigned:
                    continue
                v = selected[a.key]
                at = slot(a, v, availability, busy)
                if at is None:
                    break
                assigned[a.key] = at
                if v.minutes:
                    busy.append((at, at + timedelta(minutes=v.minutes)))
            if len(assigned) != len(activities):
                continue
            rows = [(a, selected[a.key], assigned[a.key]) for a in activities]
            penalty = sum(v.penalty for a, v, at in rows)
            changed = sum(v.key != "keep" or at != a.start for a, v, at in rows)
            shift = sum(
                abs((at - a.start).total_seconds()) / 60
                for a, v, at in rows
                if v.minutes
            )
            signature = tuple((a.key, v.key, at.isoformat()) for a, v, at in rows)
            candidates[signature] = {
                "rows": rows,
                "goalPenalty": penalty,
                "changedBlocks": changed,
                "shiftMinutes": shift,
            }

    def rank(c, preference):
        score = (c["goalPenalty"], c["changedBlocks"], c["shiftMinutes"])
        return (
            score if preference == "preserve_goals" else (score[1], score[2], score[0])
        )

    ordered = sorted(
        candidates.values(),
        key=lambda c: (
            rank(c, mode),
            tuple((a.key, v.key, at.isoformat()) for a, v, at in c["rows"]),
        ),
    )
    if not ordered:
        return [], attempts
    result = [ordered[0]]
    opposite = min(
        ordered,
        key=lambda c: rank(
            c, "minimize_changes" if mode == "preserve_goals" else "preserve_goals"
        ),
    )
    if opposite is not result[0]:
        result.append(opposite)
    for candidate in ordered:
        if any(
            rank(candidate, "preserve_goals") == rank(r, "preserve_goals")
            for r in result
        ):
            continue
        dominated = any(
            all(
                x <= y
                for x, y in zip(
                    rank(other, "preserve_goals"), rank(candidate, "preserve_goals")
                )
            )
            and rank(other, "preserve_goals") != rank(candidate, "preserve_goals")
            for other in ordered
        )
        if not dominated:
            result.append(candidate)
        if len(result) == 3:
            break
    return result, attempts
