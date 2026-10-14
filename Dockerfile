FROM python:3.11-slim
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
COPY app ./app
COPY config ./config
RUN pip install --no-cache-dir -e .
RUN mkdir -p data/bronze data/silver data/gold data/warehouse reports/runs
EXPOSE 8000 8501
