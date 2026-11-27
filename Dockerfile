FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt requirements-api.txt ./
RUN pip install --no-cache-dir -r requirements-api.txt && useradd --system --uid 10001 api
COPY autopilotops autopilotops
COPY migrations migrations
COPY alembic.ini .
USER api
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn autopilotops.api:app --host 0.0.0.0 --port ${PORT:-8000}"]
