# Plan: SafeHaul

Builds what `docs/prd.md` specifies, against `docs/api-contract.md`. Requirement IDs (IN-, RT-, CP-, RK-, RC-, UI-, HM-, NF-) refer to the PRD; the PRD's ambiguities and decisions are not repeated here. Diagrams: `docs/diagrams.md`.

## 1. Stack and APIs

| Piece | Choice | Why | Free-tier limits that matter |
|-------|--------|-----|------------------------------|
| Backend | Django 5 + Django REST Framework, managed with uv | Required by brief; DRF serializers validate input; uv gives a locked, reproducible install. | — |
| Quality tooling | Backend: ruff, mypy, pytest. Frontend: ESLint, Prettier, Vitest. CI: GitHub Actions | Standard tools, run on every push, so quality is checked rather than claimed. | GitHub Actions: free for public repos. |
| Backend cache | Redis via `django-redis`; fallback: Django database cache on local SQLite | Holds weather responses and heatmap grids across gunicorn workers. Redis is a listed bonus in the job description; the fallback means it can't break the app. No models needed. | Render Key Value free instance (or Upstash free). Confirm size and limits in Phase 0. |
| Frontend | Vite + React + TypeScript (strict) | Required by brief; fast dev and build. | — |
| Response validation | Zod | Validates API responses against the contract in the frontend. | — |
| UI components | Material UI (MUI) | Named in Spotter's job description; gives consistent spacing, responsive layout and a ready slider. | — |
| Map | MapLibre GL JS + OpenFreeMap tiles | WebGL map, smooth with many features; tiles need no key. | No key or quota for OpenFreeMap. |
| Routing | HERE Routing v8, `transportMode=truck`, `alternatives=2` | Truck-aware routes and up to 3 options for long trips. | Truck routing: 5,000/month free on the Base plan (card on file); a no-card Limited plan is reported at 1,000/day. Confirm in Phase 0. |
| Geocoding | HERE Geocoding & Search v7 | Same key as routing. | Covered by the same HERE plan. Confirm in Phase 0. |
| Weather | Open-Meteo Forecast API | No key, hourly wind, gusts, rain, showers and snowfall, up to 16 days, many locations per request. | Non-commercial; < 10,000 calls/day, 5,000/hour, 600/minute. Calls are weighted (more variables or days count as more than 1). |
| Hosting | Backend on Render (free web service, built from a Dockerfile), frontend on Vercel (Hobby) | Free and simple to deploy from GitHub. Docker is a listed bonus and gives the same build locally and on Render. | Render free instances sleep when idle, so the first request is slow. |

Not used:
- **GCP:** needs a billing account; Render is enough.
- **Database models:** the app is stateless by design. Persistence would be a `Trip` model storing inputs and results, left out to keep the focus on correctness. The README says this.

Rejected:
- **OpenRouteService:** its public API only returns alternatives for routes under 100 km.
- **Mapbox Directions:** fallback only, since it has no truck profile.
- **Google Routes:** needs billing and has no truck mode.

Routing notes:
- Load weight is used only for the risk rules (as the brief defines). Routing uses HERE's default truck profile.
- ETAs ignore rest breaks (PRD section 7).

Weather notes:
- Request metric units and convert in one `units` module: km/h → mph, mm → in, cm → in.
- Rain = `rain` + `showers`.
- Wind = `wind_speed_10m`; gusts = `wind_gusts_10m`.

## 2. Folder structure and ownership

The full trees and coding rules are in the root `CLAUDE.md`, which every agent loads. Ownership:

| Path | Owner |
|------|-------|
| `backend/` (all except below) | Backend |
| `backend/trips/domain/grid.py`, `backend/trips/services/heatmap.py` | Heatmap & Performance |
| `backend/trips/tests/api/test_acceptance.py` | Reviewer/QA |
| `backend/Dockerfile`, `backend/.dockerignore` | Deployment |
| `frontend/` (all except below) | Frontend |
| `frontend/src/features/heatmap/` | Heatmap & Performance |
| `.github/workflows/ci.yml`, `render.yaml`, `frontend/vercel.json`, README deploy section | Deployment |
| `CLAUDE.md`, `docs/` | Planner |

Layering:
- **Backend:** `domain/` (pure logic, no I/O) ← `services/` (APIs and cache) ← `api/` (thin HTTP layer).
- **Frontend:** feature folders, with `shared/risk.ts` as the one source of risk colours for checkpoints and heatmap.

Rules:
- API keys live only in backend env vars (NF-4).
- Reviewer/QA reviews every phase and owns the acceptance tests (PRD section 6).

## 3. Key technical approaches

**Route geometry.**
- Decode HERE's full flexible polyline. Simplify with a tolerance of at most 10 m, so map lines follow the actual road.
- Save one real HERE response for Denver → Salt Lake City as a test fixture. The frontend mock is rebuilt from it, so even mock routes follow real highways.

**Checkpoint ETAs (CP-3).**
- Use the per-step durations and lengths from HERE's response.
- Interpolate linearly within each step to get time at each mile mark. Don't use one average speed for the whole route.

**Weather lookups.**
- Batch coordinates into multi-location Open-Meteo requests, in chunks small enough to keep URLs short.
- Fetch hourly data once per location, then pick the hour nearest each ETA (CP-4).
- Cache by coordinate rounded to 2 decimals for 30 minutes.

**Cache fallback (NF-8).**
- If `REDIS_URL` is set, use Redis with `django-redis` and `IGNORE_EXCEPTIONS = True`. A Redis error then only skips the cache; the request still succeeds.
- If `REDIS_URL` is not set, use the database cache on local SQLite.
- If a heatmap entry is lost, the endpoint returns `heatmap_not_found` and the frontend re-runs the plan.

**Heatmap grid (HM-1).**
- Take the bounding box of all routes, expanded by about 25 mi, as 0.25° cells.
- Keep only cells within about 25 mi of any route.
- Cap the grid at about 300 cells; if a corridor needs more, enlarge the cells.
- The plan call stores only the trip inputs (route geometry, departure, load) under `heatmap_id`, so routes return fast.
- The first `GET /api/trips/heatmap/{id}` fetches the 49 hours, scores each hour with `risk.py` for the request's load, and caches the grid.

**Smooth slider (HM-4, NF-1).**
- Build one GeoJSON polygon layer of cells with flat properties `h0`…`h48`.
- Moving the slider calls `setPaintProperty` so the fill colour reads `["get", "h<hour>"]`, throttled with `requestAnimationFrame`.
- No refetch and no source rebuild.

**Cold start.**
- The frontend calls `/api/health` on page load and shows "Waking server…" if it is slow.

## 4. Phases

Each phase ends with Reviewer/QA running the tests and checking "done when".

| # | Phase | Owner | Est. | Done when |
|---|-------|-------|------|-----------|
| 0 | Setup: scaffold both apps per `CLAUDE.md` (uv + ruff + mypy + pytest; pnpm + ESLint + Prettier + Vitest), typed env, CI workflow running all checks, HERE key, confirm HERE truck routing and geocoding work on the free plan, create the free Redis instance | Backend, Frontend, Deployment | 1 h | Both apps run locally; all `CLAUDE.md` commands pass on the empty scaffold, locally and in CI; one HERE truck route call returns 3 routes for Denver → Salt Lake City. |
| 1 | Risk + ranking logic (`risk.py`, `ranking.py`) with unit tests | Backend | 2 h | All PRD section 6 risk and ranking cases pass, plus every threshold boundary and No Travel / do-not-travel cases. |
| 2 | Geocoding, routing, checkpoints, ETAs; real HERE response saved as a fixture | Backend | 3 h | For a real trip, each route has checkpoints at the chosen spacing including origin and destination, with ETAs that increase and end at the route's arrival time. Tests for the 200-mile / 50-mile case pass. |
| 3 | Weather by ETA + `POST /api/trips/plan` end to end | Backend | 2 h | Endpoint returns the contract shape for a real trip; errors match the contract table; Open-Meteo call weight per search is logged and fits the quota. |
| 4 | Frontend: form, map, routes, checkpoints, summaries, recommendation (starts on the mock JSON, then the live API); clarity pass: weather icons, trip timeline, plain summary, risk legend (UI-7..9) | Frontend | 3 h | UI-1..6 visible with live data, built with MUI; Zod validates every response; loading and error states shown; layout checked at desktop and mobile widths with consistent spacing and alignment (NF-7). |
| 5 | Heatmap: `heatmap.py`, `GET /api/trips/heatmap/{id}`, map layer + 0–48 h slider | Heatmap & Performance | 2.5 h | Slider drags smoothly through 49 hours with zero network requests (checked in DevTools); colours match checkpoint colours. |
| 6 | Deploy + README + QA pass | Deployment, Reviewer/QA | 1.5 h | Hosted app works from a fresh browser; backend deploys from the Dockerfile; README lists setup, env vars, every PRD decision, the caching approach, the stateless-by-design note and a short "How this was built" section on the AI-assisted workflow (docs/prd.md → plan.md → api-contract.md); all tests pass in CI or locally with output shown. |
| 7 | Loom walkthrough (5–10 min) | You | 1 h | Recorded: demo, the logic and its tests, the decisions on brief gaps. |

Phases 1–3 (backend) and 4 (frontend on mocks) can run in parallel after Phase 0. Phase 5 needs Phase 3's weather module.

## 5. Risks

| Risk | Impact | Handling |
|------|--------|----------|
| HERE free plan doesn't include truck routing without a card, or returns < 3 routes | Can't meet RT-1 | Check in Phase 0. Fewer routes → waypoint fallback (RT-2). No access → Mapbox Directions (driving profile, documented as not truck-specific). |
| Open-Meteo quota: long trips at 10-mile spacing plus a 300-cell grid make many weighted calls | Errors during review or Loom | Batch requests, cache 30 min, request only the 5 needed variables and only the days needed, cap the grid. Measure call weight in Phase 3. |
| Boundary bugs in risk bands (exactly 25, 0.25, 1.00, 30,000 lb) | Wrong scores; costs the 40% logic score | Table-driven unit tests for every boundary (Phase 1) before any API work. |
| ETA drift from treating speed as constant | Wrong forecast hour at checkpoints | Interpolate per routing step, not per route. |
| Time zones: trips cross zones; departure entered in local time | Off-by-hours forecasts | Departure sent with offset; backend works in UTC; frontend formats in the browser's zone. |
| Checkpoint ETA beyond the forecast range | Missing weather | Departure limited to 7 days ahead; any missing hour → `unknown` + warning, never Low. |
| Heatmap stutters with many cells | Costs the 40% UI score | Flat hour properties + `setPaintProperty`, about 300-cell cap, no refetch on slide. |
| Render cold start (slow first request) | Reviewer sees a slow or failed first load | Health ping on page load with a visible "Waking server…" state; warm it before recording. |
| Redis unavailable or free instance limits hit | Slower searches; heatmap entry lost | `IGNORE_EXCEPTIONS` keeps requests working; no `REDIS_URL` → SQLite cache; lost heatmap → frontend re-runs the plan. |
| Upstream API timeouts | Unclear failures | 10 s timeouts, `upstream_error` with a clear message, frontend retry button. |
