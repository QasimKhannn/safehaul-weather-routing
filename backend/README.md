# SafeHaul backend

Django + DRF API. Coding rules and layout: root `CLAUDE.md`. API: `docs/api-contract.md`.

## Setup

Requires [uv](https://docs.astral.sh/uv/). From `backend/`:

```
uv sync                                   # Python 3.13 + locked dependencies into .venv
cp .env.example .env                      # then set DJANGO_SECRET_KEY and HERE_API_KEY
uv run python manage.py createcachetable  # creates the cache table in db.sqlite3
uv run python manage.py runserver
```

`createcachetable` is needed once per database, and again whenever `db.sqlite3` is deleted.
It is safe to re-run. It matters only when `REDIS_URL` is unset: the cache then falls back to
the database table in `db.sqlite3` (docs/plan.md section 3). The test suite creates its own
table automatically.

## Checks

```
uv run ruff check .
uv run ruff format --check .
uv run mypy .
uv run pytest
```

`mypy` loads Django settings (django-stubs plugin), so it needs `DJANGO_SECRET_KEY` and
`HERE_API_KEY`: locally from `.env`, in CI from dummy environment variables. Tests never call
live APIs: they replay recorded responses from `trips/tests/fixtures/`.
