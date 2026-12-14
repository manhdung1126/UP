# Nutrition reference data

The runtime includes 24 reference foods selected from Public Health England's
[CoFID 2021 publication](https://www.gov.uk/government/publications/composition-of-foods-integrated-dataset-cofid).
`cofid-foods.json` retains the source food code, exact English name, preparation,
worksheet row, source references and original four nutrient values. Vietnamese
display names are the project's adaptation. The source workbook SHA-256 is
`436e9445ef2adb2a75f3d7edd51302de3adad25385f9795fc94ba58bd030e97d`.

Contains public sector information licensed under the
[Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/).
The publication identifies this workbook as the current 2021 consolidated file;
the separate “old foods” workbook is not used.

Values use **100 g of the edible portion in the stated preparation**. Milk also
uses grams; no ml density conversion is inferred. Energy is the published kcal,
not a new calculation from 4/4/9 factors. CoFID's carbohydrate definition is
retained. These are typical UK reference values, not measurements of a user's
particular product or a Vietnamese recipe. See the publisher's
[user guide](https://assets.publishing.service.gov.uk/media/60538e66d3bf7f03249bac58/McCance_and_Widdowsons_Composition_of_Foods_integrated_dataset_2021.pdf).
No selected protein/fat/carbohydrate/energy value is `Tr`, `N` or blank. Missing
allergen coverage remains explicitly unknown; it is never inferred safe.

To reproduce the import, download the workbook URL from `cofid-foods.json` to a
private working directory, then run:

```sh
python3 backend/import_cofid.py /path/to/cofid-2021.xlsx --check
```

This is a standard-library, deterministic, offline extractor. It rejects a
changed workbook checksum, missing/duplicate codes and nonnumeric nutrients.
`cofid-selection.json` is the explicit selection/translation map. The runtime
also pins the generated projection checksum and never fetches data at startup.
New dataset versions should get new stable IDs and an explicit reviewed import.
The seed refuses to overwrite a modified reference row.

The original two OpenAPI fixtures keep their IDs/values for compatibility and
historical meal snapshots, and remain visibly marked as sample data. Weekly
fallback menus now use the CoFID records; they are still examples to review, not
personalized diet targets. User templates take precedence. Existing diary and
planned-meal snapshots are never rewritten by a catalog import.
