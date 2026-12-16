from uuid import UUID, uuid4

from app.models import Food, WorkoutSession
from app.seed import EXERCISE_ID
from sqlalchemy import select

FOOD = "1a2b3c4d-1111-4a2b-8c3d-000000000101"
ROUTINE = {
    "title": "Full body",
    "estimatedDurationMinutes": 75,
    "shortDurationMinutes": 35,
    "exercises": [
        {
            "exerciseId": str(EXERCISE_ID),
            "sets": 3,
            "reps": 10,
            "weightKg": 20,
            "essential": True,
            "minimumSets": 2,
        }
    ],
}
TEMPLATE = {
    "title": "Lunch",
    "mealType": "lunch",
    "estimatedDurationMinutes": 30,
    "items": [{"foodId": FOOD, "servings": 1.5}],
}


def other_auth(client):
    user = {
        "email": str(uuid4()) + "@example.test",
        "password": "another-password-123",
        "displayName": "Other",
    }
    assert client.post("/api/v1/auth/register", json=user).status_code == 201
    token = client.post(
        "/api/v1/auth/login", json={k: user[k] for k in ["email", "password"]}
    ).json()["accessToken"]
    return {"Authorization": "Bearer " + token}


def test_private_food_normalizes_allergens_and_filter_cannot_bypass_case(client, auth):
    body = {
        "name": "Private allergen label",
        "servingSize": 100,
        "servingUnit": "g",
        "caloriesKcal": 100,
        "proteinG": 5,
        "carbsG": 10,
        "fatG": 2,
        "allergens": [" Peanut ", "PEANUT"],
        "allergenDataKnown": True,
        "source": "Checked label",
    }
    food = client.post("/api/v1/foods", headers=auth, json=body)
    assert food.status_code == 201 and food.json()["allergens"] == ["peanut"]
    filtered = client.get("/api/v1/foods?excludeAllergen=peanut", headers=auth)
    assert food.json()["id"] not in {f["id"] for f in filtered.json()["items"]}
    assert (
        client.post(
            "/api/v1/foods", headers=auth, json={**body, "allergens": [" "]}
        ).status_code
        == 422
    )


def test_weekly_placement_avoids_committed_blocks_without_claiming_availability(
    client, auth
):
    assert (
        client.post(
            "/api/v1/events",
            headers=auth,
            json={
                "title": "Class",
                "startAt": "2026-12-14T02:00:00Z",
                "endAt": "2026-12-14T05:00:00Z",
            },
        ).status_code
        == 201
    )
    plan = client.post(
        "/api/v1/week-plans",
        headers=auth,
        json={
            "weekStart": "2026-12-14",
            "mode": "weekly",
            "goals": {"focus": "Study", "workoutDaysPerWeek": 3},
        },
    )
    assert plan.status_code == 201
    first_task = next(i for i in plan.json()["items"] if i["kind"] == "task")
    assert first_task["startAt"] != "2026-12-14T02:00:00Z"
    accepted = client.post(
        plan.headers["location"] + ":accept",
        headers={
            **auth,
            "If-Match": plan.headers["etag"],
            "Idempotency-Key": "weekly-placement",
        },
        json={"acceptAll": True},
    )
    assert accepted.status_code == 200, accepted.text


def test_routine_schedule_freezes_policy_without_actual_sets(client, auth, db):
    created = client.post("/api/v1/workout-routines", headers=auth, json=ROUTINE)
    assert created.status_code == 201, created.text
    path = created.headers["location"]
    scheduled = client.post(
        path + ":schedule",
        headers={**auth, "If-Match": '"1"'},
        json={"scheduledAt": "2026-12-14T10:00:00Z"},
    )
    assert scheduled.status_code == 201, scheduled.text
    assert scheduled.json()["status"] == "planned" and scheduled.json()["sets"] == []
    assert scheduled.json()["startedAt"] is None
    assert client.put(path, headers=auth, json=ROUTINE).status_code == 428
    updated = client.put(
        path,
        headers={**auth, "If-Match": '"1"'},
        json={**ROUTINE, "title": "Edited", "shortDurationMinutes": 40},
    )
    assert updated.status_code == 200
    assert client.delete(path, headers={**auth, "If-Match": '"1"'}).status_code == 412
    assert client.delete(path, headers={**auth, "If-Match": '"2"'}).status_code == 204
    assert client.get(path, headers=auth).status_code == 404
    saved = db.get(WorkoutSession, UUID(scheduled.json()["id"]))
    assert (
        saved.routine_snapshot["shortDurationMinutes"] == 35
        and saved.routine_snapshot["title"] == "Full body"
    )
    assert client.get("/api/v1/workout-routines", headers=auth).json()["total"] == 0


def test_private_food_never_leaks_through_catalog_logging_templates_or_export(
    client, auth
):
    payload = {
        "name": "Private food",
        "servingSize": 100,
        "servingUnit": "g",
        "caloriesKcal": 123,
        "proteinG": 10,
        "carbsG": 12,
        "fatG": 4,
        "source": "Label I checked",
    }
    created = client.post("/api/v1/foods", headers=auth, json=payload)
    assert created.status_code == 201, created.text
    food_id = created.json()["id"]
    assert created.json()["allergenDataKnown"] is False
    other = other_auth(client)
    assert food_id not in {
        f["id"] for f in client.get("/api/v1/foods", headers=other).json()["items"]
    }
    item = {"foodId": food_id, "servings": 1}
    assert (
        client.post(
            "/api/v1/meal-templates", headers=other, json={**TEMPLATE, "items": [item]}
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/meal-logs",
            headers=other,
            json={
                "mealType": "lunch",
                "loggedAt": "2026-12-14T05:00:00Z",
                "items": [item],
            },
        ).status_code
        == 422
    )
    exported = client.post(
        "/api/v1/week-plans",
        headers=other,
        json={
            "weekStart": "2026-12-14",
            "mode": "byoai-export",
            "goals": {"focus": "Test", "workoutDaysPerWeek": 0},
        },
    )
    assert food_id not in exported.json()["exportPrompt"]
    valid = client.post(
        "/api/v1/meal-templates", headers=auth, json={**TEMPLATE, "items": [item]}
    )
    assert valid.status_code == 201 and valid.json()["totalCaloriesKcal"] == 123
    assert client.get(valid.headers["location"], headers=other).status_code == 404
    assert client.get("/api/v1/meal-templates", headers=other).json()["total"] == 0


def test_template_snapshot_cost_unknown_and_atomic_scheduling(client, auth, db):
    created = client.post("/api/v1/meal-templates", headers=auth, json=TEMPLATE)
    assert created.status_code == 201, created.text
    path = created.headers["location"]
    assert created.json()["estimatedCostVnd"] is None
    assert created.json()["totalCaloriesKcal"] == 248
    food = db.get(Food, UUID(FOOD))
    food.calories_kcal = 999
    db.commit()
    assert client.get(path, headers=auth).json()["totalCaloriesKcal"] == 248
    planned = client.post(
        path + ":schedule",
        headers={**auth, "If-Match": '"1"'},
        json={"scheduledAt": "2026-12-14T05:00:00Z"},
    )
    assert planned.status_code == 201 and planned.json()["status"] == "planned"
    assert (
        client.put(
            path,
            headers={**auth, "If-Match": '"1"'},
            json={**TEMPLATE, "estimatedCostVnd": 25000},
        ).status_code
        == 200
    )
    assert client.delete(path, headers={**auth, "If-Match": '"2"'}).status_code == 204
    assert client.get(planned.headers["location"], headers=auth).status_code == 200


def test_summary_uses_local_day_and_exact_active_snapshots(client, auth):
    for at in ["2026-12-13T17:00:00Z", "2026-12-14T16:59:59Z", "2026-12-14T17:00:00Z"]:
        result = client.post(
            "/api/v1/meal-logs",
            headers=auth,
            json={
                "mealType": "lunch",
                "loggedAt": at,
                "items": [{"foodId": FOOD, "servings": 0.1}],
            },
        )
        assert result.status_code == 201
    summary = client.get("/api/v1/nutrition-summary?date=2026-12-14", headers=auth)
    assert summary.status_code == 200 and summary.json()["mealCount"] == 2
    assert (
        summary.json()["totalCaloriesKcal"] == 33
        and summary.json()["targetCaloriesKcal"] is None
    )
    last = result.headers["location"]
    assert client.delete(last, headers={**auth, "If-Match": '"1"'}).status_code == 204
    assert (
        client.get("/api/v1/nutrition-summary?date=2026-12-15", headers=auth).json()[
            "mealCount"
        ]
        == 0
    )


def test_last_set_is_private_and_ignores_deleted_sets(client, auth):
    session = client.post(
        "/api/v1/workout-sessions",
        headers=auth,
        json={"title": "Actual", "startedAt": "2026-12-14T01:00:00Z"},
    )
    path = session.headers["location"]
    created = client.post(
        path + "/sets",
        headers={**auth, "If-Match": '"1"'},
        json={"exerciseId": str(EXERCISE_ID), "reps": 8, "weightKg": 25},
    )
    uri = f"/api/v1/exercises/{EXERCISE_ID}/last-set"
    assert client.get(uri, headers=auth).json()["item"]["reps"] == 8
    assert client.get(uri, headers=other_auth(client)).json()["item"] is None
    client.delete(
        path + "/sets/" + created.json()["id"], headers={**auth, "If-Match": '"2"'}
    )
    assert client.get(uri, headers=auth).json()["item"] is None


def test_unfinished_session_does_not_fill_future_weeks(client, auth, db):
    import json
    from datetime import timedelta

    import httpx
    from app.llm_provider import APIKeyProvider
    from app.models import now

    start = now() - timedelta(hours=2)
    session = client.post(
        "/api/v1/workout-sessions",
        headers=auth,
        json={"title": "Open", "startedAt": start.isoformat()},
    )
    assert session.status_code == 201
    monday = now().date() + timedelta(days=14 - now().weekday())
    tue = monday + timedelta(days=1)
    thu = monday + timedelta(days=3)

    def handler(request):
        body = json.loads(request.content)
        prompt = body["messages"][-1]["content"]
        raw_context = prompt.split("\nUser request", 1)[0].rsplit("\n", 1)[-1]
        catalog = json.loads(raw_context)["exerciseCatalog"]
        assert len(catalog) == 1 and catalog[0]["name"] == "Chạy bộ"
        run_code = catalog[0]["exerciseId"]
        run_draft = {
            "rationale": "Hai buổi chạy sáng nhẹ tránh ngày thứ Hai bận.",
            "items": [
                {
                    "kind": "workout",
                    "title": "Chạy bộ",
                    "dayDate": day.isoformat(),
                    "startAt": f"{day.isoformat()}T00:00:00Z",
                    "endAt": f"{day.isoformat()}T00:30:00Z",
                    "payload": {
                        "estimatedDurationMinutes": 30,
                        "exercises": [
                            {"exerciseId": run_code, "sets": 1, "reps": 30}
                        ],
                    },
                }
                for day in (tue, thu)
            ],
        }
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": json.dumps(run_draft)}}]},
        )

    client.app.state.llm_provider = APIKeyProvider(
        api_key="synthetic-key",
        base_url="https://generativelanguage.googleapis.com/v1beta/openai",
        models=("gemini-2.5-flash",),
        transport=httpx.MockTransport(handler),
    )
    client.app.state.groq_provider = APIKeyProvider()
    client.app.state.openrouter_provider = APIKeyProvider()
    path = f"/api/v1/timeline?fromDate={monday}&toDate={monday + timedelta(days=7)}"
    assert not client.get(path, headers=auth).json()["blocks"]
    result = client.post(
        "/api/v1/ai/week-plans",
        headers=auth,
        json={
            "plan": {
                "weekStart": monday.isoformat(),
                "mode": "weekly",
                "goals": {
                    "focus": "Run",
                    "workoutDaysPerWeek": 2,
                    "busySlots": [{"weekday": 1, "start": "00:00", "end": "24:00"}],
                },
            },
            "requestText": "Thêm 2 buổi chạy",
            "model": "automatic",
            "provider": "automatic",
            "shareContext": True,
        },
    )
    assert result.status_code == 201, result.text
    accepted = client.post(
        result.headers["location"] + ":accept",
        json={"acceptAll": True},
        headers={
            **auth,
            "If-Match": result.headers["etag"],
            "Idempotency-Key": "runs-test",
        },
    )
    assert accepted.status_code == 200, accepted.text
    blocks = client.get(path, headers=auth).json()["blocks"]
    assert len(blocks) == 2 and all(b["title"] == "Chạy bộ" for b in blocks)
    assert (
        client.get(session.headers["location"], headers=auth).json()["status"]
        == "in_progress"
    )


def test_weekly_plan_spans_seven_days_and_editor_preserves_unaccepted_ids(client, auth):
    created = client.post(
        "/api/v1/week-plans",
        headers=auth,
        json={
            "weekStart": "2026-12-14",
            "mode": "weekly",
            "goals": {"focus": "Seven days", "workoutDaysPerWeek": 3},
        },
    )
    assert created.status_code == 201, created.text
    items = created.json()["items"]
    assert len(items) == 31 and len({i["dayDate"] for i in items}) == 7
    assert len({i["dayDate"] for i in items if i["kind"] == "workout"}) == 3
    item = next(i for i in items if i["kind"] == "task")
    body = {
        k: v for k, v in item.items() if k not in {"id", "accepted", "createdResources"}
    }
    body["title"] = "Edited task"
    path = created.headers["location"]
    edited = client.patch(
        path + "/items/" + item["id"], headers={**auth, "If-Match": '"1"'}, json=body
    )
    assert edited.status_code == 200, edited.text
    assert {i["id"] for i in edited.json()["items"]} == {i["id"] for i in items}
    assert (
        client.patch(
            path + "/items/" + item["id"],
            headers={**auth, "If-Match": '"1"'},
            json=body,
        ).status_code
        == 412
    )
    accepted = client.post(
        path + ":accept",
        headers={**auth, "If-Match": '"2"', "Idempotency-Key": "weekly-test"},
        json={"acceptAll": False, "itemIds": [item["id"]]},
    )
    assert accepted.status_code == 200, accepted.text
    assert (
        client.patch(
            path + "/items/" + item["id"],
            headers={**auth, "If-Match": '"3"'},
            json=body,
        ).status_code
        == 409
    )


def test_weekly_uses_owned_templates_and_frozen_routine_policy(client, auth, db):
    r = client.post("/api/v1/workout-routines", headers=auth, json=ROUTINE)
    m = client.post("/api/v1/meal-templates", headers=auth, json=TEMPLATE)
    body = {
        "weekStart": "2026-12-14",
        "mode": "weekly",
        "routineId": r.json()["id"],
        "mealTemplateIds": [m.json()["id"]],
        "goals": {"focus": "Reusable", "workoutDaysPerWeek": 2},
    }
    assert (
        client.post(
            "/api/v1/week-plans", headers=other_auth(client), json=body
        ).status_code
        == 404
    )
    p = client.post("/api/v1/week-plans", headers=auth, json=body)
    assert p.status_code == 201, p.text
    response = client.post(
        p.headers["location"] + ":accept",
        headers={**auth, "If-Match": '"1"', "Idempotency-Key": "reusable-week"},
        json={"acceptAll": True},
    )
    assert response.status_code == 200, response.text
    assert len(db.scalars(select(WorkoutSession)).all()) == 2
    timeline = client.get(
        "/api/v1/timeline?fromDate=2026-12-14&toDate=2026-12-21", headers=auth
    ).json()
    assert len(timeline["blocks"]) == 16 and not timeline["conflicts"]
    assert sum(b["kind"] == "workout" for b in timeline["blocks"]) == 2
    assert all(
        s.routine_snapshot["shortDurationMinutes"] == 35
        for s in db.scalars(select(WorkoutSession))
    )


def test_invalid_routine_and_private_library_preconditions(client, auth):
    for change in [
        {"shortDurationMinutes": 90},
        {
            "exercises": [
                {
                    "exerciseId": str(EXERCISE_ID),
                    "sets": 1,
                    "reps": 10,
                    "minimumSets": 2,
                }
            ]
        },
    ]:
        assert (
            client.post(
                "/api/v1/workout-routines", headers=auth, json={**ROUTINE, **change}
            ).status_code
            == 422
        )
    r = client.post("/api/v1/workout-routines", headers=auth, json=ROUTINE)
    other = other_auth(client)
    assert client.get(r.headers["location"], headers=other).status_code == 404
    assert (
        client.delete(
            r.headers["location"], headers={**other, "If-Match": '"1"'}
        ).status_code
        == 404
    )
    assert (
        client.get("/api/v1/workout-routines?size=101", headers=auth).status_code == 422
    )
