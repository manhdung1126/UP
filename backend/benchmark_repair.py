"""Reproducible short repair audit with an independent small-grid oracle.

Default budget: about 20 seconds, one solver thread, three serial 5-second cases.
The grid oracle is exact only on its 15-minute synthetic grid, not continuous
real-life schedules. This does not reproduce the historical prototype protocol.
"""

import argparse
import hashlib
import json
import math
import os
import platform
import random
import statistics
import time
from datetime import UTC, datetime, timedelta
from itertools import product
from pathlib import Path

from app.repair import Activity, Variant, solve

BASE = datetime(2026, 12, 14, tzinfo=UTC)
STRATEGIES = {
    "selective": ("selective",),
    "full": ("full",),
    "hybrid": ("selective", "full"),
}


def at(minutes):
    return BASE + timedelta(minutes=minutes)


def fixtures(count=48, seed=20261214):
    rng = random.Random(seed)
    windows = [
        [(at(0), at(120))],
        [(at(0), at(45)), (at(75), at(120))],
        [(at(15), at(90))],
        [(at(0), at(30)), (at(45), at(75)), (at(90), at(120))],
    ]
    cases = []
    for n in range(count):
        activities = []
        for i in range(1 + n % 3):
            start, minutes = rng.choice([15, 30, 60, 75]), rng.choice([15, 30, 45])
            variants = [Variant("keep", minutes, 0, {})]
            if minutes > 15 and rng.choice([False, True]):
                variants.append(Variant("short", 15, 1, {}))
            if rng.randrange(5) == 0:
                variants.append(Variant("skip", 0, 3, {}))
            key = ("workout" if i == 0 else "meal") + f":{i}"
            activities.append(
                Activity(
                    key,
                    key.split(":")[0],
                    at(start),
                    at(start + minutes),
                    at(0),
                    at(rng.choice([90, 120])),
                    rng.randrange(5) != 0,
                    tuple(variants),
                )
            )
        fixed = rng.choice(
            [[], [(at(30), at(60))], [(at(0), at(15)), (at(75), at(90))]]
        )
        cases.append((f"seeded-{n:03}", activities, rng.choice(windows), fixed))
    a = Activity(
        "workout:a",
        "workout",
        at(30),
        at(60),
        at(0),
        at(120),
        True,
        (Variant("keep", 30, 0, {}),),
    )
    b = Activity(
        "meal:b",
        "meal",
        at(60),
        at(90),
        at(0),
        at(120),
        True,
        (Variant("keep", 30, 0, {}),),
    )
    cases.extend(
        [
            ("adjacent-boundaries", [a, b], [(at(0), at(120))], [(at(0), at(30))]),
            ("no-availability", [a], [], []),
            (
                "fixed-conflict",
                [a],
                [(at(0), at(120))],
                [(at(0), at(60)), (at(30), at(90))],
            ),
            ("fragmented-window", [a], [(at(0), at(15)), (at(60), at(75))], []),
            (
                "immovable-conflict",
                [
                    Activity(
                        a.key,
                        a.kind,
                        a.start,
                        a.end,
                        a.earliest,
                        a.deadline,
                        False,
                        a.variants,
                    )
                ],
                [(at(0), at(120))],
                [(at(30), at(60))],
            ),
            (
                "short-and-skip-permitted",
                [
                    Activity(
                        a.key,
                        a.kind,
                        a.start,
                        a.end,
                        a.earliest,
                        a.deadline,
                        True,
                        (
                            Variant("keep", 30, 0, {}),
                            Variant("short", 15, 1, {}),
                            Variant("skip", 0, 3, {}),
                        ),
                    )
                ],
                [(at(0), at(15))],
                [],
            ),
        ]
    )
    return cases


def intersects(left, right):
    return left[0] < right[1] and right[0] < left[1]


def rank(score, mode):
    penalty, changed, shift = score
    return score if mode == "preserve_goals" else (changed, shift, penalty)


def oracle(activities, windows, fixed, mode):
    if any(
        intersects(left, right)
        for i, left in enumerate(fixed)
        for right in fixed[i + 1 :]
    ):
        return None
    choices = []
    for a in activities:
        slots = []
        for v in a.variants:
            if v.minutes == 0:
                slots.append((v, a.start))
                continue
            for minute in range(0, 121, 15):
                start = at(minute)
                end = start + timedelta(minutes=v.minutes)
                if not a.movable and start != a.start:
                    continue
                if (
                    a.earliest <= start < end <= a.deadline
                    and any(left <= start < end <= right for left, right in windows)
                    and not any(intersects((start, end), f) for f in fixed)
                ):
                    slots.append((v, start))
        choices.append(slots)
    best = None
    for assigned in product(*choices):
        spans = [
            (start, start + timedelta(minutes=v.minutes))
            for v, start in assigned
            if v.minutes
        ]
        if any(
            intersects(left, right)
            for i, left in enumerate(spans)
            for right in spans[i + 1 :]
        ):
            continue
        score = (
            sum(v.penalty for v, start in assigned),
            sum(
                v.key != "keep" or start != a.start
                for a, (v, start) in zip(activities, assigned)
            ),
            sum(
                abs((start - a.start).total_seconds()) / 60
                for a, (v, start) in zip(activities, assigned)
                if v.minutes
            ),
        )
        if best is None or rank(score, mode) < rank(best, mode):
            best = score
    return best


def valid(candidate, activities, windows, fixed):
    rows = candidate["rows"]
    originals = {a.key: a for a in activities}
    if len(rows) != len(activities) or {a.key for a, v, start in rows} != {
        a.key for a in activities
    }:
        return False
    if any(
        intersects(left, right)
        for i, left in enumerate(fixed)
        for right in fixed[i + 1 :]
    ):
        return False
    busy = list(fixed)
    for returned, v, start in rows:
        a = originals[returned.key]
        if returned != a:
            return False
        if v not in a.variants or not a.movable and start != a.start:
            return False
        if not v.minutes:
            continue
        end = start + timedelta(minutes=v.minutes)
        if not (a.earliest <= start < end <= a.deadline) or not any(
            left <= start < end <= right for left, right in windows
        ):
            return False
        if any(intersects((start, end), other) for other in busy):
            return False
        busy.append((start, end))
    expected_score = (
        sum(v.penalty for a, v, start in rows),
        sum(v.key != "keep" or start != a.start for a, v, start in rows),
        sum(
            abs((start - a.start).total_seconds()) / 60
            for a, v, start in rows
            if v.minutes
        ),
    )
    return expected_score == tuple(
        candidate[k] for k in ["goalPenalty", "changedBlocks", "shiftMinutes"]
    )


def audit(cases):
    records = []
    for name, activities, windows, fixed in cases:
        for mode in ["preserve_goals", "minimize_changes"]:
            exact = oracle(activities, windows, fixed, mode)
            row = {
                "case": name,
                "mode": mode,
                "activities": len(activities),
                "oracleGridFeasible": exact is not None,
                "oracleGridBestScore": exact,
                "strategies": {},
            }
            for label, strategies in STRATEGIES.items():
                candidates, attempts = solve(
                    activities, windows, fixed, mode, strategies=strategies
                )
                if attempts > (27 if label != "hybrid" else 54):
                    raise AssertionError("Placement bound exceeded.")
                invalid = sum(
                    not valid(c, activities, windows, fixed) for c in candidates
                )
                if invalid:
                    raise AssertionError(f"Invalid candidate: {name}/{label}")
                score = (
                    None
                    if not candidates
                    else tuple(
                        candidates[0][k]
                        for k in ["goalPenalty", "changedBlocks", "shiftMinutes"]
                    )
                )
                row["strategies"][label] = {
                    "found": bool(candidates),
                    "score": score,
                    "placements": attempts,
                    "invalid": invalid,
                    "gridOptimal": score is not None
                    and exact is not None
                    and rank(score, mode) == rank(exact, mode),
                }
            records.append(row)
    summary = {}
    for label in STRATEGIES:
        summary[label] = {
            "evaluations": len(records),
            "found": sum(r["strategies"][label]["found"] for r in records),
            "gridFeasible": sum(r["oracleGridFeasible"] for r in records),
            "gridOptimal": sum(r["strategies"][label]["gridOptimal"] for r in records),
            "missesVersusGrid": sum(
                r["oracleGridFeasible"] and not r["strategies"][label]["found"]
                for r in records
            ),
            "invalid": 0,
        }
    return {"summary": summary, "cases": records}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, choices=range(5, 31), default=5)
    parser.add_argument("--cases", type=int, choices=range(12, 121), default=48)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    os.nice(10)
    print(
        f"Estimated budget: {3 * args.seconds + 6}s, 3 serial strategies; oracle uses a bounded 15-minute grid.",
        flush=True,
    )
    cases = fixtures(args.cases)
    result = audit(cases)
    timings = {}
    for label, strategies in STRATEGIES.items():
        samples = []
        started = time.perf_counter()
        while time.perf_counter() - started < args.seconds:
            for name, activities, windows, fixed in cases:
                tick = time.perf_counter()
                solve(activities, windows, fixed, strategies=strategies)
                samples.append((time.perf_counter() - tick) * 1000)
        ordered = sorted(samples)
        timings[label] = {
            "samples": len(samples),
            "seconds": round(time.perf_counter() - started, 3),
            "p50Ms": round(statistics.median(samples), 4),
            "p95Ms": round(ordered[math.ceil(len(samples) * 0.95) - 1], 4),
        }
    output = {
        "protocol": "UP new synthetic repair audit v1; not historical reproduction",
        "seed": 20261214,
        "scenarioCount": len(cases),
        "modesPerScenario": 2,
        "gridMinutes": 15,
        "horizonMinutes": 120,
        "repetitions": 1,
        "solverThreads": 1,
        "platform": platform.platform(),
        "sourceSha256": hashlib.sha256(
            (Path(__file__).parent / "app/repair.py").read_bytes()
        ).hexdigest(),
        "audit": result,
        "timings": timings,
        "limits": "Grid optimality is only for these synthetic grid cases. No continuous optimality, production capacity, or user-effectiveness claim.",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, indent=2) + "\n")
    print(
        json.dumps(
            {
                "scenarioCount": len(cases),
                "summary": result["summary"],
                "timings": timings,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
