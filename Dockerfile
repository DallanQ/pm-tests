# The probe harness. The front end is already built into harness/static,
# so this image needs Python only.
FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 DATA_DIR=/data
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY harness ./harness
RUN mkdir -p /data

EXPOSE 8000
# Most hosting services set PORT. One worker only: documents are held in memory.
CMD ["sh", "-c", "exec uvicorn harness.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
