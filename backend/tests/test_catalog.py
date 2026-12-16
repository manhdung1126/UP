from decimal import Decimal
from uuid import UUID

from app.catalog import cofid_id, reference_foods
from app.models import Food
from app.seed import seed
from sqlalchemy import func, select


def test_reference_seed_is_idempotent_and_preserves_existing_fixture(db):
    fixture = db.get(Food, UUID("1a2b3c4d-1111-4a2b-8c3d-000000000101"))
    original = (fixture.name, fixture.calories_kcal, fixture.protein_g)
    seed(db)
    seed(db)
    assert db.scalar(select(func.count()).select_from(Food)) == 26
    assert (fixture.name, fixture.calories_kcal, fixture.protein_g) == original
    chicken = db.get(Food, cofid_id("18-323"))
    assert chicken.calories_kcal == 148
    assert chicken.protein_g == Decimal("32.0")
    assert chicken.serving_size == 100 and chicken.serving_unit == "g"
    assert chicken.allergen_data_known is False and chicken.allergens == []
    assert "Chicken, breast, grilled without skin, meat only" in chicken.source
    assert "OGL-UK-3.0" in chicken.source


def test_reference_meal_uses_published_values_and_retains_snapshot(client, auth, db):
    identifier = cofid_id("11-862")
    response = client.post(
        "/api/v1/meal-logs",
        headers=auth,
        json={
            "mealType": "lunch",
            "loggedAt": "2026-12-14T05:00:00Z",
            "items": [{"foodId": str(identifier), "servings": 1.5}],
        },
    )
    assert response.status_code == 201
    assert response.json()["totalCaloriesKcal"] == 197  # 131 * 1.5, half-up
    assert response.json()["totalCarbsG"] == 46.65
    food = db.get(Food, identifier)
    food.calories_kcal = 999
    db.commit()
    saved = client.get(response.headers["location"], headers=auth)
    assert saved.json()["totalCaloriesKcal"] == 197
    assert saved.json()["items"][0]["servingSize"] == 100


def test_reference_seed_never_overwrites_modified_catalog_data(db):
    import pytest

    food = db.get(Food, cofid_id("13-570"))
    food.calories_kcal = 999
    db.flush()
    with pytest.raises(ValueError, match="preserve data"):
        seed(db)
    assert food.calories_kcal == 999


def test_reference_projection_has_distinct_prep_states_and_unknown_allergens():
    foods = reference_foods()
    assert len({f["id"] for f in foods}) == 24
    assert all(f["allergen_data_known"] is False for f in foods)
    raw_oats = next(f for f in foods if f["id"] == cofid_id("11-788"))
    cooked_oats = next(f for f in foods if f["id"] == cofid_id("11-789"))
    assert raw_oats["calories_kcal"] == 381
    assert cooked_oats["calories_kcal"] == 84


def test_idempotent_seed_batches_catalog_reads_instead_of_one_query_per_food(db):
    from sqlalchemy import event

    reads = []

    def observe(conn, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith("SELECT"):
            reads.append(statement)

    event.listen(db.bind, "before_cursor_execute", observe)
    try:
        seed(db)
    finally:
        event.remove(db.bind, "before_cursor_execute", observe)
    assert len(reads) <= 4


def test_reference_projection_drift_is_rejected_before_seeding(tmp_path, monkeypatch):
    import pytest
    from app import catalog

    altered = tmp_path / "foods.json"
    altered.write_bytes(catalog.DATA.read_bytes() + b" ")
    catalog.reference_foods.cache_clear()
    monkeypatch.setattr(catalog, "DATA", altered)
    try:
        with pytest.raises(ValueError, match="checksum differs"):
            catalog.reference_foods()
    finally:
        catalog.reference_foods.cache_clear()
