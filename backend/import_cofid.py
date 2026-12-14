"""Deterministic, offline extraction from the pinned official CoFID 2021 workbook.

Download the source URL in backend/data/cofid-foods.json separately. This script
uses the standard library, never calls a food API, and rejects unknown/trace data
instead of turning missing nutrients into zero. No database writes.
"""

import argparse
import hashlib
import json
from decimal import Decimal, InvalidOperation
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5
from xml.etree import ElementTree as ET
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
SOURCE_URL = "https://assets.publishing.service.gov.uk/media/60538b91e90e07527df82ae4/McCance_Widdowsons_Composition_of_Foods_Integrated_Dataset_2021..xlsx"
SOURCE_SHA256 = "436e9445ef2adb2a75f3d7edd51302de3adad25385f9795fc94ba58bd030e97d"
PUBLICATION = "https://www.gov.uk/government/publications/composition-of-foods-integrated-dataset-cofid"
LICENSE = "https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/"
MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


def rows(workbook):
    with ZipFile(workbook) as package:
        strings = [
            "".join(si.itertext())
            for si in ET.fromstring(package.read("xl/sharedStrings.xml"))
        ]
        sheets = ET.fromstring(package.read("xl/workbook.xml")).find(MAIN + "sheets")
        selected = next(s for s in sheets if s.attrib["name"] == "1.3 Proximates")
        links = ET.fromstring(package.read("xl/_rels/workbook.xml.rels"))
        target = next(
            x.attrib["Target"]
            for x in links
            if x.attrib["Id"] == selected.attrib[REL + "id"]
        )
        target = target.lstrip("/") if target.startswith("/") else "xl/" + target
        sheet = ET.fromstring(package.read(target))
        for row in sheet.find(MAIN + "sheetData"):
            result = {}
            for cell in row:
                column = "".join(c for c in cell.attrib["r"] if c.isalpha())
                value = cell.find(MAIN + "v")
                if value is None:
                    result[column] = ""
                else:
                    result[column] = (
                        strings[int(value.text)] if cell.get("t") == "s" else value.text
                    )
            yield int(row.attrib["r"]), result


def extract(workbook):
    if hashlib.sha256(workbook.read_bytes()).hexdigest() != SOURCE_SHA256:
        raise ValueError(
            "Workbook checksum differs from the reviewed CoFID 2021 source."
        )
    selection = json.loads((ROOT / "data/cofid-selection.json").read_text())
    records = []
    for row_number, row in rows(workbook):
        code = row.get("A")
        if code not in selection:
            continue
        raw = {
            name: row.get(col, "")
            for name, col in [
                ("proteinG", "J"),
                ("fatG", "K"),
                ("carbsG", "L"),
                ("caloriesKcal", "M"),
            ]
        }
        try:
            values = {k: Decimal(v) for k, v in raw.items()}
        except InvalidOperation as error:
            raise ValueError(
                f"Unknown or trace nutrient in selected food {code}."
            ) from error
        if any(not x.is_finite() or x < 0 for x in values.values()):
            raise ValueError(f"Nonfinite or negative nutrient in {code}.")
        if values["caloriesKcal"] != values["caloriesKcal"].to_integral_value():
            raise ValueError(
                "The API stores integer kcal; do not silently round the source."
            )
        records.append(
            {
                "id": str(uuid5(NAMESPACE_URL, "up:cofid:2021:" + code)),
                "code": code,
                "name": selection[code],
                "sourceName": row["B"],
                "sourceRow": row_number,
                "description": row.get("C", ""),
                "dataReferences": row.get("F", ""),
                "footnote": row.get("G", ""),
                "servingSize": "100",
                "servingUnit": "g",
                "nutrientsPer100g": raw,
                "allergens": [],
                "allergenDataKnown": False,
            }
        )
    if {r["code"] for r in records} != set(selection) or len(records) != len(selection):
        raise ValueError("Missing or duplicated food codes in the source workbook.")
    return {
        "formatVersion": 1,
        "dataset": "Public Health England CoFID 2021",
        "sourceUrl": SOURCE_URL,
        "publicationUrl": PUBLICATION,
        "sourceSha256": SOURCE_SHA256,
        "worksheet": "1.3 Proximates",
        "license": "OGL-UK-3.0",
        "licenseUrl": LICENSE,
        "attribution": "Contains public sector information licensed under the Open Government Licence v3.0.",
        "basis": "Per 100 g edible portion, in the preparation state described by each source name. Milk also uses grams; no assumed density conversion.",
        "changes": "24 selected records; Vietnamese display names added. Numeric source strings retained unchanged. No Tr/N/blank nutrients selected. Allergen coverage remains unknown.",
        "foods": sorted(records, key=lambda r: r["code"]),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workbook", type=Path)
    parser.add_argument("--output", type=Path, default=ROOT / "data/cofid-foods.json")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    output = json.dumps(extract(args.workbook), ensure_ascii=False, indent=2) + "\n"
    if args.check:
        if args.output.read_text() != output:
            raise SystemExit("CoFID projection differs from the pinned workbook.")
        print(
            "CoFID: 24 source rows, exact numeric values and reproducible projection verified."
        )
    else:
        args.output.write_text(output)
        print(f"Wrote {args.output}: 24 reference foods; allergen coverage unknown.")


if __name__ == "__main__":
    main()
