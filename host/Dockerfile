# bond-host image. Build from the repository root (the context needs src/ and host/):
#
#   docker build -t bond-host -f host/Dockerfile .
#   docker run --rm -p 8080:8080 -e DATABASE_URL=sqlite:////tmp/bond_host.db bond-host
#   curl http://localhost:8080/health
#
# See host/deploy.md for Render and Fly.

# --- 1. runtime React (host/web), only if it has a package.json ----------------------
FROM node:20-slim AS web
WORKDIR /web
COPY host/web/ ./
RUN if [ -f package.json ]; then \
        (if [ -f package-lock.json ]; then npm ci; else npm install; fi) && npm run build; \
    else \
        echo "host/web has no package.json: the image ships without the runtime"; mkdir -p dist; \
    fi

# --- 2. API (bond package + host/) ---------------------------------------------------
FROM python:3.11-slim AS app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PORT=8080
WORKDIR /app

COPY pyproject.toml requirements.txt ./
COPY src/ ./src/
RUN pip install . "psycopg[binary]>=3.1"

COPY host/__init__.py host/app.py host/db.py ./host/
COPY --from=web /web/dist/ ./host/web/dist/

RUN useradd --create-home --uid 10001 bond && mkdir -p /data && chown bond /data /app
USER bond

EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\", \"8080\")}/health', timeout=4)"

# DATABASE_URL: postgres:// (Fly, Heroku style) and postgresql:// become postgresql+psycopg://
# (SQLAlchemy 2 + psycopg 3). Without it, SQLite under /data (not persistent on free plans).
# PUBLIC_URL: falls back to Render's RENDER_EXTERNAL_URL or https://$FLY_APP_NAME.fly.dev.
CMD ["sh", "-c", "\
    DB=\"${DATABASE_URL:-sqlite:////data/bond_host.db}\"; \
    case \"$DB\" in \
      postgres://*) DB=\"postgresql+psycopg://${DB#postgres://}\" ;; \
      postgresql://*) DB=\"postgresql+psycopg://${DB#postgresql://}\" ;; \
    esac; \
    export DATABASE_URL=\"$DB\"; \
    if [ -z \"$PUBLIC_URL\" ]; then \
      if [ -n \"$RENDER_EXTERNAL_URL\" ]; then export PUBLIC_URL=\"$RENDER_EXTERNAL_URL\"; \
      elif [ -n \"$FLY_APP_NAME\" ]; then export PUBLIC_URL=\"https://$FLY_APP_NAME.fly.dev\"; fi; \
    fi; \
    exec uvicorn host.app:app --host 0.0.0.0 --port \"${PORT:-8080}\" --proxy-headers --forwarded-allow-ips='*'"]
