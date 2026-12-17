# Production backend image (gunicorn). Used by docker/docker-compose.prod.yml later.
FROM python:3.12-slim-bookworm AS builder

RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq-dev \
    gcc \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements/ requirements/
ENV PIP_DEFAULT_TIMEOUT=100 \
    PIP_RETRIES=10
RUN pip install --upgrade pip \
    && pip install --no-cache-dir --retries 10 --timeout 100 \
       -r requirements/production.txt

FROM python:3.12-slim-bookworm AS runtime

RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    && rm -rf /var/lib/apt/lists/*

RUN groupadd --gid 1001 django && useradd --uid 1001 --gid django django

WORKDIR /app

COPY --from=builder /usr/local/lib/python3.12/site-packages /usr/local/lib/python3.12/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin
COPY --chown=django:django . .

USER django

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    DJANGO_SETTINGS_MODULE=config.settings.production \
    ILMDAS_SKIP_ENV_FILE=1

EXPOSE 8010

# Bind, workers, timeout and the redacted error/access logs are set in
# config/gunicorn.conf.py (GUNICORN_WORKERS still sets the worker count).
CMD ["gunicorn", "config.wsgi:application", "--config", "config/gunicorn.conf.py"]
