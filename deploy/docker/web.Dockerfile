# Multi-stage staging/production Web image (TEE-36):
# 1) Generate OpenAPI schema + Django staticfiles from backend (never committed, R-ARCH-API).
# 2) Generate TypeScript API types and build Vite SPA bundle.
# 3) Serve immutable assets and reverse-proxy /api + /admin to the slot-local API container.

FROM python:3.13-slim-bookworm AS backend-artifacts

COPY --from=ghcr.io/astral-sh/uv:0.6.14 /uv /uvx /usr/local/bin/

ENV UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never

WORKDIR /app/backend

COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY backend ./

# Throwaway build-only env vars: never copied into the final runtime image.
RUN APP_ENV=test \
    SECRET_KEY=build-only-placeholder-key \
    DB_PASSWORD=build-only-placeholder \
    DB_ENCRYPTION_KEY=AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA= \
    DB_BLIND_INDEX_KEY=BBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBB= \
    .venv/bin/python manage.py spectacular --file openapi.json --format openapi-json --validate --fail-on-warn \
    && APP_ENV=test \
    SECRET_KEY=build-only-placeholder-key \
    DB_PASSWORD=build-only-placeholder \
    DB_ENCRYPTION_KEY=AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA= \
    DB_BLIND_INDEX_KEY=BBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBB= \
    .venv/bin/python manage.py collectstatic --noinput

FROM node:22-alpine AS frontend-build

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund --loglevel=error

COPY index.html tsconfig.json tsconfig.app.json tsconfig.node.json vite.config.ts ./
COPY src ./src
COPY --from=backend-artifacts /app/backend/openapi.json ./backend/openapi.json

RUN npx openapi-typescript backend/openapi.json -o src/api/schema.d.ts \
    && npx tsc -b --pretty false \
    && npx vite build

FROM nginxinc/nginx-unprivileged:1.27-alpine AS runtime

ENV NGINX_ENVSUBST_FILTER="^ELPES_" \
    ELPES_SLOT="blue" \
    ELPES_API_HOST="api:8000"

COPY --from=frontend-build /app/dist /usr/share/nginx/html
COPY --from=backend-artifacts /app/backend/staticfiles /usr/share/nginx/staticfiles
COPY deploy/nginx/slot-web.conf.template /etc/nginx/templates/default.conf.template

EXPOSE 8080

HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=3 \
    CMD wget -q -O /dev/null http://127.0.0.1:8080/healthz || exit 1
