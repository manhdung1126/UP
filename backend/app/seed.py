import json
import os
from decimal import Decimal
from pathlib import Path
from uuid import UUID, NAMESPACE_URL, uuid5

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from .models import Exercise, Food

ROOT = Path(__file__).resolve().parents[2]
EXERCISE_ID = UUID("5af44b30-3f2e-4c55-86d1-64df1c89bc01")


def seed(db):
    text = (ROOT / "docs/data/exercises.js").read_text()
    records = json.loads(text[text.index("[") : text.rindex("]") + 1])
    # Reuse the reviewed initial catalogue, with stable API UUIDs and retained source IDs.
    records = [r for r in records if not r["id"].startswith("WGER_")][:24]
    for record in records:
        source_id = record["id"]
        if db.scalar(select(Exercise.id).where(Exercise.source_id == source_id)):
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
        ("101", "Ức gà — mẫu demo", 100, 165, 31, 0, "3.6"),
        ("102", "Cơm — mẫu demo", 150, 195, 4, 42, "0.4"),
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
    db.flush()


if __name__ == "__main__":
    engine = create_engine(os.environ["UP_DATABASE_URL"])
    with Session(engine) as db, db.begin():
        seed(db)
    print("Exercise/Food seed complete (idempotent).")
