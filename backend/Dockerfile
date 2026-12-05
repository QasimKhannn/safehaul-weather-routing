# Production image for the SafeHaul API. Secrets come from the platform's env vars at run time.
FROM python:3.13-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.12 /uv /bin/uv

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH"

WORKDIR /app

# Dependencies first so code edits don't invalidate this layer.
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project

# Copy only the app code: .env, db.sqlite3 and .venv stay out of the image.
COPY manage.py ./
COPY config ./config
COPY trips ./trips

# Non-root; it owns /app because the SQLite cache file is written there.
RUN useradd --system --no-create-home app && chown -R app:app /app
USER app

EXPOSE 8000

# createcachetable is a no-op when REDIS_URL selects Redis. Render injects $PORT.
CMD ["sh", "-c", "python manage.py createcachetable && exec gunicorn config.wsgi:application --bind 0.0.0.0:${PORT:-8000} --workers ${WEB_CONCURRENCY:-2} --timeout 60 --access-logfile -"]
