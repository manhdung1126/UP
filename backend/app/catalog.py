"""Pinned nutrition reference projection; no network or user-data mutation."""

import hashlib
import json
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from uuid import NAMESPACE_URL, UUID, uuid5

DATA = Path(__file__).resolve().parents[1] / "data/cofid-foods.json"


def cofid_id(code):
    return uuid5(NAMESPACE_URL, "up:cofid:2021:" + code)


@lru_cache(maxsize=1)
def reference_foods():
    content = DATA.read_bytes()
    if (
        hashlib.sha256(content).hexdigest()
        != "b59a81edef98772c9c692f9a164cd0723346a2cecebe7dbe74df45f833343391"
    ):
        raise ValueError(
            "Nutrition projection checksum differs from the reviewed import."
        )
    document = json.loads(content)
    if (
        document["dataset"] != "Public Health England CoFID 2021"
        or document["sourceSha256"]
        != "436e9445ef2adb2a75f3d7edd51302de3adad25385f9795fc94ba58bd030e97d"
    ):
        raise ValueError("Unknown nutrition reference source.")
    records = []
    seen = set()
    for item in document["foods"]:
        identifier = UUID(item["id"])
        if identifier != cofid_id(item["code"]) or identifier in seen:
            raise ValueError("Unstable or duplicate nutrition reference ID.")
        seen.add(identifier)
        values = {
            key: Decimal(value) for key, value in item["nutrientsPer100g"].items()
        }
        if any(not value.is_finite() or value < 0 for value in values.values()):
            raise ValueError("Invalid reference nutrient.")
        if (
            item["servingSize"] != "100"
            or item["servingUnit"] != "g"
            or item["allergenDataKnown"] is not False
            or item["allergens"]
        ):
            raise ValueError("Do not infer serving conversions or allergen safety.")
        energy = values["caloriesKcal"]
        if energy != energy.to_integral_value():
            raise ValueError("Integer kcal required without silent rounding.")
        records.append(
            {
                "id": identifier,
                "name": item["name"],
                "serving_size": Decimal(100),
                "serving_unit": "g",
                "calories_kcal": int(energy),
                "protein_g": values["proteinG"],
                "carbs_g": values["carbsG"],
                "fat_g": values["fatG"],
                "allergens": [],
                "allergen_data_known": False,
                "source": f"Public Health England CoFID 2021; {item['code']}; {item['sourceName']}; per 100 g; OGL-UK-3.0; {document['publicationUrl']}",
            }
        )
    if len(records) != 24:
        raise ValueError("The reviewed nutrition projection must contain 24 foods.")
    return tuple(records)
