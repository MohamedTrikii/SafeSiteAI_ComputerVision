# Build context = repo root (so shared/ can be copied in). See docker-compose.yml.
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    ALERT_DB=/app/data/alerts.db EVIDENCE_DIR=/app/data/evidence
WORKDIR /app

# Font with accents for the French text on the evidence photos.
RUN apt-get update && apt-get install -y --no-install-recommends fonts-dejavu-core && rm -rf /var/lib/apt/lists/*

COPY services/alert-service/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY shared/ ./shared/
COPY services/alert-service/ .
# /app/data is a volume (docker-compose.yml): the database and the evidence survive a restart.

EXPOSE 8007
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=5 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8007/health', timeout=2)"
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8007"]
