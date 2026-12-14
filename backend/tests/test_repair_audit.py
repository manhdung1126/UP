from dataclasses import replace

from app.repair import solve
from benchmark_repair import at, audit, fixtures, valid


def test_independent_grid_audit_checks_all_returned_candidates_and_both_preferences():
    result = audit(fixtures(count=12))
    summary = result["summary"]
    assert len(result["cases"]) == 36  # 18 cases including boundaries, two modes.
    assert 0 < summary["hybrid"]["gridFeasible"] < 36
    assert all(row["invalid"] == 0 for row in summary.values())
    assert summary["hybrid"]["found"] >= max(
        summary[k]["found"] for k in ["full", "selective"]
    )
    assert summary["hybrid"]["gridOptimal"] >= max(
        summary[k]["gridOptimal"] for k in ["full", "selective"]
    )


def test_independent_validator_rejects_false_scores_relaxed_inputs_and_fixed_conflicts():
    _, activities, windows, fixed = next(
        case for case in fixtures() if case[0] == "adjacent-boundaries"
    )
    candidate = solve(activities, windows, fixed)[0][0]
    assert valid(candidate, activities, windows, fixed)
    assert not valid(
        {**candidate, "goalPenalty": candidate["goalPenalty"] + 1},
        activities,
        windows,
        fixed,
    )
    changed = list(candidate["rows"])
    a, variant, start = changed[0]
    changed[0] = (replace(a, deadline=at(180)), variant, start)
    assert not valid({**candidate, "rows": changed}, activities, windows, fixed)
    assert not valid(
        candidate, activities, windows, [(at(90), at(120)), (at(105), at(120))]
    )
