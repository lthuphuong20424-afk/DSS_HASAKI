# HASAKI DSS V1.1 — Backend image (build context: repository root)
FROM python:3.11.7-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app/backend

RUN groupadd --system hasaki && useradd --system --gid hasaki --home-dir /app --shell /usr/sbin/nologin hasaki

COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Application code + Alembic migrations
COPY --chown=hasaki:hasaki backend/alembic ./alembic
COPY --chown=hasaki:hasaki backend/alembic.ini ./alembic.ini
COPY --chown=hasaki:hasaki backend/app ./app

# Frozen V3.1 artifacts (never retrained/refit inside the image) and read-only reference metrics
COPY --chown=hasaki:hasaki artifacts_v31 /app/artifacts_v31
COPY --chown=hasaki:hasaki reference/model_outputs /app/reference/model_outputs

ENV ENVIRONMENT=local \
    ARTIFACTS_DIR=/app/artifacts_v31

USER hasaki
EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=5s --start-period=20s --retries=6 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3).status == 200 else 1)"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
