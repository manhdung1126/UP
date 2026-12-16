from datetime import datetime
from uuid import UUID
from zoneinfo import ZoneInfo

import pytest
from app.models import (
    Event,
    Food,
    MealLog,
    PlannedMeal,
    PlanningContext,
    Task,
    User,
    WeekPlan,
    WeekPlanItem,
    WorkoutSession,
)
from sqlalchemy import func, select

REQUEST = {
    "weekStart": "2026-12-07",
    "goals": {
        "focus": "Hoàn thành bài tập SOA",
        "workoutDaysPerWeek": 3,
        "maxStudyHoursPerDay": 4,
    },
}


def test_mock_plan_persists_typed_draft_without_actuals_or_context_bump(
    client, auth, db
):
    user_id = UUID(client.get("/api/v1/users/me", headers=auth).json()["id"])
    before = db.get(PlanningContext, user_id).revision
    response = client.post("/api/v1/week-plans", headers=auth, json=REQUEST)
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "draft"
    assert body["source"] == "mock"
    assert len(body["items"]) == 3
    assert {i["kind"] for i in body["items"]} == {"task", "workout", "meal"}
    assert all(i["accepted"] is False for i in body["items"])
    for item in body["items"]:
        assert item["dayDate"] == "2026-12-07"
        start = datetime.fromisoformat(item["startAt"].replace("Z", "+00:00"))
        end = datetime.fromisoformat(item["endAt"].replace("Z", "+00:00"))
        assert start < end
        assert (
            start.astimezone(ZoneInfo("Asia/Ho_Chi_Minh")).date().isoformat()
            == "2026-12-07"
        )
        assert item["payload"]
        if item["kind"] == "meal":
            assert isinstance(item["payload"]["items"][0]["servings"], (int, float))
    get = client.get(response.headers["location"], headers=auth)
    assert get.status_code == 200
    assert get.json() == body
    assert get.headers["etag"] == '"1"'
    db.expire_all()
    assert db.get(PlanningContext, user_id).revision == before
    assert db.get(WeekPlan, UUID(body["id"])).context_revision == before
    for model in [Task, Event, WorkoutSession, MealLog, PlannedMeal]:
        assert (
            db.scalar(
                select(func.count()).select_from(model).where(model.user_id == user_id)
            )
            == 0
        )
    assert (
        client.post(
            f"/api/v1/week-plans/{body['id']}:accept",
            headers=auth,
            json={"acceptAll": True},
        ).status_code
        == 400
    )


def test_export_prompt_has_structured_context_without_identity_or_free_text(
    client, auth, db
):
    user = db.scalar(select(User))
    request = {
        **REQUEST,
        "mode": "byoai-export",
        "goals": {
            **REQUEST["goals"],
            "focus": f"Email {user.email} cho {user.display_name}",
            "notes": "SECRET_PERSONAL_NOTE",
        },
    }
    response = client.post("/api/v1/week-plans", headers=auth, json=request)
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "awaiting-input"
    assert body["source"] == "byoai-import"
    assert body["items"] == []
    prompt = body["exportPrompt"]
    assert "2026-12-07" in prompt
    assert user.email not in prompt
    assert user.display_name not in prompt
    assert "SECRET_PERSONAL_NOTE" not in prompt
    assert "exerciseId" in prompt and "foodId" in prompt


def test_week_plan_rejects_bad_dates_modes_and_goals(client, auth):
    for request in [
        {**REQUEST, "weekStart": "2026-12-08"},
        {**REQUEST, "mode": "paid-provider"},
        {**REQUEST, "goals": {**REQUEST["goals"], "focus": "   "}},
        {**REQUEST, "goals": {**REQUEST["goals"], "workoutDaysPerWeek": 8}},
        {**REQUEST, "goals": {**REQUEST["goals"], "dailyCalorieTargetKcal": 1199}},
        {**REQUEST, "goals": {**REQUEST["goals"], "maxStudyHoursPerDay": 15}},
    ]:
        assert (
            client.post("/api/v1/week-plans", headers=auth, json=request).status_code
            == 422
        )


def test_mock_missing_catalog_reference_does_not_persist_draft(client, auth, db):
    food = db.get(Food, UUID("1a2b3c4d-1111-4a2b-8c3d-000000000101"))
    db.delete(food)
    db.commit()
    response = client.post("/api/v1/week-plans", headers=auth, json=REQUEST)
    assert response.status_code == 409
    assert db.scalar(select(func.count()).select_from(WeekPlan)) == 0


def test_mock_zero_goals_omits_workout_and_study_and_allergy_unknown_is_blocked(
    client, auth, db
):
    request = {
        **REQUEST,
        "goals": {
            **REQUEST["goals"],
            "workoutDaysPerWeek": 0,
            "maxStudyHoursPerDay": 0,
        },
    }
    response = client.post("/api/v1/week-plans", headers=auth, json=request)
    assert response.status_code == 201
    assert [i["kind"] for i in response.json()["items"]] == ["meal"]
    profile = {
        "age": 21,
        "sex": "male",
        "heightCm": 172,
        "weightKg": 68,
        "activityLevel": "moderate",
        "goal": "maintain",
        "allergies": ["peanut"],
    }
    assert (
        client.put("/api/v1/nutrition-profile", headers=auth, json=profile).status_code
        == 200
    )
    before = db.scalar(select(func.count()).select_from(WeekPlan))
    assert (
        client.post("/api/v1/week-plans", headers=auth, json=REQUEST).status_code == 422
    )
    assert db.scalar(select(func.count()).select_from(WeekPlan)) == before


def test_target_above_plan_goal_limit_returns_validation_error_without_partial_plan(
    client, auth, db
):
    profile = {
        "age": 18,
        "sex": "male",
        "heightCm": 250,
        "weightKg": 300,
        "activityLevel": "very_active",
        "goal": "maintain",
    }
    assert (
        client.put("/api/v1/nutrition-profile", headers=auth, json=profile).status_code
        == 200
    )
    response = client.post("/api/v1/week-plans", headers=auth, json=REQUEST)
    assert response.status_code == 422
    assert db.scalar(select(func.count()).select_from(WeekPlan)) == 0


def test_export_uses_computed_target_and_busy_windows_without_private_titles(
    client, auth, db
):
    profile = {
        "age": 21,
        "sex": "male",
        "heightCm": 172,
        "weightKg": 68,
        "activityLevel": "moderate",
        "goal": "maintain",
    }
    assert (
        client.put("/api/v1/nutrition-profile", headers=auth, json=profile).status_code
        == 200
    )
    event = client.post(
        "/api/v1/events",
        headers=auth,
        json={
            "title": "PRIVATE_EVENT_TITLE",
            "startAt": "2026-12-07T02:00:00Z",
            "endAt": "2026-12-07T03:00:00Z",
        },
    )
    assert event.status_code == 201
    response = client.post(
        "/api/v1/week-plans", headers=auth, json={**REQUEST, "mode": "byoai-export"}
    )
    assert response.status_code == 201
    import json

    prompt = response.json()["exportPrompt"]
    data = json.loads(prompt.split("\n", 1)[1])
    assert data["goals"]["dailyCalorieTargetKcal"] == 2565
    assert data["busyWindows"] == [
        {"startAt": "2026-12-07T02:00:00+00:00", "endAt": "2026-12-07T03:00:00+00:00"}
    ]
    assert "PRIVATE_EVENT_TITLE" not in prompt


@pytest.mark.parametrize(
    "mode,confirmed", [("mock", False), ("mock", True), ("byoai-export", False)]
)
def test_delete_saved_plan_preserves_calendar_and_checks_version(
    client, auth, db, mode, confirmed
):
    from test_core import credentials

    created = client.post(
        "/api/v1/week-plans", headers=auth, json={**REQUEST, "mode": mode}
    )
    assert created.status_code == 201, created.text
    url = created.headers["location"]
    if confirmed:
        accepted = client.post(
            url + ":accept",
            headers={
                **auth,
                "If-Match": created.headers["etag"],
                "Idempotency-Key": "delete-saved",
            },
            json={"acceptAll": True},
        )
        assert accepted.status_code == 200, accepted.text
    current = client.get(url, headers=auth)
    _, other = credentials(client)
    assert (
        client.delete(
            url,
            headers={
                "Authorization": "Bearer " + other["accessToken"],
                "If-Match": current.headers["etag"],
            },
        ).status_code
        == 404
    )
    assert client.delete(url, headers=auth).status_code == 428
    assert client.delete(url, headers={**auth, "If-Match": '"999"'}).status_code == 412
    uid = UUID(client.get("/api/v1/users/me", headers=auth).json()["id"])
    db.expire_all()
    before_revision = db.get(PlanningContext, uid).revision

    def counts():
        return [
            db.scalar(select(func.count()).select_from(model))
            for model in (Task, Event, WorkoutSession, MealLog, PlannedMeal)
        ]

    before = counts()
    response = client.delete(url, headers={**auth, "If-Match": current.headers["etag"]})
    assert response.status_code == 204, response.text
    assert client.get(url, headers=auth).status_code == 404
    assert (
        client.delete(
            url, headers={**auth, "If-Match": current.headers["etag"]}
        ).status_code
        == 404
    )
    assert not client.get("/api/v1/week-plans", headers=auth).json()["items"]
    db.expire_all()
    assert counts() == before
    assert db.get(PlanningContext, uid).revision == before_revision
    assert db.scalar(select(func.count()).select_from(WeekPlanItem)) == 0
    if confirmed:
        assert sum(before) > 0
