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
	cd frontend && npm test -- --run

api:
	uvicorn app.api:app --reload --host 0.0.0.0 --port 8000

frontend:
	cd frontend && npm run dev

build:
	cd frontend && npm ci && npm run build
