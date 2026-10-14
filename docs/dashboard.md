# Dashboard walkthrough

1. **Overview** shows current available model-grid observations, source reporting count, freshness, location coverage and recent detected threshold events.
2. **Trends** plots available PM2.5 and PM10 observations for a location and a bounded 7/30/90-day window, plus a weather summary and recent-observation table. Missing hours are not interpolated.
3. **Episodes** lists runs that meet the configured consecutive-hour rule and filters by location and severity. Absence of an episode is not a safety clearance.
4. **Data health** surfaces source checks, coverage by location, last successful run, rejected records and quality warnings.
5. **Methodology** explains model-grid limits, thresholds, weather association limits and the date-ordered model evaluation. Model results are research output, not an operational forecast.

The dashboard should only show generated API data. Before a pipeline run, its empty and unknown states are intentional.
