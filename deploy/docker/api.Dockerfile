# Production/staging Django API & db_worker image (ADR 0001, TEE-36).
FROM python:3.13-slim-bookworm AS builder

COPY --from=ghcr.io/astral-sh/uv:0.6.14 /uv /uvx /usr/local/bin/

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never

WORKDIR /app/backend

COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY backend ./

FROM python:3.13-slim-bookworm AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/backend/.venv/bin:$PATH"

RUN groupadd --system --gid 10001 elpes \
    && useradd --system --uid 10001 --gid elpes --home-dir /app --shell /usr/sbin/nologin elpes

WORKDIR /app/backend

COPY --from=builder --chown=elpes:elpes /app/backend /app/backend

USER elpes

EXPOSE 8000

# Verify Django + Postgres liveness through the exact production Host + HTTPS header path.
HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import json, os, sys, urllib.request; host = os.environ.get('ALLOWED_HOSTS', '127.0.0.1').split(',')[0].strip(); req = urllib.request.Request('http://127.0.0.1:8000/api/health', headers={'Host': host, 'X-Forwarded-Proto': 'https'}); res = urllib.request.urlopen(req, timeout=4); data = json.loads(res.read()); sys.exit(0 if res.status == 200 and data.get('status') == 'ok' else 1)"

# RGPD §4.1: %(U)s logs only the URL path, never the query string (%(q)s), preventing PII/OAuth leaks.
CMD ["gunicorn", "config.wsgi:application", \
     "--bind", "0.0.0.0:8000", \
     "--workers", "2", \
     "--threads", "2", \
     "--timeout", "60", \
     "--graceful-timeout", "30", \
     "--access-logfile", "-", \
     "--error-logfile", "-", \
     "--access-logformat", "%({x-forwarded-for}i)s %(m)s %(U)s %(s)s %(B)s %(D)sus"]
