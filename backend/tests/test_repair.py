from datetime import UTC, datetime, timedelta
from itertools import product

import pytest
from app.repair import Activity, Variant, inside, merge_windows, overlaps, solve

BASE = datetime(2026, 12, 14, tzinfo=UTC)


def at(minutes):
    return BASE + timedelta(minutes=minutes)


def activity(
    key="workout:a", start=60, minutes=75, movable=True, variants=None, deadline=240
):
    return Activity(
        key,
        key.split(":")[0],
        at(start),
        at(start + minutes),
        at(0),
        at(deadline),
        movable,
        tuple(variants or [Variant("keep", minutes, 0, {})]),
    )


def assert_valid(candidates, availability, fixed):
    for c in candidates:
        intervals = list(fixed)
        assert 1 <= len(c["rows"]) <= 3
        for a, v, start in c["rows"]:
            if not v.minutes:
                continue
            interval = (start, start + timedelta(minutes=v.minutes))
            assert a.earliest <= interval[0] < interval[1] <= a.deadline
            assert inside(interval, availability)
            assert not any(overlaps(interval, b) for b in intervals)
            intervals.append(interval)


def test_half_open_adjacency_is_valid_and_original_is_preserved():
    fixed = [(at(0), at(60))]
    windows = [(at(0), at(240))]
    result, tries = solve([activity()], windows, fixed)
    assert result[0]["changedBlocks"] == 0 and tries == 2
    assert_valid(result, windows, fixed)


def test_clamp_finds_continuous_nearest_gap_without_grid_rounding():
    fixed = [(at(60), at(160))]
    windows = [(at(0), at(240))]
    result, _ = solve([activity()], windows, fixed)
    assert result[0]["rows"][0][2] == at(160)
    assert_valid(result, windows, fixed)


def test_fragmented_windows_cannot_be_combined_into_one_activity():
    result, _ = solve([activity(minutes=75)], [(at(0), at(40)), (at(100), at(140))], [])
    assert result == []


def test_movement_requires_explicit_permission():
    assert (
        solve([activity(movable=False)], [(at(0), at(240))], [(at(60), at(160))])[0]
        == []
    )


def test_skip_appears_only_when_a_skip_variant_is_supplied():
    variants = [Variant("keep", 75, 0, {}), Variant("skip", 0, 3, {})]
    result, _ = solve(
        [activity(variants=variants)], [(at(0), at(240))], [(at(0), at(240))]
    )
    assert result[0]["rows"][0][1].key == "skip"
    assert solve([activity()], [(at(0), at(240))], [(at(0), at(240))])[0] == []


def test_multi_domain_short_and_quick_meal_are_required_together():
    workout = activity(
        variants=[Variant("keep", 75, 0, {}), Variant("short", 35, 1, {})], deadline=195
    )
    meal = activity(
        "meal:b",
        start=120,
        minutes=30,
        variants=[Variant("keep", 30, 0, {}), Variant("quick", 10, 1, {})],
        deadline=195,
    )
    windows = [(at(45), at(195))]
    fixed = [(at(60), at(150))]
    result, tries = solve([workout, meal], windows, fixed)
    assert tries == 8
    assert {v.key for a, v, start in result[0]["rows"]} == {"short", "quick"}
    assert_valid(result, windows, fixed)


def test_maximum_search_has_exactly_54_placements():
    variants = [
        Variant("keep", 30, 0, {}),
        Variant("short", 20, 1, {}),
        Variant("skip", 0, 3, {}),
    ]
    activities = [
        activity(f"workout:{i}", start=i * 60, minutes=30, variants=variants)
        for i in range(3)
    ]
    result, tries = solve(activities, [(at(0), at(240))], [])
    assert tries == 54
    assert_valid(result, [(at(0), at(240))], [])


def test_bound_is_enforced_before_search():
    with pytest.raises(ValueError):
        solve([activity(str(i)) for i in range(4)], [(at(0), at(240))], [])
    with pytest.raises(ValueError):
        solve(
            [activity(variants=[Variant(str(i), 30, 0, {}) for i in range(4)])],
            [(at(0), at(240))],
            [],
        )


def test_fixed_conflicts_are_never_repaired_or_silently_ignored():
    assert solve(
        [activity()], [(at(0), at(240))], [(at(0), at(60)), (at(30), at(90))]
    ) == ([], 0)


def test_deadline_is_hard_even_if_later_time_exists():
    assert solve([activity(deadline=100)], [(at(110), at(240))], [])[0] == []


def test_overlapping_availability_is_merged_and_adjacency_allowed():
    assert merge_windows([(at(10), at(40)), (at(30), at(60)), (at(60), at(80))]) == [
        (at(10), at(80))
    ]


def test_ranking_prefers_preserving_goals_over_smaller_shift():
    a = activity(
        start=60, variants=[Variant("keep", 75, 0, {}), Variant("short", 30, 1, {})]
    )
    windows = [(at(0), at(240))]
    fixed = [(at(90), at(120))]
    preserve, _ = solve([a], windows, fixed, "preserve_goals")
    minimal, _ = solve([a], windows, fixed, "minimize_changes")
    assert preserve[0]["goalPenalty"] == 0
    assert minimal[0]["shiftMinutes"] == 0 and minimal[0]["goalPenalty"] == 1
    assert_valid(preserve, windows, fixed)
    assert_valid(minimal, windows, fixed)


def test_deterministic_output_and_duplicate_strategies_do_not_duplicate_options():
    a = activity()
    windows = [(at(0), at(240))]
    first = solve([a], windows, [])
    assert first == solve([a], windows, []) and len(first[0]) == 1


def test_small_integer_grid_oracle_checks_no_invalid_solution():
    # A tiny independent enumeration checks soundness, not a claim of optimality
    # or reproduction of the historical 240-case prototype benchmark.
    for busy_start, duration in product([0, 30, 60, 90], [15, 30, 45]):
        a = activity(start=30, minutes=duration, deadline=120)
        fixed = [(at(busy_start), at(busy_start + 30))]
        windows = [(at(0), at(120))]
        result, _ = solve([a], windows, fixed)
        oracle = [
            x
            for x in range(121 - duration)
            if not overlaps((at(x), at(x + duration)), fixed[0])
        ]
        assert bool(result) == bool(oracle)
        assert_valid(result, windows, fixed)
