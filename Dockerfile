FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
WORKDIR /app

COPY pyproject.toml README.md ./
COPY alembic.ini ./
COPY migrations ./migrations
COPY src ./src
COPY scripts ./scripts
COPY dashboard ./dashboard
RUN pip install --no-cache-dir '.[api,dashboard,ml,monitoring]'

RUN useradd --create-home --uid 10001 app \
    && mkdir -p /mlflow \
    && chown -R app:app /app /mlflow
USER 10001:10001

EXPOSE 8000 8501
CMD ["uvicorn", "fraud_platform.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
