# Runbook

## Daily run

```bash
cp .env.example .env
python -m src.pipeline.run_all
python -m src.pipeline.quality_report
python -m src.models.train_pm25
```

## If OpenAQ fails

1. Check `reports/runs/<run_id>.json`.
2. Check `source_health` for HTTP status and error text.
3. Confirm `OPENAQ_API_KEY` is present if the API requires it.
4. Do not replace missing air-quality readings with zeros.
5. Rerun after the source recovers; the run ID makes the attempt auditable.

## If a source schema changes

1. Keep the raw response.
2. Record the warning in the run report.
3. Update the source adapter and validation tests.
4. Rebuild Silver and Gold from the raw snapshot.

## Local services

```bash
streamlit run app/dashboard.py
uvicorn app.api:app --reload
```
