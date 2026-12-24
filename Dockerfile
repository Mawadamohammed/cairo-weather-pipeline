FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    WAREHOUSE_PATH=/app/data/warehouse.duckdb \
    REPORTS_DIR=/app/reports

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY pyproject.toml README.md ./
COPY src ./src
COPY sql ./sql
RUN pip install --no-cache-dir -e .

RUN useradd --create-home pipeline && mkdir -p /app/data /app/reports \
    && chown -R pipeline:pipeline /app
USER pipeline

ENTRYPOINT ["python", "-m", "weather_pipeline"]
CMD ["run", "--city", "cairo", "--mode", "incremental", "--past-days", "7"]
