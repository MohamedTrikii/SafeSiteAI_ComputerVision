# Build context = repo root (shared/ and the dashboard's stream reader are copied in). See docker-compose.yml.
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY services/camera-worker/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY shared/ ./shared/
# Same stream reader as the dashboard's Live mode: newest frame only, automatic reconnection.
COPY dashboard/stream.py ./stream.py
COPY services/camera-worker/ .

EXPOSE 8009
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=5 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8009/health', timeout=2)"
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8009"]
