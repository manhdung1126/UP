from datetime import UTC, datetime
from uuid import UUID, uuid4

from app.models import Food, MealLog, NutritionProfile, PlannedMeal, PlanningContext
from sqlalchemy import event, func, select

CHICKEN = "1a2b3c4d-1111-4a2b-8c3d-000000000101"
RICE = "1a2b3c4d-1111-4a2b-8c3d-000000000102"
PROFILE = {
    "age": 21,
    "sex": "male",
    "heightCm": 172,
    "weightKg": 68,
    "activityLevel": "moderate",
    "goal": "maintain",
}


def meal(items=None, **extra):
    return {
        "mealType": "lunch",
        "loggedAt": "2026-12-07T05:30:00Z",
        "items": items or [{"foodId": CHICKEN, "servings": 1.5}],
        **extra,
    }


def test_food_catalog_is_honest_and_allergen_filter_fails_closed(client, auth):
    response = client.get("/api/v1/foods", headers=auth)
    assert response.status_code == 200
    foods = response.json()["items"]
    assert len(foods) >= 2
    assert response.json()["total"] == 26
    assert any("CoFID 2021" in f["source"] for f in foods)
    fixtures = client.get("/api/v1/foods?size=100", headers=auth).json()["items"]
    assert sum("fixture" in f["source"].lower() for f in fixtures) == 2
    assert all(f["allergenDataKnown"] is False for f in foods)
    filtered = client.get("/api/v1/foods?excludeAllergen=peanut", headers=auth)
    assert filtered.status_code == 200
    assert filtered.json()["items"] == []
    assert client.get("/api/v1/foods?size=101", headers=auth).status_code == 422
    assert client.get("/api/v1/foods?sort=invalid", headers=auth).status_code == 422


def test_profile_preconditions_targets_and_context_revision(client, auth, db):
    assert client.get("/api/v1/nutrition-profile", headers=auth).status_code == 404
    first = client.put("/api/v1/nutrition-profile", headers=auth, json=PROFILE)
    assert first.status_code == 200
    assert first.headers["etag"] == '"1"'
    assert first.json()["heightCm"] == 172
    assert first.json()["weightKg"] == 68
    target = client.get("/api/v1/nutrition-profile/targets", headers=auth)
    assert target.status_code == 200
    # 680 + 1075 - 105 + 5 = 1655; 1655 * 1.55 = 2565.25.
    assert target.json()["bmrKcal"] == 1655
    assert target.json()["tdeeKcal"] == 2565
    assert target.json()["targetCaloriesKcal"] == 2565
    assert target.json()["proteinG"] == 136
    assert (
        client.put("/api/v1/nutrition-profile", headers=auth, json=PROFILE).status_code
        == 428
    )
    assert (
        client.put(
            "/api/v1/nutrition-profile",
            headers={**auth, "If-Match": '"0"'},
            json=PROFILE,
        ).status_code
        == 412
    )
    updated = client.put(
        "/api/v1/nutrition-profile",
        headers={**auth, "If-Match": '"1"'},
        json={**PROFILE, "goal": "lose"},
    )
    assert updated.status_code == 200
    assert updated.headers["etag"] == '"2"'
    profile = db.scalar(select(NutritionProfile))
    assert db.get(PlanningContext, profile.user_id).revision == 2
    for field, value in [("age", 17), ("heightCm", 99), ("weightKg", 301)]:
        assert (
            client.put(
                "/api/v1/nutrition-profile",
                headers=auth,
                json={**PROFILE, field: value},
            ).status_code
            == 422
        )


def test_meal_snapshot_rounds_total_once_and_survives_catalog_change(client, auth, db):
    response = client.post(
        "/api/v1/meal-logs",
        headers=auth,
        json=meal(
            [{"foodId": CHICKEN, "servings": 0.1}, {"foodId": RICE, "servings": 0.1}]
        ),
    )
    assert response.status_code == 201
    body = response.json()
    # 16.5 + 19.5 = 36, not independently rounded 17 + 20.
    assert body["totalCaloriesKcal"] == 36
    assert [i["caloriesKcal"] for i in body["items"]] == [17, 20]
    assert body["items"][0]["servingSize"] == 100
    assert response.headers["location"] == f"/api/v1/meal-logs/{body['id']}"
    original = db.get(Food, UUID(CHICKEN))
    original.name = "Changed later"
    original.calories_kcal = 999
    db.commit()
    reread = client.get(response.headers["location"], headers=auth)
    assert reread.status_code == 200
    assert reread.json()["items"][0]["foodName"] == body["items"][0]["foodName"]
    assert reread.json()["totalCaloriesKcal"] == 36


def test_meal_validation_rolls_back_and_local_date_filter(client, auth, db):
    before = db.scalar(select(func.count()).select_from(MealLog))
    bad = meal(
        [{"foodId": CHICKEN, "servings": 1}, {"foodId": str(uuid4()), "servings": 1}]
    )
    assert client.post("/api/v1/meal-logs", headers=auth, json=bad).status_code == 422
    assert db.scalar(select(func.count()).select_from(MealLog)) == before
    for servings in [0, 0.099, 50.1]:
        assert (
            client.post(
                "/api/v1/meal-logs",
                headers=auth,
                json=meal([{"foodId": CHICKEN, "servings": servings}]),
            ).status_code
            == 422
        )
    assert (
        client.post(
            "/api/v1/meal-logs", headers=auth, json=meal(loggedAt="2026-12-07T05:30:00")
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/meal-logs", headers=auth, json=meal(totalCaloriesKcal=100)
        ).status_code
        == 422
    )
    created = client.post(
        "/api/v1/meal-logs", headers=auth, json=meal(loggedAt="2026-12-06T18:30:00Z")
    )
    assert created.status_code == 201
    assert (
        client.get("/api/v1/meal-logs?date=2026-12-07", headers=auth).json()["total"]
        == 1
    )
    assert (
        client.get("/api/v1/meal-logs?date=2026-12-06", headers=auth).json()["total"]
        == 0
    )


def test_planned_meal_logs_once_atomically(client, auth, db):
    user_id = UUID(client.get("/api/v1/users/me", headers=auth).json()["id"])
    planned = PlannedMeal(
        user_id=user_id,
        title="Bữa dự kiến",
        status="planned",
        scheduled_at=datetime(2026, 12, 7, 5, 30, tzinfo=UTC),
        estimated_duration_minutes=30,
        snapshot={"mealType": "lunch", "items": [{"foodId": CHICKEN, "servings": 1.5}]},
    )
    db.add(planned)
    db.commit()
    planned_id = str(planned.id)
    before = client.get(f"/api/v1/planned-meals/{planned_id}", headers=auth)
    assert before.status_code == 200
    assert before.json()["status"] == "planned"
    assert before.json()["items"][0]["servings"] == 1.5
    invalid = client.post(
        "/api/v1/meal-logs",
        headers=auth,
        json=meal([{"foodId": str(uuid4()), "servings": 1}], plannedMealId=planned_id),
    )
    assert invalid.status_code == 422
    assert (
        client.get(f"/api/v1/planned-meals/{planned_id}", headers=auth).json()["status"]
        == "planned"
    )
    created = client.post(
        "/api/v1/meal-logs", headers=auth, json=meal(plannedMealId=planned_id)
    )
    assert created.status_code == 201
    assert created.json()["plannedMealId"] == planned_id
    after = client.get(f"/api/v1/planned-meals/{planned_id}", headers=auth)
    assert after.json()["status"] == "logged"
    assert after.headers["etag"] == '"2"'
    assert (
        client.post(
            "/api/v1/meal-logs", headers=auth, json=meal(plannedMealId=planned_id)
        ).status_code
        == 409
    )
    assert (
        db.scalar(
            select(func.count())
            .select_from(MealLog)
            .where(MealLog.planned_meal_id == UUID(planned_id))
        )
        == 1
    )


def test_extreme_valid_profiles_keep_exact_formula_and_nonnegative_macros(client, auth):
    cases = [
        (
            {
                "age": 100,
                "sex": "female",
                "heightCm": 100,
                "weightKg": 30,
                "activityLevel": "sedentary",
                "goal": "maintain",
            },
            {
                "bmrKcal": 264,
                "tdeeKcal": 317,
                "targetCaloriesKcal": 1200,
                "proteinG": 60,
                "fatG": 40,
                "carbsG": 150,
            },
        ),
        (
            {
                "age": 100,
                "sex": "female",
                "heightCm": 100,
                "weightKg": 300,
                "activityLevel": "sedentary",
                "goal": "maintain",
            },
            {
                "bmrKcal": 2964,
                "tdeeKcal": 3557,
                "targetCaloriesKcal": 3557,
                "proteinG": 356,
                "fatG": 119,
                "carbsG": 267,
            },
        ),
    ]
    etag = None
    for profile, expected in cases:
        response = client.put(
            "/api/v1/nutrition-profile",
            headers={**auth, **({"If-Match": etag} if etag else {})},
            json=profile,
        )
        assert response.status_code == 200
        etag = response.headers["etag"]
        target = client.get("/api/v1/nutrition-profile/targets", headers=auth)
        assert target.status_code == 200
        assert {key: target.json()[key] for key in expected} == expected
    for invalid in ["NaN", "Infinity"]:
        assert (
            client.put(
                "/api/v1/nutrition-profile",
                headers=auth,
                json={**PROFILE, "weightKg": invalid},
            ).status_code
            == 422
        )


def test_private_nutrition_and_week_plan_references_are_owner_scoped(client, auth, db):
    owner = UUID(client.get("/api/v1/users/me", headers=auth).json()["id"])
    planned = PlannedMeal(
        user_id=owner,
        title="Private meal",
        status="planned",
        scheduled_at=datetime(2026, 12, 7, 5, 30, tzinfo=UTC),
        estimated_duration_minutes=30,
        snapshot={"mealType": "lunch", "items": [{"foodId": CHICKEN, "servings": 1}]},
    )
    db.add(planned)
    db.commit()
    original_meal = client.post("/api/v1/meal-logs", headers=auth, json=meal()).json()
    plan = client.post(
        "/api/v1/week-plans",
        headers=auth,
        json={
            "weekStart": "2026-12-07",
            "goals": {"focus": "SOA", "workoutDaysPerWeek": 1},
        },
    ).json()
    email = f"{uuid4()}@example.test"
    password = "another-long-password"
    assert (
        client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": password, "displayName": "Other person"},
        ).status_code
        == 201
    )
    token = client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    ).json()["accessToken"]
    other = {"Authorization": f"Bearer {token}"}
    for path in [
        f"/api/v1/meal-logs/{original_meal['id']}",
        f"/api/v1/planned-meals/{planned.id}",
        f"/api/v1/week-plans/{plan['id']}",
    ]:
        assert client.get(path, headers=other).status_code == 404
    assert (
        client.post(
            "/api/v1/meal-logs", headers=other, json=meal(plannedMealId=str(planned.id))
        ).status_code
        == 404
    )
    assert client.get("/api/v1/meal-logs", headers=other).json()["total"] == 0
    assert client.get("/api/v1/meal-logs").status_code == 401
    assert client.get("/api/v1/foods").status_code == 401


def test_meal_list_avoids_n_plus_one_and_paginates_parents(client, auth):
    created_ids = []
    for hour in range(1, 6):
        created = client.post(
            "/api/v1/meal-logs",
            headers=auth,
            json=meal(
                [{"foodId": CHICKEN, "servings": 1}, {"foodId": RICE, "servings": 1.5}],
                loggedAt=f"2026-12-07T0{hour}:00:00Z",
            ),
        )
        assert created.status_code == 201
        created_ids.append(created.json()["id"])

    statements = []

    def count_sql(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    event.listen(client.app.state.engine, "before_cursor_execute", count_sql)
    try:
        listed = client.get("/api/v1/meal-logs?page=1&size=2", headers=auth)
        assert listed.status_code == 200
        assert len(statements) <= 4
        assert sum("meal_log_items" in s for s in statements) == 1
        body = listed.json()
        assert body["total"] == 5
        assert len(body["items"]) == 2
        assert [entry["id"] for entry in body["items"]] == [
            created_ids[-1],
            created_ids[-2],
        ]
        assert all(len(entry["items"]) == 2 for entry in body["items"])
        assert [item["foodId"] for item in body["items"][0]["items"]] == [CHICKEN, RICE]
        assert body["items"][0]["totalCaloriesKcal"] == 458

        statements.clear()
        listed_all = client.get("/api/v1/meal-logs?page=1&size=5", headers=auth)
        assert listed_all.status_code == 200
        assert len(statements) <= 4
        assert sum("meal_log_items" in s for s in statements) == 1
        all_body = listed_all.json()
        assert len(all_body["items"]) == 5

        statements.clear()
        detail = client.get(f"/api/v1/meal-logs/{created_ids[0]}", headers=auth)
        assert detail.status_code == 200
        assert len(statements) <= 3
        assert sum("meal_log_items" in s for s in statements) == 1
        assert [item["foodId"] for item in detail.json()["items"]] == [CHICKEN, RICE]

        statements.clear()
        empty = client.get("/api/v1/meal-logs?date=2026-12-08", headers=auth)
        assert empty.status_code == 200
        assert len(statements) <= 4
        assert empty.json()["items"] == []
        assert empty.json()["total"] == 0
    finally:
        event.remove(client.app.state.engine, "before_cursor_execute", count_sql)
