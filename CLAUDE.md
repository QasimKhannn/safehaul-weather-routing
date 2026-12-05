# SafeHaul: rules for every agent

Weather-aware truck routing (React + Django) for the Spotter assessment.

Read before any work: `docs/prd.md` (what), `docs/plan.md` (how, who owns what), `docs/api-contract.md` (the API both sides build against), `docs/diagrams.md`.

## 1. Principles: real engineering, no theatre

- **Build only what a PRD requirement needs.** Cite the requirement ID (e.g. RK-1) in your phase report. No features beyond the PRD.
- **No speculative abstraction.**
  - No base classes, factories, interfaces, registries or "managers" with a single implementation.
  - No generic `utils.py` or `helpers/` dumping ground.
  - No config options for values that never change.
- **No fake completeness.**
  - No stubs, `TODO`s or `pass` bodies reported as done.
  - No mock data in production code paths.
  - No commented-out code.
- **Tests must be able to fail.**
  - Never mock the unit under test.
  - Never write tests that assert nothing or only assert that a mock was called.
- **Boring over clever.** Use the framework's standard tools (DRF serializers, Django cache, MUI components, MapLibre layers) before writing your own.
- **Small, named things.** Functions do one job. Names say what, so comments only explain why.
- **Never swallow errors.** Raise typed exceptions in the backend and convert them to the contract's error format in one place at the API boundary.
- **The contract is fixed.** If `docs/api-contract.md` looks wrong, stop and report. Don't silently diverge.
- **Stay in your folder** (see `docs/plan.md` section 2).

## 2. Backend (`backend/`)

```
backend/
  config/            settings.py, urls.py, wsgi.py, env.py (typed env, fails fast on missing vars)
  trips/
    domain/          pure logic, no Django, no network, no clock
      types.py       dataclasses: Checkpoint, Weather, RouteSummary, ...
      units.py       km/h→mph, mm→in, cm→in
      risk.py        thresholds + load rules (RK-*)
      geometry.py    polyline simplification (≤10 m, contract)
      checkpoints.py positions along a route + ETA interpolation (CP-*)
      ranking.py     route summaries, ranking, reason (RC-*)
      grid.py        corridor grid geometry (HM-1)
    services/        I/O: external APIs and cache, each call with a timeout
      geocoding.py   HERE geocode
      routing.py     HERE truck routes + waypoint fallback (RT-*)
      weather.py     Open-Meteo batched fetch + cache
      planner.py     orchestrates one plan request end to end
      heatmap.py     builds and caches the heatmap grid
    api/             thin HTTP layer: validate → call service → serialize
      serializers.py
      views.py
      urls.py
      errors.py      exception → contract error JSON
    tests/
      domain/        table-driven unit tests
      services/      tests against recorded JSON fixtures, never live APIs
      api/           endpoint tests with services faked at the service boundary
      fixtures/
  manage.py
  pyproject.toml     dependencies + ruff, mypy, pytest config (managed with uv)
  uv.lock
  Dockerfile
```

Rules:
- `domain/` never imports from `services/`, `api/` or Django. Pass the current time in; never call `now()` inside domain code.
- Type hints on every function. Use `datetime` with tzinfo (UTC) only; naive datetimes are a bug.
- Settings come from env via `config/env.py`. No secrets in code, logs or fixtures.
- Use `logging`, never `print`.
- External calls: `httpx` (or `requests`) with explicit timeouts. Map failures to `upstream_error`.

## 3. Frontend (`frontend/`)

```
frontend/src/
  app/               App.tsx, providers (MUI theme), layout
  api/               client.ts (fetch + error handling), schemas.ts (Zod, mirrors the contract)
  features/
    trip-form/       form, validation, submit
    results/         recommendation, route comparison, worst checkpoint
    map/             MapView, route + checkpoint layers, checkpoint popup
    heatmap/         heatmap layer + slider (Heatmap & Performance agent)
  shared/
    risk.ts          risk levels, labels, colours: the ONE source used by checkpoints and heatmap
    format.ts        time, distance, duration formatting
    components/      small shared UI pieces
  theme/             MUI theme (spacing, palette, typography)
  mocks/             plan-response.json from the contract (dev only)
```

Rules:
- TypeScript strict. No `any`; if one is unavoidable, add a comment saying why.
- Every API response goes through its Zod schema before use. Types come from `z.infer`, not hand-written copies.
- Logic lives in hooks or plain functions; components render.
- Use MUI and the theme for layout and spacing. Use theme spacing, not hard-coded pixel values.
- Map performance: never rebuild a MapLibre source on slider moves; update paint properties.
- Basic accessibility: labelled inputs, keyboard-usable controls, colour never the only signal (risk shows a label too).
- Tests are colocated as `*.test.ts` (Vitest), for pure functions and schemas.

## 4. Commands (must pass before any phase is reported done)

Backend, from `backend/`:
```
uv run ruff check .
uv run ruff format --check .
uv run mypy .
uv run pytest
```

Frontend, from `frontend/`:
```
pnpm lint
pnpm typecheck
pnpm test
pnpm build
```

CI (`.github/workflows/ci.yml`) runs both sets on every push and pull request.

## 5. Phase report

At each phase gate, report:
1. What changed, by requirement ID.
2. The commands above and their real output. Never write "passes" without the output.
3. What the human should check by hand.
4. Anything you could not do or verify.

## 6. Git

- Conventional commits (`feat:`, `fix:`, `test:`, `docs:`, `chore:`, `refactor:`), small and focused.
- Agents do not commit, push or merge unless the human asks.
- Never commit `.env` files or API keys.
