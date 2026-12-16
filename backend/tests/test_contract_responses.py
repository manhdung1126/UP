import json
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

from app.models import PlannedMeal
from app.seed import EXERCISE_ID
from jsonschema import Draft4Validator, FormatChecker
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT4

ROOT = Path(__file__).resolve().parents[2]


def normalize(value):
    if isinstance(value, list):
        return [normalize(item) for item in value]
    if not isinstance(value, dict):
        return value
    result = {key: normalize(item) for key, item in value.items() if key != "nullable"}
    if value.get("nullable"):
        return {"anyOf": [result, {"type": "null"}]}
    return result


def test_all_62_implemented_operations_return_contract_responses(client, db):
    contract = normalize(json.loads((ROOT / "api/openapi.bundle.json").read_text()))
    registry = Registry().with_resource(
        "urn:up", Resource.from_contents(contract, default_specification=DRAFT4)
    )
    checked = set()

    def call(method, path, body=None, headers=None, route=None):
        response = client.request(method, path, json=body, headers=headers)
        assert response.status_code < 300, (method, path, response.text)
        relative = route or path.removeprefix("/api/v1")
        operation = contract["paths"][relative][method.lower()]
        spec_response = operation["responses"][str(response.status_code)]
        media = spec_response.get("content", {}).get("application/json")
        if media:
            validator = Draft4Validator(
                media["schema"],
                registry=registry,
                format_checker=FormatChecker(),
                _resolver=registry.resolver("urn:up"),
            )
            validator.validate(response.json())
        else:
            assert response.content == b""
        checked.add((method, relative))
        return response

    credentials = {
        "email": f"{uuid4()}@example.test",
        "password": "correct-password-123",
        "displayName": "Contract User",
    }
    user = call("POST", "/api/v1/auth/register", credentials).json()
    pair = call(
        "POST",
        "/api/v1/auth/login",
        {"email": credentials["email"], "password": credentials["password"]},
    ).json()
    pair = call(
        "POST", "/api/v1/auth/refresh", {"refreshToken": pair["refreshToken"]}
    ).json()
    auth = {"Authorization": "Bearer " + pair["accessToken"]}
    call(
        "GET",
        "/api/v1/timeline?fromDate=2026-12-14&toDate=2026-12-15",
        headers=auth,
        route="/timeline",
    )
    call("GET", "/api/v1/users/me", headers=auth)
    task = call("POST", "/api/v1/tasks", {"title": "Task"}, auth).json()
    call("GET", "/api/v1/tasks", headers=auth)
    task_path = "/api/v1/tasks/" + task["id"]
    call("GET", task_path, headers=auth, route="/tasks/{id}")
    call(
        "PATCH",
        task_path,
        {"status": "done"},
        {**auth, "If-Match": '"1"'},
        "/tasks/{id}",
    )
    event = call(
        "POST",
        "/api/v1/events",
        {
            "title": "Event",
            "taskId": task["id"],
            "startAt": "2026-12-07T11:00:00Z",
            "endAt": "2026-12-07T12:00:00Z",
        },
        auth,
    )
    call("GET", "/api/v1/events", headers=auth)
    call("GET", event.headers["location"], headers=auth, route="/events/{id}")
    call("DELETE", task_path, headers={**auth, "If-Match": '"2"'}, route="/tasks/{id}")
    call("GET", "/api/v1/exercises", headers=auth)
    call(
        "GET",
        "/api/v1/exercises/" + str(EXERCISE_ID),
        headers=auth,
        route="/exercises/{id}",
    )
    session = call(
        "POST",
        "/api/v1/workout-sessions",
        {"title": "Workout", "startedAt": "2026-12-07T11:00:00Z"},
        auth,
    )
    session_path = session.headers["location"]
    call("GET", "/api/v1/workout-sessions", headers=auth)
    call("GET", session_path, headers=auth, route="/workout-sessions/{id}")
    call(
        "POST",
        session_path + "/sets",
        {"exerciseId": str(EXERCISE_ID), "reps": 10, "weightKg": 50},
        {**auth, "If-Match": '"1"'},
        "/workout-sessions/{id}/sets",
    )
    call(
        "PATCH",
        session_path,
        {"endedAt": "2026-12-07T12:00:00Z"},
        {**auth, "If-Match": '"2"'},
        "/workout-sessions/{id}",
    )
    call("GET", "/api/v1/foods", headers=auth)
    profile = {
        "age": 21,
        "sex": "male",
        "heightCm": 172,
        "weightKg": 68,
        "activityLevel": "moderate",
        "goal": "maintain",
    }
    call("PUT", "/api/v1/nutrition-profile", profile, auth)
    call("GET", "/api/v1/nutrition-profile", headers=auth)
    call("GET", "/api/v1/nutrition-profile/targets", headers=auth)
    planned = PlannedMeal(
        user_id=UUID(user["id"]),
        title="Planned meal",
        status="planned",
        scheduled_at=datetime(2026, 12, 7, 5, 30, tzinfo=UTC),
        estimated_duration_minutes=30,
        snapshot={
            "mealType": "lunch",
            "items": [
                {"foodId": "1a2b3c4d-1111-4a2b-8c3d-000000000101", "servings": 1}
            ],
        },
    )
    db.add(planned)
    db.commit()
    call(
        "GET",
        "/api/v1/planned-meals/" + str(planned.id),
        headers=auth,
        route="/planned-meals/{id}",
    )
    meal = call(
        "POST",
        "/api/v1/meal-logs",
        {
            "mealType": "lunch",
            "loggedAt": "2026-12-07T05:30:00Z",
            "plannedMealId": str(planned.id),
            "items": [
                {"foodId": "1a2b3c4d-1111-4a2b-8c3d-000000000101", "servings": 1.5}
            ],
        },
        auth,
    )
    call("GET", "/api/v1/meal-logs", headers=auth)
    call("GET", meal.headers["location"], headers=auth, route="/meal-logs/{id}")
    plan = call(
        "POST",
        "/api/v1/week-plans",
        {
            "weekStart": "2026-12-14",
            "goals": {"focus": "Study", "workoutDaysPerWeek": 3},
        },
        auth,
    )
    call("GET", plan.headers["location"], headers=auth, route="/week-plans/{id}")
    call(
        "POST",
        plan.headers["location"] + ":accept",
        {"acceptAll": True},
        {
            **auth,
            "If-Match": plan.headers["etag"],
            "Idempotency-Key": "contract-accept",
        },
        "/week-plans/{id}:accept",
    )
    exported = call(
        "POST",
        "/api/v1/week-plans",
        {
            "weekStart": "2026-12-14",
            "mode": "byoai-export",
            "goals": {"focus": "Contract import", "workoutDaysPerWeek": 0},
        },
        auth,
    )
    imported = call(
        "POST",
        exported.headers["location"] + ":import",
        {
            "items": [
                {
                    "kind": "task",
                    "title": "Imported",
                    "dayDate": "2026-12-15",
                    "startAt": "2026-12-15T02:00:00Z",
                    "endAt": "2026-12-15T03:00:00Z",
                    "payload": {"priority": "medium", "estimateMinutes": 60},
                }
            ]
        },
        {**auth, "If-Match": exported.headers["etag"]},
        "/week-plans/{id}:import",
    )
    call(
        "POST",
        exported.headers["location"] + ":reject",
        headers={**auth, "If-Match": imported.headers["etag"]},
        route="/week-plans/{id}:reject",
    )
    # Seven UX operations, validated against the published response contract.
    changed_event = call(
        "PATCH",
        event.headers["location"],
        {"title": "Corrected event"},
        {**auth, "If-Match": '"2"'},
        "/events/{id}",
    )
    call(
        "DELETE",
        event.headers["location"],
        headers={**auth, "If-Match": changed_event.headers["etag"]},
        route="/events/{id}",
    )
    saved_set = client.get(session_path, headers=auth).json()["sets"][0]
    set_path = session_path + "/sets/" + saved_set["id"]
    corrected_set = call(
        "PATCH",
        set_path,
        {"reps": 8},
        {**auth, "If-Match": '"3"'},
        "/workout-sessions/{id}/sets/{setId}",
    )
    call(
        "DELETE",
        set_path,
        headers={**auth, "If-Match": corrected_set.headers["etag"]},
        route="/workout-sessions/{id}/sets/{setId}",
    )
    corrected_meal = call(
        "PUT",
        meal.headers["location"],
        {
            "mealType": "lunch",
            "loggedAt": "2026-12-07T05:30:00Z",
            "items": [
                {"foodId": "1a2b3c4d-1111-4a2b-8c3d-000000000101", "servings": 1}
            ],
        },
        {**auth, "If-Match": '"1"'},
        "/meal-logs/{id}",
    )
    call(
        "DELETE",
        meal.headers["location"],
        headers={**auth, "If-Match": corrected_meal.headers["etag"]},
        route="/meal-logs/{id}",
    )
    call("GET", "/api/v1/week-plans", headers=auth)
    from test_reusable import ROUTINE, TEMPLATE

    call(
        "POST",
        "/api/v1/foods",
        {
            "name": "User food",
            "servingSize": 100,
            "servingUnit": "g",
            "caloriesKcal": 123,
            "proteinG": 10,
            "carbsG": 12,
            "fatG": 4,
            "source": "Label",
        },
        auth,
    )
    call(
        "GET",
        "/api/v1/nutrition-summary?date=2026-12-07",
        headers=auth,
        route="/nutrition-summary",
    )
    call(
        "GET",
        f"/api/v1/exercises/{EXERCISE_ID}/last-set",
        headers=auth,
        route="/exercises/{id}/last-set",
    )
    for resource, payload in [
        ("workout-routines", ROUTINE),
        ("meal-templates", TEMPLATE),
    ]:
        created = call("POST", "/api/v1/" + resource, payload, auth)
        uri = created.headers["location"]
        call("GET", "/api/v1/" + resource, headers=auth)
        call("GET", uri, headers=auth, route="/" + resource + "/{id}")
        changed = call(
            "PUT",
            uri,
            {**payload, "title": "Edited library"},
            {**auth, "If-Match": '"1"'},
            "/" + resource + "/{id}",
        )
        call(
            "POST",
            uri + ":schedule",
            {"scheduledAt": "2027-01-04T10:00:00Z"},
            {**auth, "If-Match": changed.headers["etag"]},
            "/" + resource + "/{id}:schedule",
        )
        call(
            "DELETE",
            uri,
            headers={**auth, "If-Match": changed.headers["etag"]},
            route="/" + resource + "/{id}",
        )
    edit_plan = call(
        "POST",
        "/api/v1/week-plans",
        {
            "weekStart": "2027-02-01",
            "goals": {"focus": "Edit", "workoutDaysPerWeek": 1},
        },
        auth,
    )
    item = edit_plan.json()["items"][0]
    body = {
        k: v for k, v in item.items() if k not in {"id", "accepted", "createdResources"}
    }
    call(
        "PATCH",
        edit_plan.headers["location"] + "/items/" + item["id"],
        {**body, "title": "Edited draft"},
        {**auth, "If-Match": '"1"'},
        "/week-plans/{id}/items/{item_id}",
    )
    from test_rescue import golden
    from test_reusable import other_auth

    rescue_auth = other_auth(client)

    rescue_body, _, _, _ = golden(client, rescue_auth)
    first = call("POST", "/api/v1/rescue-proposals", rescue_body, rescue_auth)
    second = call("POST", "/api/v1/rescue-proposals", rescue_body, rescue_auth)
    call(
        "GET",
        first.headers["location"],
        headers=rescue_auth,
        route="/rescue-proposals/{id}",
    )
    call(
        "POST",
        second.headers["location"] + ":reject",
        headers={**rescue_auth, "If-Match": second.headers["etag"]},
        route="/rescue-proposals/{id}:reject",
    )
    call(
        "POST",
        first.headers["location"] + ":apply",
        {"optionId": first.json()["proposal"]["options"][0]["id"]},
        {
            **rescue_auth,
            "If-Match": first.headers["etag"],
            "Idempotency-Key": "contract-rescue",
        },
        "/rescue-proposals/{id}:apply",
    )
    call(
        "POST",
        "/api/v1/auth/login",
        {"email": credentials["email"], "password": credentials["password"]},
    )
    call("POST", "/api/v1/auth/session", headers={"Origin": "http://testserver"})
    call("POST", "/api/v1/auth/logout", headers={"Origin": "http://testserver"})
    assert len(checked) == 62
