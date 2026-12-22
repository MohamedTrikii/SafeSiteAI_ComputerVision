# Build context = repo root (so shared/ can be copied in). See docker-compose.yml.
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 NOTIFIER_DB=/app/data/notifier.db
WORKDIR /app

COPY services/notifier/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY shared/ ./shared/
COPY services/notifier/ .
# /app/data is a volume (docker-compose.yml): recipients and the delivery log survive a restart.
# Secrets (TELEGRAM_BOT_TOKEN, SMTP_PASSWORD) come from the environment only.

EXPOSE 8008
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=5 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8008/health', timeout=2)"
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8008"]
