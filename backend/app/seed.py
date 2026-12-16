import json
import os
from decimal import Decimal
from pathlib import Path
from uuid import NAMESPACE_URL, UUID, uuid5

from sqlalchemy import create_engine, or_, select
from sqlalchemy.orm import Session

from .catalog import reference_foods
from .fitness import RUN_ID
from .models import Exercise, Food

ROOT = Path(__file__).resolve().parents[2]
EXERCISE_ID = UUID("5af44b30-3f2e-4c55-86d1-64df1c89bc01")


def seed(db):
    text = (ROOT / "docs/data/exercises.js").read_text()
    records = json.loads(text[text.index("[") : text.rindex("]") + 1])
    # Reuse the reviewed initial catalogue, with stable API UUIDs and retained source IDs.
    records = [r for r in records if not r["id"].startswith("WGER_")][:24]
    existing_exercises = list(
        db.execute(
            select(Exercise.id, Exercise.source_id).where(
                or_(
                    Exercise.id == RUN_ID,
                    Exercise.source_id.in_(["UP_RUNNING", *(r["id"] for r in records)]),
                )
            )
        )
    )
    existing_ids = {row[0] for row in existing_exercises}
    existing_sources = {row[1] for row in existing_exercises}
    if RUN_ID not in existing_ids and "UP_RUNNING" not in existing_sources:
        db.add(
            Exercise(
                id=RUN_ID,
                source_id="UP_RUNNING",
                name="Chạy bộ",
                equipment="Không cần dụng cụ",
                primary_muscles=["chân"],
                instructions=["Theo dõi buổi chạy theo thời lượng."],
                source="UP",
            )
        )
    for record in records:
        source_id = record["id"]
        if source_id in existing_sources:
            continue
        identifier = (
            EXERCISE_ID
            if source_id == "Barbell_Bench_Press_-_Medium_Grip"
            else uuid5(NAMESPACE_URL, "up:exercise:" + source_id)
        )
        db.add(
            Exercise(
                id=identifier,
                source_id=source_id,
                name=record["name"],
                equipment=record.get("equipment"),
                primary_muscles=record["primaryMuscles"],
                instructions=record["instructions"],
                source="free-exercise-db; Unlicense; docs/DATA-SOURCES.md",
            )
        )
    for suffix, name, serving_size, kcal, protein, carbs, fat in [
        ("101", "Ức gà", 100, 165, 31, 0, "3.6"),
        ("102", "Cơm", 150, 195, 4, 42, "0.4"),
    ]:
        identifier = UUID("1a2b3c4d-1111-4a2b-8c3d-000000000" + suffix)
        if db.get(Food, identifier):
            continue
        db.add(
            Food(
                id=identifier,
                name=name,
                serving_size=serving_size,
                serving_unit="g",
                calories_kcal=kcal,
                protein_g=Decimal(str(protein)),
                carbs_g=Decimal(str(carbs)),
                fat_g=Decimal(str(fat)),
                allergens=[],
                allergen_data_known=False,
                source="UP Week12 OpenAPI fixture; dữ liệu minh họa do nhóm biên soạn, chưa thẩm định dinh dưỡng",
            )
        )
    references = reference_foods()
    existing_references = {
        food.id: food
        for food in db.scalars(
            select(Food).where(Food.id.in_([r["id"] for r in references]))
        )
    }
    for reference in references:
        existing = existing_references.get(reference["id"])
        if existing is None:
            db.add(Food(**reference))
        elif existing.user_id is not None or any(
            getattr(existing, key) != value for key, value in reference.items()
        ):
            raise ValueError(
                "Reference food differs from the reviewed source; preserve data and investigate before reseeding."
            )
    db.flush()


if __name__ == "__main__":
    engine = create_engine(os.environ["UP_DATABASE_URL"])
    with Session(engine) as db, db.begin():
        seed(db)
    print("Exercise/Food seed complete (idempotent).")
