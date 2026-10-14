# MY AirWatch Tableau Workbook

`MY_AirWatch.twb` is a Tableau workbook definition connected to the repository Gold CSVs. `MY_AirWatch.twbx` is the packaged version with the same CSV sources included.

## Open

- Open `tableau/MY_AirWatch.twbx` for a portable packaged workbook.
- Or open `tableau/MY_AirWatch.twb` if you want Tableau to read the CSVs from `data/gold/`.

## Included views

- MY AirWatch Overview
- Latest Status
- Daily PM25 Trend
- Location Coverage
- Pollution Episodes

The workbook uses the generated Gold CSV snapshot committed under `data/gold/`. Re-run the pipeline and replace those exports when you want to refresh the snapshot. The production web application remains the primary interactive product; this Tableau workbook is an additional analytical deliverable.
