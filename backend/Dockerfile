FROM python:3.12.16-slim-bookworm
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=8000 WEB_CONCURRENCY=2
RUN apt-get update && apt-get install -y --no-install-recommends libmagic1 \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd -g 10001 probare && useradd -u 10001 -g probare -M probare
COPY requirements.txt ./
RUN pip install --only-binary=:all: --no-cache-dir --no-deps -r requirements.txt && pip check
COPY alembic.ini ./
COPY alembic/ ./alembic/
COPY app/ ./app/
# Root-owned application files are read-only to the runtime user.
USER 10001:10001
HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:' + os.environ['PORT'] + '/health/live', timeout=3)"
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port \"$PORT\" --workers \"$WEB_CONCURRENCY\" --no-access-log --no-proxy-headers"]
