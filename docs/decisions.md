# Design decisions

1. **Open-Meteo is the reproducible default.** It serves keyless public APIs for air-quality and weather. Grid estimates are labeled as modeled values; OpenAQ is not advertised as implemented.
2. **DuckDB remains the local warehouse.** It matches the project’s local-first analytical use and keeps the runnable stack small.
3. **Bronze stores source payloads.** Flattened DataFrames are useful for Silver, but retaining the original successful JSON response supports later inspection and reproducibility.
4. **FastAPI contracts are versioned and typed.** The React client consumes stable read-only endpoints; it does not reconstruct Gold business metrics.
5. **React/Vite replaces Streamlit as product UI.** Streamlit source remains only as a deprecated reference; Docker Compose no longer starts it.
6. **Empty and stale are product states.** Missing data stays null, source failures are visible, and thresholds are configuration.
7. **Charts are intentionally limited to available observations.** No smooth interpolation or map is presented where source coverage cannot support it.
8. **Weather relationships are descriptive.** Spearman correlation is labeled an association and never a causal explanation.
