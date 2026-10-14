# Dashboard guide

The Streamlit dashboard is the reference implementation for the Tableau layer.

## Overview

Show latest PM2.5/PM10, reporting locations, coverage, timestamp and severity.

## Trends

Use daily PM2.5 by location with weather overlays. Always show the selected date range and data coverage.

## Alerts

Show active threshold exceedances and sustained episode duration. Avoid wording such as “cause” or “health-safe” unless supported by an authoritative standard.

## Data health

Show last successful run, source status, stale locations, coverage and rejected records.

## Tableau export

Use `data/gold/latest_location_status.csv` and `data/gold/daily_location_summary.csv` after each pipeline run.
