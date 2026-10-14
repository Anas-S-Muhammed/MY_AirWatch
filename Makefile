install:
	pip install -e '.[dev]'

pipeline:
	python -m src.pipeline.run_all

quality:
	python -m src.pipeline.quality_report

model:
	python -m src.models.train_pm25

test:
	pytest -q

api:
	uvicorn app.api:app --reload

dash:
	streamlit run app/dashboard.py
