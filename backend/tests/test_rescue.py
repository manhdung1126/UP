from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, time, timedelta
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from app import nutrition, repair
from app.common import Problem
from app.models import (
    MealLog,
    PlanningContext,
    RescueProposal,
    ResourceChange,
    WorkoutSet,
    now,
)
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session
from test_reusable import ROUTINE, TEMPLATE, other_auth


def golden(client, auth):
    day = now().astimezone(ZoneInfo("Asia/Ho_Chi_Minh")).date() + timedelta(days=1)

    def at(h, m=0):
        return datetime.combine(
            day, time(h, m), ZoneInfo("Asia/Ho_Chi_Minh")
        ).isoformat()

    profile = {
        "age": 21,
        "sex": "male",
        "heightCm": 172,
        "weightKg": 68,
        "activityLevel": "moderate",
        "goal": "maintain",
    }
    current = client.get("/api/v1/nutrition-profile", headers=auth)
    headers = (
        {**auth, "If-Match": current.headers["etag"]}
        if current.status_code == 200
        else auth
    )
    assert (
        client.put(
            "/api/v1/nutrition-profile", headers=headers, json=profile
        ).status_code
        == 200
    )
    r = client.post("/api/v1/workout-routines", headers=auth, json=ROUTINE)
    base = client.post(
        "/api/v1/meal-templates",
        headers=auth,
        json={**TEMPLATE, "estimatedCostVnd": 50000},
    )
    quick = client.post(
        "/api/v1/meal-templates",
        headers=auth,
        json={
            **TEMPLATE,
            "title": "Quick meal",
            "items": [{"foodId": TEMPLATE["items"][0]["foodId"], "servings": 0.5}],
            "estimatedDurationMinutes": 10,
            "estimatedCostVnd": 20000,
        },
    )
    w = client.post(
        r.headers["location"] + ":schedule",
        headers={**auth, "If-Match": '"1"'},
        json={"scheduledAt": at(17)},
    )
    m = client.post(
        base.headers["location"] + ":schedule",
        headers={**auth, "If-Match": '"1"'},
        json={"scheduledAt": at(18)},
    )
    e = client.post(
        "/api/v1/events",
        headers=auth,
        json={"title": "Fixed class", "startAt": at(17), "endAt": at(18, 30)},
    )
    assert w.status_code == m.status_code == e.status_code == 201
    body = {
        "activityIds": ["workout:" + w.json()["id"], "meal:" + m.json()["id"]],
        "availability": [{"startAt": at(16, 45), "endAt": at(19, 15)}],
        "allowMoveWorkout": True,
        "allowMoveMeal": True,
        "allowShortWorkout": True,
        "allowReplaceMeal": True,
        "mealTemplateIds": [quick.json()["id"]],
    }
    return body, w, m, e


def proposal(client, auth, body):
    r = client.post("/api/v1/rescue-proposals", headers=auth, json=body)
    assert r.status_code == 201, r.text
    assert r.json()["status"] == "ready" and r.json()["placementsTried"] <= 54
    return r


def test_permissions_require_explicit_booleans_and_apply_rejects_injected_actions(
    client, auth
):
    body, _, _, _ = golden(client, auth)
    assert (
        client.post(
            "/api/v1/rescue-proposals",
            headers=auth,
            json={**body, "allowSkipWorkout": "false"},
        ).status_code
        == 422
    )
    p = proposal(client, auth, body)
    response = client.post(
        p.headers["location"] + ":apply",
        headers={
            **auth,
            "If-Match": p.headers["etag"],
            "Idempotency-Key": "injected-actions",
        },
        json={"optionId": p.json()["proposal"]["options"][0]["id"], "actions": []},
    )
    assert response.status_code == 422


def apply(client, auth, p, key="rescue-apply", option=None, etag=None):
    return client.post(
        p.headers["location"] + ":apply",
        headers={**auth, "If-Match": etag or p.headers["etag"], "Idempotency-Key": key},
        json={"optionId": option or p.json()["proposal"]["options"][0]["id"]},
    )


def test_golden_atomic_apply_two_domains_preserves_fixed_and_actuals_and_replays(
    client, auth, db
):
    body, w, m, e = golden(client, auth)
    p = proposal(client, auth, body)
    stored = p.json()["proposal"]
    option = stored["options"][0]
    assert option["changedBlocks"] == 2
    meal_action = next(a for a in option["actions"] if a["kind"] == "meal")
    assert (
        meal_action["before"]["totalCaloriesKcal"] == 248
        and meal_action["after"]["totalCaloriesKcal"] == 83
    )
    assert {a["variant"].split(":")[0] for a in option["actions"]} == {
        "short",
        "template",
    }
    assert client.get(w.headers["location"], headers=auth).json()["version"] == 1
    result = apply(client, auth, p)
    assert result.status_code == 200, result.text
    assert result.json()["changedCount"] == 2
    workout = client.get(w.headers["location"], headers=auth).json()
    meal = client.get(m.headers["location"], headers=auth).json()
    assert (
        workout["estimatedDurationMinutes"] == 35
        and workout["plannedContent"]["exercises"][0]["sets"] == 2
    )
    assert (
        workout["status"] == "planned"
        and workout["sets"] == []
        and workout["startedAt"] is None
    )
    assert meal["estimatedDurationMinutes"] == 10 and meal["status"] == "planned"
    assert client.get(e.headers["location"], headers=auth).json()["version"] == 1
    assert db.scalar(select(func.count()).select_from(WorkoutSet)) == 0
    assert db.scalar(select(func.count()).select_from(MealLog)) == 0
    assert db.scalar(select(func.count()).select_from(ResourceChange)) == 2
    row = db.get(RescueProposal, UUID(stored["id"]))
    assert (
        db.get(PlanningContext, row.user_id).revision == stored["contextRevision"] + 1
    )
    assert (
        client.get(p.headers["location"], headers=auth).json()["options"]
        == stored["options"]
    )
    client.post("/api/v1/tasks", headers=auth, json={"title": "Later context"})
    repeated = apply(client, auth, p)
    assert (
        repeated.status_code == 200
        and repeated.json() == result.json()
        and repeated.headers["etag"] == result.headers["etag"]
    )
    assert apply(client, auth, p, etag='"2"').status_code == 422


def test_domain_failure_rolls_back_prior_domain_audit_proposal_and_revision(
    client, auth, db, monkeypatch
):
    body, w, m, _e = golden(client, auth)
    p = proposal(client, auth, body)

    def fail(*args, **kwargs):
        raise Problem(409, "Injected second domain failure")

    monkeypatch.setattr(nutrition, "apply_rescue", fail)
    result = apply(client, auth, p)
    assert result.status_code == 409
    assert client.get(w.headers["location"], headers=auth).json()["version"] == 1
    assert client.get(m.headers["location"], headers=auth).json()["version"] == 1
    saved = client.get(p.headers["location"], headers=auth).json()
    assert (
        saved["status"] == "draft" and saved["result"] is None and saved["version"] == 1
    )
    assert db.scalar(select(func.count()).select_from(ResourceChange)) == 0
    assert db.scalar(select(PlanningContext)).revision == saved["contextRevision"]


def test_stale_context_and_expiry_never_modify_domain(client, auth, db):
    body, w, _m, _e = golden(client, auth)
    p = proposal(client, auth, body)
    client.post("/api/v1/tasks", headers=auth, json={"title": "Context changed"})
    assert apply(client, auth, p).status_code == 409
    p = proposal(client, auth, body)
    row = db.get(RescueProposal, UUID(p.json()["proposal"]["id"]))
    row.expires_at = now() - timedelta(seconds=1)
    db.commit()
    assert apply(client, auth, p).status_code == 409
    assert client.get(w.headers["location"], headers=auth).json()["version"] == 1


def test_ownership_headers_option_validation_and_rejection(client, auth):
    body, _w, _m, _e = golden(client, auth)
    p = proposal(client, auth, body)
    path = p.headers["location"]
    valid = {"optionId": p.json()["proposal"]["options"][0]["id"]}
    assert (
        client.post(
            path + ":apply", headers={**auth, "Idempotency-Key": "x"}, json=valid
        ).status_code
        == 428
    )
    assert (
        client.post(
            path + ":apply", headers={**auth, "If-Match": '"1"'}, json=valid
        ).status_code
        == 400
    )
    assert apply(client, auth, p, etag='"0"').status_code == 412
    assert apply(client, auth, p, option=str(uuid4())).status_code == 422
    other = other_auth(client)
    assert client.get(path, headers=other).status_code == 404
    assert apply(client, other, p).status_code == 404
    assert (
        client.post("/api/v1/rescue-proposals", headers=other, json=body).status_code
        == 404
    )
    rejected = client.post(path + ":reject", headers={**auth, "If-Match": '"1"'})
    assert rejected.status_code == 200 and rejected.json()["status"] == "rejected"
    assert apply(client, auth, p, etag='"2"').status_code == 409


def test_permissions_are_never_implicitly_relaxed_and_missing_context_creates_no_draft(
    client, auth, db
):
    body, _w, _m, _e = golden(client, auth)
    restricted = {
        **body,
        "allowShortWorkout": False,
        "allowReplaceMeal": False,
        "mealTemplateIds": [],
    }
    result = client.post("/api/v1/rescue-proposals", headers=auth, json=restricted)
    assert result.status_code == 200 and result.json()["status"] == "no_solution"
    missing = client.post(
        "/api/v1/rescue-proposals", headers=auth, json={**body, "availability": []}
    )
    assert missing.status_code == 200 and missing.json()["status"] == "needs_context"
    assert "availability" in missing.json()["missingContext"]
    assert db.scalar(select(func.count()).select_from(RescueProposal)) == 0


def test_ongoing_unknown_end_and_unscheduled_deadline_require_context(client, auth):
    body, _w, _m, _e = golden(client, auth)
    task = client.post(
        "/api/v1/tasks",
        headers=auth,
        json={
            "title": "Deadline not scheduled",
            "dueAt": body["availability"][0]["endAt"],
            "estimateMinutes": 90,
        },
    )
    response = client.post("/api/v1/rescue-proposals", headers=auth, json=body)
    assert (
        response.json()["status"] == "needs_context"
        and "unscheduledDeadline" in response.json()["missingContext"]
    )
    client.patch(
        task.headers["location"],
        headers={**auth, "If-Match": '"1"'},
        json={"status": "done"},
    )
    client.post(
        "/api/v1/workout-sessions",
        headers=auth,
        json={
            "title": "Ongoing",
            "startedAt": (now() - timedelta(minutes=10)).isoformat(),
        },
    )
    response = client.post("/api/v1/rescue-proposals", headers=auth, json=body)
    assert (
        response.json()["status"] == "needs_context"
        and "workoutEnd" in response.json()["missingContext"]
    )


def test_budget_unknown_and_allergy_unknown_are_not_assumed_safe(client, auth):
    body, _w, _m, _e = golden(client, auth)
    # Known meal replacement cost above the explicit cap eliminates that variant.
    response = client.post(
        "/api/v1/rescue-proposals", headers=auth, json={**body, "maxMealCostVnd": 10000}
    )
    assert response.status_code == 200 and response.json()["status"] == "no_solution"
    profile = client.get("/api/v1/nutrition-profile", headers=auth)
    payload = {
        k: v for k, v in profile.json().items() if k not in {"version", "updatedAt"}
    }
    payload["allergies"] = ["peanut"]
    assert (
        client.put(
            "/api/v1/nutrition-profile",
            headers={**auth, "If-Match": profile.headers["etag"]},
            json=payload,
        ).status_code
        == 200
    )
    response = client.post("/api/v1/rescue-proposals", headers=auth, json=body)
    assert response.status_code == 200 and response.json()["status"] == "no_solution"


def test_snapshot_context_lock_is_released_during_pure_search(
    client, auth, engine, monkeypatch
):
    body, _w, _m, _e = golden(client, auth)
    original = repair.solve
    owner = UUID(client.get("/api/v1/users/me", headers=auth).json()["id"])

    def mutate(*args, **kwargs):
        result = original(*args, **kwargs)
        with Session(engine) as db, db.begin():
            db.execute(text("SET LOCAL lock_timeout='1000ms'"))
            row = db.get(PlanningContext, owner)
            row.revision += 1
        return result

    monkeypatch.setattr(repair, "solve", mutate)
    result = client.post("/api/v1/rescue-proposals", headers=auth, json=body)
    assert result.status_code == 409, result.text


def test_parallel_same_key_replays_one_atomic_apply(client, auth, db):
    body, _w, _m, _e = golden(client, auth)
    p = proposal(client, auth, body)
    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: apply(client, auth, p), range(2)))
    assert [r.status_code for r in results] == [200, 200]
    assert results[0].json() == results[1].json()
    assert db.scalar(select(func.count()).select_from(ResourceChange)) == 2


def test_no_changes_and_missing_nutrition_neutral_variant_do_not_invent_actuals(
    client, auth, db
):
    # A simple independently scheduled routine needs no nutrition module.
    day = now().astimezone(ZoneInfo("Asia/Ho_Chi_Minh")).date() + timedelta(days=1)

    def at(h):
        return datetime.combine(day, time(h), ZoneInfo("Asia/Ho_Chi_Minh")).isoformat()

    r = client.post("/api/v1/workout-routines", headers=auth, json=ROUTINE)
    w = client.post(
        r.headers["location"] + ":schedule",
        headers={**auth, "If-Match": '"1"'},
        json={"scheduledAt": at(17)},
    )
    result = client.post(
        "/api/v1/rescue-proposals",
        headers=auth,
        json={
            "activityIds": ["workout:" + w.json()["id"]],
            "availability": [{"startAt": at(16), "endAt": at(20)}],
        },
    )
    assert result.status_code == 200 and result.json()["status"] == "no_changes"
    assert (
        result.json()["proposal"] is None
        and db.scalar(select(func.count()).select_from(RescueProposal)) == 0
    )


def test_deadline_requires_enough_future_reserved_time_not_just_any_event(client, auth):
    body, _, _, _ = golden(client, auth)
    end = datetime.fromisoformat(body["availability"][0]["endAt"])
    day = end.date()

    def at(h, m=0):
        return datetime.combine(day, time(h, m), end.tzinfo).isoformat()

    task = client.post(
        "/api/v1/tasks",
        headers=auth,
        json={
            "title": "90 minute deadline",
            "estimateMinutes": 90,
            "dueAt": end.isoformat(),
        },
    )
    task_id = task.json()["id"]
    for left, right, expected in [
        (at(15), at(15, 10), "needs_context"),
        (at(15, 10), at(16, 30), "ready"),
    ]:
        event = client.post(
            "/api/v1/events",
            headers=auth,
            json={
                "title": "Reserved study",
                "taskId": task_id,
                "startAt": left,
                "endAt": right,
            },
        )
        assert event.status_code == 201
        result = client.post("/api/v1/rescue-proposals", headers=auth, json=body)
        assert result.json()["status"] == expected, result.text
    client.patch(
        task.headers["location"],
        headers={**auth, "If-Match": task.headers["etag"]},
        json={"estimateMinutes": None},
    )
    result = client.post("/api/v1/rescue-proposals", headers=auth, json=body)
    assert result.json()["status"] == "needs_context"
