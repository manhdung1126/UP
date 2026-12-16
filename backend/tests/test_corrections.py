from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from alembic import command
from alembic.config import Config
from app import nutrition
from app.models import (
    Event,
    Food,
    PlannedMeal,
    PlanningContext,
    ResourceChange,
    WorkoutSet,
)
from app.seed import EXERCISE_ID
from sqlalchemy import func, select

FOOD = "1a2b3c4d-1111-4a2b-8c3d-000000000101"


def create_event(client, auth):
    return client.post(
        "/api/v1/events",
        headers=auth,
        json={
            "title": "Study",
            "startAt": "2026-12-14T02:00:00Z",
            "endAt": "2026-12-14T03:00:00Z",
        },
    )


def create_meal(client, auth, **extra):
    return client.post(
        "/api/v1/meal-logs",
        headers=auth,
        json={
            "mealType": "lunch",
            "loggedAt": "2026-12-14T05:00:00Z",
            "items": [{"foodId": FOOD, "servings": 0.1}],
            **extra,
        },
    )


def test_event_correction_conflict_ownership_and_soft_delete(client, auth, db):
    event = create_event(client, auth)
    path = event.headers["location"]
    for body in [{}, {"title": None}, {"startAt": "2026-12-14T04:00:00Z"}]:
        assert (
            client.patch(
                path, headers={**auth, "If-Match": '"1"'}, json=body
            ).status_code
            == 422
        )
    assert client.patch(path, headers=auth, json={"title": "New"}).status_code == 428
    changed = client.patch(
        path, headers={**auth, "If-Match": '"1"'}, json={"title": "New"}
    )
    assert changed.status_code == 200 and changed.headers["etag"] == '"2"'
    assert client.delete(path, headers={**auth, "If-Match": '"1"'}).status_code == 412
    assert client.delete(path, headers={**auth, "If-Match": '"2"'}).status_code == 204
    assert client.get(path, headers=auth).status_code == 404
    assert client.get("/api/v1/events", headers=auth).json()["total"] == 0
    assert (
        client.get(
            "/api/v1/timeline?fromDate=2026-12-14&toDate=2026-12-15", headers=auth
        ).json()["blocks"]
        == []
    )
    assert db.get(Event, UUID(event.json()["id"])).deleted_at is not None
    changes = db.scalars(
        select(ResourceChange).order_by(ResourceChange.created_at)
    ).all()
    assert [c.operation for c in changes] == ["update", "delete"]
    assert changes[0].before["title"] == "Study" and changes[0].after["title"] == "New"
    assert db.scalar(select(PlanningContext)).revision == 3


def test_completed_set_corrections_recompute_volume_and_keep_numbers(client, auth, db):
    session = client.post(
        "/api/v1/workout-sessions",
        headers=auth,
        json={"title": "Workout", "startedAt": "2026-12-14T02:00:00Z"},
    )
    path = session.headers["location"]
    added = client.post(
        path + "/sets",
        headers={**auth, "If-Match": '"1"'},
        json={"exerciseId": str(EXERCISE_ID), "reps": 10, "weightKg": 20},
    )
    child = path + "/sets/" + added.json()["id"]
    assert (
        client.patch(
            path,
            headers={**auth, "If-Match": '"2"'},
            json={"endedAt": "2026-12-14T03:00:00Z"},
        ).status_code
        == 200
    )
    fixed = client.patch(
        child, headers={**auth, "If-Match": '"3"'}, json={"reps": 8, "rpe": None}
    )
    assert fixed.status_code == 200 and fixed.headers["etag"] == '"4"'
    result = client.get(path, headers=auth).json()
    assert result["totalVolumeKg"] == 160 and result["status"] == "completed"
    assert client.delete(child, headers={**auth, "If-Match": '"3"'}).status_code == 412
    deleted = client.delete(child, headers={**auth, "If-Match": '"4"'})
    assert deleted.status_code == 204 and deleted.headers["etag"] == '"5"'
    assert client.get(path, headers=auth).json()["totalVolumeKg"] == 0
    listed = client.get("/api/v1/workout-sessions", headers=auth).json()
    assert listed["total"] == 1 and listed["items"][0]["sets"] == []
    assert db.get(WorkoutSet, UUID(added.json()["id"])).deleted_at is not None
    assert client.delete(child, headers={**auth, "If-Match": '"5"'}).status_code == 404
    # In-progress sessions retain monotonic numbering after deletion.
    another = client.post(
        "/api/v1/workout-sessions",
        headers=auth,
        json={"title": "Next", "startedAt": "2026-12-15T02:00:00Z"},
    )
    path = another.headers["location"]
    payload = {"exerciseId": str(EXERCISE_ID), "reps": 1, "weightKg": 0}
    first = client.post(
        path + "/sets", headers={**auth, "If-Match": '"1"'}, json=payload
    )
    client.delete(
        path + "/sets/" + first.json()["id"], headers={**auth, "If-Match": '"2"'}
    )
    assert (
        client.post(
            path + "/sets", headers={**auth, "If-Match": '"3"'}, json=payload
        ).json()["setNumber"]
        == 2
    )


def test_meal_correction_preserves_snapshot_releases_planned_link(client, auth, db):
    user_id = UUID(client.get("/api/v1/users/me", headers=auth).json()["id"])
    planned = PlannedMeal(
        user_id=user_id,
        title="Lunch",
        status="planned",
        scheduled_at=datetime(2026, 12, 14, 5, tzinfo=UTC),
        estimated_duration_minutes=30,
        snapshot={"mealType": "lunch", "items": [{"foodId": FOOD, "servings": 1}]},
    )
    db.add(planned)
    db.commit()
    meal = create_meal(client, auth, plannedMealId=str(planned.id))
    path = meal.headers["location"]
    item = meal.json()["items"][0]
    food = db.get(Food, UUID(FOOD))
    food.name = "Changed catalog"
    food.calories_kcal = 999
    db.commit()
    payload = {
        "mealType": "dinner",
        "loggedAt": "2026-12-14T11:00:00Z",
        "note": "Correction",
        "items": [{"itemId": item["id"], "foodId": FOOD, "servings": 0.2}],
    }
    assert client.put(path, headers=auth, json=payload).status_code == 428
    updated = client.put(path, headers={**auth, "If-Match": '"1"'}, json=payload)
    assert updated.status_code == 200 and updated.json()["totalCaloriesKcal"] == 33
    assert updated.json()["items"][0]["foodName"] == item["foodName"]
    assert updated.json()["plannedMealId"] == str(planned.id)
    bad = {**payload, "items": [payload["items"][0], payload["items"][0]]}
    assert (
        client.put(path, headers={**auth, "If-Match": '"2"'}, json=bad).status_code
        == 422
    )
    assert client.delete(path, headers={**auth, "If-Match": '"1"'}).status_code == 412
    assert client.delete(path, headers={**auth, "If-Match": '"2"'}).status_code == 204
    assert client.get(path, headers=auth).status_code == 404
    assert client.get("/api/v1/meal-logs", headers=auth).json()["total"] == 0
    assert (
        client.get("/api/v1/planned-meals/" + str(planned.id), headers=auth).json()[
            "status"
        ]
        == "planned"
    )
    assert create_meal(client, auth, plannedMealId=str(planned.id)).status_code == 201
    changes = db.scalars(
        select(ResourceChange)
        .where(ResourceChange.resource_type == "meal-log")
        .order_by(ResourceChange.created_at)
    ).all()
    assert changes[1].before["meal"]["planned_meal_id"] == str(planned.id)
    assert changes[1].after["meal"]["planned_meal_id"] is None


def test_repeated_portion_edits_do_not_drift_across_half_kcal_rounding(client, auth):
    created = create_meal(client, auth, items=[{"foodId": FOOD, "servings": 1.5}])
    path, tag, original = (
        created.headers["location"],
        created.headers["etag"],
        created.json(),
    )
    for portions, calories in [(2, 330), (1.5, 248), (2, 330), (1.5, 248)]:
        response = client.put(
            path,
            headers={**auth, "If-Match": tag},
            json={
                "mealType": original["mealType"],
                "loggedAt": original["loggedAt"],
                "items": [
                    {
                        "itemId": original["items"][0]["id"],
                        "foodId": FOOD,
                        "servings": portions,
                    }
                ],
            },
        )
        assert response.status_code == 200
        tag = response.headers["etag"]
        assert response.json()["totalCaloriesKcal"] == calories
        if portions == 1.5:
            assert response.json()["totalProteinG"] == original["totalProteinG"]


def test_correction_failure_rolls_back_history_and_data(client, auth, db, monkeypatch):
    meal = create_meal(client, auth)
    path = meal.headers["location"]

    def fail(*args, **kwargs):
        raise nutrition.Problem(409, "Injected failure")

    monkeypatch.setattr(nutrition, "record_change", fail)
    assert client.delete(path, headers={**auth, "If-Match": '"1"'}).status_code == 409
    assert client.get(path, headers=auth).json()["version"] == 1
    assert db.scalar(select(func.count()).select_from(ResourceChange)) == 0
    assert db.scalar(select(PlanningContext)).revision == 1


def test_corrections_and_plan_list_are_owner_scoped(client, auth):
    event = create_event(client, auth)
    meal = create_meal(client, auth)
    session = client.post(
        "/api/v1/workout-sessions",
        headers=auth,
        json={"title": "Private", "startedAt": "2026-12-14T02:00:00Z"},
    )
    child = client.post(
        session.headers["location"] + "/sets",
        headers={**auth, "If-Match": '"1"'},
        json={"exerciseId": str(EXERCISE_ID), "reps": 1, "weightKg": 1},
    )
    plan = client.post(
        "/api/v1/week-plans",
        headers=auth,
        json={
            "weekStart": "2026-12-14",
            "mode": "byoai-export",
            "goals": {"focus": "Private focus", "workoutDaysPerWeek": 0},
        },
    )
    listed = client.get(
        "/api/v1/week-plans?status=awaiting-input&size=1", headers=auth
    ).json()
    assert listed["total"] == 1 and listed["items"][0]["id"] == plan.json()["id"]
    assert set(listed["items"][0]) == {
        "id",
        "weekStart",
        "status",
        "source",
        "focus",
        "version",
        "createdAt",
        "updatedAt",
    }
    assert (
        client.get("/api/v1/week-plans?page=2&size=1", headers=auth).json()["items"]
        == []
    )
    credentials = {
        "email": str(uuid4()) + "@example.test",
        "password": "another-long-password",
        "displayName": "Other",
    }
    client.post("/api/v1/auth/register", json=credentials)
    token = client.post(
        "/api/v1/auth/login", json={k: credentials[k] for k in ["email", "password"]}
    ).json()["accessToken"]
    other = {"Authorization": "Bearer " + token, "If-Match": '"1"'}
    for path in [
        event.headers["location"],
        meal.headers["location"],
        session.headers["location"] + "/sets/" + child.json()["id"],
    ]:
        assert client.delete(path, headers=other).status_code == 404
    assert (
        client.patch(
            event.headers["location"], headers=other, json={"title": "Hijack"}
        ).status_code
        == 404
    )
    assert (
        client.put(
            meal.headers["location"],
            headers=other,
            json={
                "mealType": "lunch",
                "loggedAt": "2026-12-14T05:00:00Z",
                "items": [{"foodId": FOOD, "servings": 1}],
            },
        ).status_code
        == 404
    )
    assert client.get("/api/v1/week-plans", headers=other).json()["total"] == 0


def test_downgrade_refuses_to_discard_corrections(
    client, auth, db, monkeypatch, engine
):
    event = create_event(client, auth)
    client.delete(event.headers["location"], headers={**auth, "If-Match": '"1"'})
    monkeypatch.setenv(
        "UP_DATABASE_URL", engine.url.render_as_string(hide_password=False)
    )
    config = Config("backend/alembic.ini")
    # Other tests create the current metadata directly on a fresh CI database.
    command.stamp(config, "head")
    with pytest.raises(RuntimeError, match="Correction history exists"):
        command.downgrade(config, "0002")
    assert db.scalar(select(Event)).deleted_at is not None
    command.check(config)
