# Architecture

MY AirWatch separates source collection from analytical interpretation.

## Bronze

The ingestion boundary records source responses, request parameters, timestamps and hashes. Bronze data is append-only in normal operation so a later transformation can be reproduced against what was actually received.

## Silver

Silver tables normalize timestamps to UTC, preserve source identifiers, standardize units and attach the configured location dimension. Validation removes impossible values but does not convert missing readings to zero.

## Gold

Gold tables are shaped for decisions: latest status, daily summaries, pollution episodes, alerts, sensor health and model evaluation. Tableau or another BI tool should consume Gold tables rather than raw responses.

## Reliability principles

- Every run has a run ID.
- Source failures are recorded rather than hidden.
- Data freshness is a first-class metric.
- Model execution is allowed to return `insufficient_history`.
- Thresholds are configuration, not hard-coded in charts.
