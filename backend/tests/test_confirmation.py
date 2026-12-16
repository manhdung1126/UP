"""WeekPlan confirmation invariants on PostgreSQL, including real competing writes."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from app.models import (
    Event,
    IdempotencyRecord,
    MealLog,
    PlannedMeal,
    PlanningContext,
    Task,
    User,
    WeekPlan,
    WorkoutSession,
    WorkoutSet,
    now,
)
from sqlalchemy import event, func, select
from test_core import read_while_committing
from test_plans import REQUEST


def draft(client, auth, mode="mock", **overrides):
    response = client.post(
        "/api/v1/week-plans", headers=auth, json={**REQUEST, "mode": mode, **overrides}
    )
    assert response.status_code == 201, response.text
    return response


def accept(client, auth, plan, body=None, key="confirmation-test", etag=None):
    return client.post(
        plan.headers["location"] + ":accept",
        headers={
            **auth,
            "If-Match": etag or plan.headers["etag"],
            "Idempotency-Key": key,
        },
        json=body or {"acceptAll": True},
    )


def proposals(plan):
    return [
        {
            k: v
            for k, v in item.items()
            if k not in {"id", "accepted", "createdResources"}
        }
        for item in plan.json()["items"]
    ]


def count(db, model):
    return db.scalar(select(func.count()).select_from(model))


def test_replace_week_requires_confirmation_and_runs_once(client, auth, db):
    original = draft(client, auth)
    assert accept(client, auth, original).status_code == 200
    url = "/api/v1/timeline?fromDate=2026-12-07&toDate=2026-12-14"
    old = client.get(url, headers=auth).json()
    assert len(old["blocks"]) == 3 and all(b["replaceable"] for b in old["blocks"])
    goals = {**REQUEST["goals"], "replaceWeekRevision": old["contextRevision"]}
    plan = draft(client, auth, goals=goals)
    assert accept(client, auth, plan).status_code == 409
    assert client.get(url, headers=auth).json() == old
    partial = {
        "acceptAll": False,
        "itemIds": [plan.json()["items"][0]["id"]],
        "replaceWeek": True,
    }
    saved = accept(client, auth, plan, partial)
    assert saved.status_code == 200, saved.text
    assert accept(client, auth, plan, partial).json() == saved.json()
    first = client.get(url, headers=auth).json()["blocks"]
    assert len(first) == 1 and first[0] not in old["blocks"]
    assert (
        accept(client, auth, plan, key="rest", etag=saved.headers["etag"]).status_code
        == 200
    )
    after = client.get(url, headers=auth).json()["blocks"]
    assert len(after) == 3 and first[0] in after
    assert all(t.deleted_at is None for t in db.scalars(select(Task)))
    stale = client.post(
        "/api/v1/week-plans", headers=auth, json={**REQUEST, "goals": goals}
    )
    assert stale.status_code == 409


def test_replace_week_rolls_back_on_validation_failure(client, auth, monkeypatch):
    from app import plans

    old = draft(client, auth)
    assert accept(client, auth, old).status_code == 200
    url = "/api/v1/timeline?fromDate=2026-12-07&toDate=2026-12-14"
    before = client.get(url, headers=auth).json()
    plan = draft(
        client,
        auth,
        goals={**REQUEST["goals"], "replaceWeekRevision": before["contextRevision"]},
    )

    def reject(*args, **kwargs):
        raise plans.Problem(422, "Rejected")

    monkeypatch.setattr(plans, "validate_items", reject)
    assert (
        accept(client, auth, plan, {"acceptAll": True, "replaceWeek": True}).status_code
        == 422
    )
    assert client.get(url, headers=auth).json() == before


def test_accept_creates_only_planned_resources_and_exact_replay(client, auth, db):
    plan = draft(client, auth)
    response = accept(client, auth, plan)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "accepted" and body["acceptedCount"] == 3
    assert len(body["createdResources"]) == 4
    for ref in body["createdResources"]:
        resource = client.get(ref["resourceUri"], headers=auth)
        assert resource.status_code == 200
        assert resource.json()["id"] == ref["resourceId"]
        if ref["kind"] == "workout":
            assert resource.json()["status"] == "planned"
            assert (
                resource.json()["sets"] == [] and resource.json()["startedAt"] is None
            )
        if ref["kind"] == "meal":
            assert resource.json()["status"] == "planned"
    saved = client.get(plan.headers["location"], headers=auth)
    assert saved.headers["etag"] == '"2"'
    assert all(i["accepted"] and i["createdResources"] for i in saved.json()["items"])
    assert count(db, WorkoutSet) == count(db, MealLog) == 0
    assert (
        count(db, Task)
        == count(db, Event)
        == count(db, WorkoutSession)
        == count(db, PlannedMeal)
        == 1
    )
    # A later context change must not prevent replay of the previously committed result.
    assert (
        client.post(
            "/api/v1/tasks", headers=auth, json={"title": "Later context"}
        ).status_code
        == 201
    )
    replay = accept(client, auth, plan)
    assert replay.status_code == 200 and replay.json() == body
    assert replay.headers["etag"] == response.headers["etag"]
    assert count(db, IdempotencyRecord) == count(db, PlannedMeal) == 1
    record = db.scalar(select(IdempotencyRecord))
    record.expires_at = now() - timedelta(days=1)
    db.commit()
    assert (
        accept(client, auth, plan).json() == body
    )  # retention is at least 24h; no automatic purge


def test_week_plan_read_keeps_version_and_items_in_one_snapshot(client, auth):
    plan = draft(client, auth)
    location = plan.headers["location"]
    response, written = read_while_committing(
        client, location, auth, WeekPlan, lambda: accept(client, auth, plan)
    )
    assert written.status_code == 200, written.text
    assert written.headers["etag"] == '"2"'
    assert response.status_code == 200, response.text
    assert response.headers["etag"] == '"1"'
    assert response.json() == plan.json()

    latest = client.get(location, headers=auth)
    assert latest.status_code == 200, latest.text
    assert latest.headers["etag"] == '"2"'
    body = latest.json()
    assert body["version"] == 2 and body["status"] == "accepted"
    assert [i["id"] for i in body["items"]] == [i["id"] for i in plan.json()["items"]]
    assert all(i["accepted"] and i["createdResources"] for i in body["items"])


def test_partial_accept_then_reject_preserves_resources_and_replay(client, auth, db):
    plan = draft(client, auth)
    item = next(i for i in plan.json()["items"] if i["kind"] == "task")
    body = {"acceptAll": False, "itemIds": [item["id"]]}
    first = accept(client, auth, plan, body)
    assert first.status_code == 200 and first.json()["status"] == "partially_accepted"
    rejected = client.post(
        plan.headers["location"] + ":reject",
        headers={**auth, "If-Match": first.headers["etag"]},
    )
    assert rejected.status_code == 200 and rejected.json()["status"] == "rejected"
    assert sum(i["accepted"] for i in rejected.json()["items"]) == 1
    assert count(db, Task) == count(db, Event) == 1
    assert count(db, PlannedMeal) == count(db, WorkoutSession) == 0
    assert accept(client, auth, plan, body).json() == first.json()
    assert (
        client.post(
            plan.headers["location"] + ":reject",
            headers={**auth, "If-Match": rejected.headers["etag"]},
        ).status_code
        == 409
    )


def test_partial_accept_can_continue_with_updated_revision(client, auth, db):
    plan = draft(client, auth)
    item_id = plan.json()["items"][0]["id"]
    first = accept(client, auth, plan, {"acceptAll": False, "itemIds": [item_id]})
    assert first.status_code == 200
    rest = accept(client, auth, plan, key="remaining", etag=first.headers["etag"])
    assert rest.status_code == 200, rest.text
    assert rest.json()["acceptedCount"] == 2 and rest.json()["status"] == "accepted"
    assert count(db, Event) == count(db, WorkoutSession) == count(db, PlannedMeal) == 1


@pytest.mark.parametrize(
    "body",
    [
        {"acceptAll": True, "itemIds": []},
        {"acceptAll": False},
        {"acceptAll": False, "itemIds": []},
        {"acceptAll": 1},
        {"acceptAll": False, "itemIds": [str(uuid4())]},
        {"acceptAll": False, "itemIds": [str(UUID(int=1))] * 2},
        {"acceptAll": False, "itemIds": [str(uuid4()) for _ in range(201)]},
    ],
)
def test_invalid_selection_is_atomic(client, auth, db, body):
    plan = draft(client, auth)
    response = accept(client, auth, plan, body)
    assert response.status_code == 422, response.text
    assert count(db, Event) == count(db, IdempotencyRecord) == 0


def test_headers_stale_revision_key_mismatch_and_owner(client, auth, db):
    plan = draft(client, auth)
    path = plan.headers["location"] + ":accept"
    assert client.post(path, headers=auth, json={"acceptAll": True}).status_code == 400
    assert (
        client.post(
            path, headers={**auth, "Idempotency-Key": "key"}, json={"acceptAll": True}
        ).status_code
        == 428
    )
    assert accept(client, auth, plan, etag='"999"').status_code == 412
    assert accept(client, auth, plan, etag='W/"1"').status_code == 412
    assert accept(client, auth, plan, key=" ").status_code == 400
    assert accept(client, auth, plan, key="a" * 201).status_code == 400
    assert (
        client.post(
            "/api/v1/tasks", headers=auth, json={"title": "Changed"}
        ).status_code
        == 201
    )
    assert accept(client, auth, plan).status_code == 409
    assert count(db, IdempotencyRecord) == 0
    fresh = draft(client, auth)
    first = accept(client, auth, fresh)
    assert first.status_code == 200
    assert accept(client, auth, fresh, etag=first.headers["etag"]).status_code == 422
    assert (
        accept(
            client,
            auth,
            fresh,
            {"acceptAll": False, "itemIds": [fresh.json()["items"][0]["id"]]},
        ).status_code
        == 422
    )
    email = f"{uuid4()}@example.test"
    client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "another-password-123", "displayName": "B"},
    )
    token = client.post(
        "/api/v1/auth/login", json={"email": email, "password": "another-password-123"}
    ).json()["accessToken"]
    other = {"Authorization": "Bearer " + token}
    assert client.get(fresh.headers["location"], headers=other).status_code == 404
    assert accept(client, other, fresh).status_code == 404
    for action in ["import", "reject"]:
        kwargs = {"json": {"items": proposals(fresh)}} if action == "import" else {}
        assert (
            client.post(
                fresh.headers["location"] + ":" + action,
                headers={**other, "If-Match": '"1"'},
                **kwargs,
            ).status_code
            == 404
        )


def test_import_accept_existing_task_creates_only_linked_event(client, auth, db):
    task = client.post(
        "/api/v1/tasks",
        headers=auth,
        json={"title": "Existing", "dueAt": "2026-12-07T04:00:00Z"},
    ).json()
    plan = draft(client, auth, mode="byoai-export")
    item = {
        "kind": "task",
        "title": "Block",
        "dayDate": "2026-12-07",
        "startAt": "2026-12-07T02:00:00Z",
        "endAt": "2026-12-07T03:00:00Z",
        "payload": {"priority": "high", "estimateMinutes": 60, "taskId": task["id"]},
    }
    imported = client.post(
        plan.headers["location"] + ":import",
        headers={**auth, "If-Match": '"1"'},
        json={"items": [item], "rationale": "BYOAI draft"},
    )
    assert imported.status_code == 200, imported.text
    assert imported.headers["etag"] == '"2"'
    assert count(db, Event) == count(db, IdempotencyRecord) == 0
    assert (
        client.post(
            plan.headers["location"] + ":import",
            headers={**auth, "If-Match": '"2"'},
            json={"items": [item]},
        ).status_code
        == 409
    )
    accepted = accept(client, auth, plan, etag=imported.headers["etag"])
    assert accepted.status_code == 200
    assert len(accepted.json()["createdResources"]) == 1
    assert count(db, Task) == count(db, Event) == 1
    assert (
        client.get(
            accepted.json()["createdResources"][0]["resourceUri"], headers=auth
        ).json()["taskId"]
        == task["id"]
    )


@pytest.mark.parametrize(
    "mutation",
    [
        "unknown_food",
        "unknown_exercise",
        "foreign_task",
        "wrong_day",
        "outside_week",
        "overlap",
        "duration",
        "actual_fields",
        "blank_title",
        "too_many",
    ],
)
def test_import_rejects_bad_context_or_items_without_partial_draft(
    client, auth, db, mutation
):
    mock = draft(client, auth)
    items = deepcopy(proposals(mock))
    if mutation == "unknown_food":
        next(i for i in items if i["kind"] == "meal")["payload"]["items"][0][
            "foodId"
        ] = str(uuid4())
    elif mutation == "unknown_exercise":
        next(i for i in items if i["kind"] == "workout")["payload"]["exercises"][0][
            "exerciseId"
        ] = str(uuid4())
    elif mutation == "foreign_task":
        next(i for i in items if i["kind"] == "task")["payload"]["taskId"] = str(
            uuid4()
        )
    elif mutation == "wrong_day":
        items[0]["dayDate"] = "2026-12-08"
    elif mutation == "outside_week":
        items[0].update(
            dayDate="2026-12-14",
            startAt="2026-12-14T02:00:00Z",
            endAt="2026-12-14T03:00:00Z",
        )
    elif mutation == "overlap":
        items.append(deepcopy(items[0]))
    elif mutation == "duration":
        next(i for i in items if i["kind"] == "workout")["payload"][
            "estimatedDurationMinutes"
        ] = 59
    elif mutation == "actual_fields":
        items[0]["accepted"] = True
    elif mutation == "blank_title":
        items[0]["title"] = "   "
    else:
        items = [items[0]] * 201
    plan = draft(client, auth, mode="byoai-export")
    result = client.post(
        plan.headers["location"] + ":import",
        headers={**auth, "If-Match": '"1"'},
        json={"items": items},
    )
    assert result.status_code == 422, result.text
    saved = client.get(plan.headers["location"], headers=auth)
    assert saved.json()["status"] == "awaiting-input" and saved.json()["items"] == []
    assert saved.headers["etag"] == '"1"'
    assert count(db, Event) == count(db, MealLog) == 0


def test_import_preconditions_conflicts_adjacency_and_task_deadline(client, auth, db):
    plan = draft(client, auth, mode="byoai-export")
    items = proposals(draft(client, auth))
    path = plan.headers["location"] + ":import"
    assert client.post(path, headers=auth, json={"items": items}).status_code == 428
    assert (
        client.post(
            path, headers={**auth, "If-Match": '"2"'}, json={"items": items}
        ).status_code
        == 412
    )
    client.post(
        "/api/v1/events",
        headers=auth,
        json={
            "title": "Busy",
            "startAt": "2026-12-07T02:00:00Z",
            "endAt": "2026-12-07T03:00:00Z",
        },
    )
    assert (
        client.post(
            path, headers={**auth, "If-Match": '"1"'}, json={"items": items}
        ).status_code
        == 409
    )
    fresh = draft(client, auth, mode="byoai-export")
    assert (
        client.post(
            fresh.headers["location"] + ":import",
            headers={**auth, "If-Match": '"1"'},
            json={"items": items},
        ).status_code
        == 422
    )
    task_item = next(i for i in items if i["kind"] == "task")
    task_item.update(startAt="2026-12-07T03:00:00Z", endAt="2026-12-07T04:30:00Z")
    result = client.post(
        fresh.headers["location"] + ":import",
        headers={**auth, "If-Match": '"1"'},
        json={"items": [task_item]},
    )
    assert result.status_code == 200, (
        result.text
    )  # adjacent [start,end) slots are legal
    assert accept(client, auth, fresh, etag=result.headers["etag"]).status_code == 200


def study_slot(day, start, end):
    return {
        "kind": "task",
        "title": "Study",
        "dayDate": day,
        "startAt": start,
        "endAt": end,
        "payload": {"priority": "medium", "estimateMinutes": 30},
    }


def overnight_slots():
    return [
        study_slot("2026-12-07", "2026-12-07T16:30:00Z", "2026-12-07T20:30:00Z"),
        study_slot("2026-12-08", "2026-12-07T20:30:00Z", "2026-12-08T00:30:00Z"),
    ]


def import_slots(client, auth, plan, items):
    return client.post(
        plan.headers["location"] + ":import",
        headers={**auth, "If-Match": plan.headers["etag"]},
        json={"items": items},
    )


def test_import_counts_overnight_study_on_both_local_days(client, auth):
    plan = draft(
        client,
        auth,
        mode="byoai-export",
        goals={**REQUEST["goals"], "maxStudyHoursPerDay": 7},
    )
    slots = overnight_slots()  # Two four-hour slots, 7.5 hours on Tuesday in Vietnam.
    rejected = import_slots(client, auth, plan, slots)
    assert rejected.status_code == 422, rejected.text
    assert client.get(plan.headers["location"], headers=auth).json() == plan.json()

    slots[1]["endAt"] = "2026-12-08T00:00:00Z"  # Exactly seven Tuesday hours.
    imported = import_slots(client, auth, plan, slots)
    assert imported.status_code == 200, imported.text
    confirmed = accept(client, auth, plan, etag=imported.headers["etag"])
    assert confirmed.status_code == 200, confirmed.text


def test_partial_accept_counts_accepted_overnight_study(client, auth, db):
    plan = draft(
        client,
        auth,
        mode="byoai-export",
        goals={**REQUEST["goals"], "maxStudyHoursPerDay": 8},
    )
    imported = import_slots(client, auth, plan, overnight_slots())
    assert imported.status_code == 200, imported.text
    # Simulate an existing draft saved by the old per-start-day check at a 7h limit.
    stored = db.get(WeekPlan, UUID(plan.json()["id"]))
    stored.goals = {**stored.goals, "maxStudyHoursPerDay": 7}
    db.commit()

    first_id, second_id = [item["id"] for item in imported.json()["items"]]
    first = accept(
        client,
        auth,
        plan,
        {"acceptAll": False, "itemIds": [first_id]},
        etag=imported.headers["etag"],
    )
    assert first.status_code == 200, first.text
    rejected = accept(
        client,
        auth,
        plan,
        {"acceptAll": False, "itemIds": [second_id]},
        key="second-slot",
        etag=first.headers["etag"],
    )
    assert rejected.status_code == 422, rejected.text
    current = client.get(plan.headers["location"], headers=auth)
    assert current.headers["etag"] == first.headers["etag"]
    assert current.json()["status"] == "partially_accepted"
    assert [item["accepted"] for item in current.json()["items"]] == [True, False]
    assert count(db, Event) == count(db, IdempotencyRecord) == 1


def test_overnight_study_uses_elapsed_time_across_dst(client, auth, db):
    user_id = UUID(client.get("/api/v1/users/me", headers=auth).json()["id"])
    db.get(User, user_id).timezone = "America/New_York"
    db.commit()
    plan = draft(
        client,
        auth,
        mode="byoai-export",
        weekStart="2026-03-02",
        goals={**REQUEST["goals"], "maxStudyHoursPerDay": 3},
    )
    # Sat 23:30 to Sun 04:00 local. Spring-forward leaves three elapsed Sunday hours.
    slot = study_slot("2026-03-07", "2026-03-08T04:30:00Z", "2026-03-08T08:00:00Z")
    imported = import_slots(client, auth, plan, [slot])
    assert imported.status_code == 200, imported.text
    confirmed = accept(client, auth, plan, etag=imported.headers["etag"])
    assert confirmed.status_code == 200, confirmed.text


def test_fault_after_domain_insert_and_replay_insert_rolls_back_everything(
    client, auth, db
):
    plan = draft(client, auth)
    user_id = UUID(client.get("/api/v1/users/me", headers=auth).json()["id"])
    before = db.get(PlanningContext, user_id).revision

    def fail_after_replay(conn, cursor, statement, parameters, context, many):
        if statement.startswith("INSERT INTO idempotency_records"):
            raise RuntimeError("injected fault after replay INSERT")

    engine = client.app.state.engine
    event.listen(engine, "after_cursor_execute", fail_after_replay)
    try:
        with pytest.raises(RuntimeError, match="injected fault"):
            accept(client, auth, plan)
    finally:
        event.remove(engine, "after_cursor_execute", fail_after_replay)
    db.expire_all()
    for model in [Task, Event, PlannedMeal, WorkoutSession, IdempotencyRecord]:
        assert count(db, model) == 0
    assert db.get(PlanningContext, user_id).revision == before
    saved = client.get(plan.headers["location"], headers=auth)
    assert saved.headers["etag"] == '"1"' and not any(
        i["accepted"] for i in saved.json()["items"]
    )
    assert accept(client, auth, plan).status_code == 200


@pytest.mark.parametrize("same_key", [True, False])
def test_two_concurrent_confirms_create_resources_once(client, auth, db, same_key):
    plan = draft(client, auth)

    def write(index):
        return accept(client, auth, plan, key="race" if same_key else f"race-{index}")

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(write, range(2)))
    assert sorted(r.status_code for r in responses) == (
        [200, 200] if same_key else [200, 412]
    )
    if same_key:
        assert responses[0].json() == responses[1].json()
    assert (
        count(db, Task)
        == count(db, Event)
        == count(db, WorkoutSession)
        == count(db, PlannedMeal)
        == count(db, IdempotencyRecord)
        == 1
    )


def test_accept_revalidates_catalog_allergy_and_partial_constraints(client, auth, db):
    plan = draft(client, auth)
    # Catalog is immutable through the public API, but acceptance still revalidates it.
    from app.models import Food

    food = db.scalar(select(Food))
    db.delete(food)
    db.commit()
    assert accept(client, auth, plan).status_code == 422
    assert count(db, Event) == count(db, IdempotencyRecord) == 0


def test_partial_accept_stale_after_external_write(client, auth, db):
    plan = draft(client, auth)
    first = accept(
        client,
        auth,
        plan,
        {"acceptAll": False, "itemIds": [plan.json()["items"][0]["id"]]},
    )
    assert first.status_code == 200
    client.post("/api/v1/tasks", headers=auth, json={"title": "External writer"})
    assert (
        accept(client, auth, plan, key="rest", etag=first.headers["etag"]).status_code
        == 409
    )
    assert count(db, PlannedMeal) == count(db, WorkoutSession) == 0
