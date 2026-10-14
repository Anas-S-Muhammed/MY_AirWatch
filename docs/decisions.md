# Design decisions

## Why local-first?

A local DuckDB warehouse keeps the project reproducible without requiring a paid cloud account. The same tables can later be moved to PostgreSQL.

## Why two source types?

Air quality is sensor/observation data; weather is modeled gridded data. Keeping source metadata distinct prevents false precision.

## Why no Kafka?

The sources are polled APIs and the portfolio scope is periodic ingestion. A durable batch pipeline with run metadata is more honest than adding a streaming broker without a true event source.

## Why a simple model?

The model is included to demonstrate time-aware evaluation, not to make medical or public-safety claims. The pipeline refuses to claim performance when history is insufficient.
