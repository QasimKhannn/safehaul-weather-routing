# SafeHaul: weather-aware truck routing

**"If I leave at this time with this load, which route is safest?"**

SafeHaul compares up to 3 truck routes, using the forecast at each checkpoint **for the time the truck gets there**. It applies Spotter's wind, rain, snow and load rules, recommends one route with a reason, and shows a 0–48 h weather heatmap over the corridor.

- **Live app:** https://safehaul-weather-routing.vercel.app
- **API:** https://safehaul-api.onrender.com/api/health (free tier: the first request after idle takes ~50 s to wake)
- **Walkthrough:** https://www.loom.com/share/eaa8b930e4c14772854bd63353f231a5

Stack: React 19 + TypeScript + MUI + MapLibre (Vercel) · Django 5 + DRF (Render, Docker) · HERE truck routing and geocoding · Open-Meteo forecasts · Redis cache (Upstash).

## How it works

1. **Geocode** origin and destination (HERE Geocoding v7). Weak fuzzy matches are rejected, so nonsense input gets "Place not found." next to the field.
2. **Routes:** HERE Routing v8 in truck mode with `alternatives=2`. If HERE returns fewer than 3, the backend asks for more through intermediate waypoints. If there are still fewer than 3, it shows what exists and says so.
3. **Checkpoints** every 10, 25 or 50 miles along the road, plus origin and destination. ETAs are interpolated within each HERE route section, not from one average speed, so they track real road speeds.
4. **Weather:** Open-Meteo hourly forecast at the hour nearest each checkpoint's ETA. The app requests only the UTC days needed, batches up to 100 locations per call, and caches results for 30 min per rounded coordinate per day.
5. **Risk:** each checkpoint gets the worst of its wind, rain and snow levels, after the load rules. Missing data is **Unknown, never Low**.
6. **Ranking and recommendation** (below), with a reason that compares the winner to the runner-up, e.g. "Fewer Severe miles than Route B (0 vs 50)."
7. **Heatmap:** a corridor grid of about 300 cells is scored for every hour from departure to +48 h. It loads once per search, and the slider only changes the layer's paint expression, so dragging it makes **no network requests**.

### Risk rules (from the brief)

| Condition | Low | Moderate | High | Severe | No Travel |
|---|---|---|---|---|---|
| Wind (mph) | < 25 | 25–34 | 35–44 | 45–54 | ≥ 55 |
| Rain (in/hr) | < 0.10 | 0.10–0.25 | 0.25–0.50 | 0.50–1.00 | > 1.00 |
| Snow (in/hr) | < 0.5 | 0.5–1.0 | 1.0–2.0 | 2.0–3.0 | > 3.0 |

Load rules: wind ≥ 55 mph → No Travel; 45–54 mph with load > 30,000 lb → No Travel; 35–44 mph with load > 40,000 lb → Severe.

## Decisions on gaps in the brief

| Gap | Decision | Why |
|---|---|---|
| Band edges overlap (e.g. rain 0.25 is in two bands) | A value on a band's lower bound belongs to that band (rain 0.25 → High). Rain 1.00 and snow 3.0 stay Severe, because No Travel is "> ". | One reading, applied everywhere, tested at every boundary. |
| How many miles a checkpoint "covers" | Halfway to each neighbouring checkpoint. | Each stretch of road is counted exactly once. |
| Ranking ignores No Travel and missing data | Two steps go **before** the brief's order: (1) routes with no No Travel checkpoint, then fewest No Travel miles; (2) complete weather data, then fewest Unknown miles. Then the brief's order unchanged: Severe miles → High miles → average risk → travel time. | Known danger outranks missing data, and missing data must not look safe. A route through No Travel is never recommended over one without. |
| Every route has No Travel | "Do not travel at this time", and no recommendation. | A recommendation would be unsafe. |
| Gusts | Shown, not scored. | The brief's wind table is sustained wind. |
| Spacing mark within 1 mi of the destination | Dropped. | Prevents a near-duplicate last checkpoint. |
| Departure range | Now − 15 min to now + 7 days. | Forecast hours later than that get unreliable or are missing. |

## Project layout

```
backend/   Django + DRF API
  trips/domain/    pure logic: risk, ranking, checkpoints, geometry, grid. No Django, no I/O, no clock.
  trips/services/  HERE, Open-Meteo, cache, plan orchestration, heatmap
  trips/api/       thin HTTP layer and contract error mapping
frontend/  Vite + React + TypeScript (strict) + MUI + MapLibre
  src/api/         fetch client and Zod schemas mirroring the contract
  src/features/    trip-form, results, map, heatmap
  src/shared/      risk levels and colours (one source for checkpoints and heatmap), formatting
docs/      prd.md, plan.md, api-contract.md, diagrams.md
```

API keys stay on the backend. Every API response is validated with Zod before the UI uses it.

## Run locally

Backend (needs [uv](https://docs.astral.sh/uv/)), from `backend/`:

```
uv sync
cp .env.example .env          # set DJANGO_SECRET_KEY, HERE_API_KEY, DJANGO_DEBUG=true
uv run python manage.py createcachetable
uv run python manage.py runserver
```

Frontend (needs pnpm 10), from `frontend/`:

```
pnpm install
cp .env.example .env.local    # VITE_API_BASE_URL=http://localhost:8000
pnpm dev                      # http://localhost:5173
```

### Environment variables

| Variable | Where | Required | Notes |
|---|---|---|---|
| `DJANGO_SECRET_KEY` | backend | yes | Long random string, different per environment. |
| `HERE_API_KEY` | backend | yes | HERE Geocoding & Search v7 + Routing v8. Never sent to the browser. |
| `DJANGO_DEBUG` | backend | no | `true` only locally. Default `false`. |
| `DJANGO_ALLOWED_HOSTS` | backend | in prod | Comma-separated, e.g. `.onrender.com`. |
| `CORS_ALLOWED_ORIGINS` | backend | in prod | The frontend origin, e.g. the Vercel URL. |
| `REDIS_URL` | backend | no | Unset → SQLite database cache. |
| `OPEN_METEO_URL` | backend | in prod | Forecast endpoint. Default: Open-Meteo directly. In production: the frontend's `/api/forecast` function (see Deployment). |
| `VITE_API_BASE_URL` | frontend | yes | Backend URL, no trailing slash. |
| `VITE_USE_MOCK_API` | frontend | no | Dev only. Production builds always call the API. |

## Tests and CI

```
# backend/
uv run ruff check . && uv run ruff format --check . && uv run mypy . && uv run pytest
# frontend/
pnpm lint && pnpm typecheck && pnpm test && pnpm build
```

- **Backend:** table-driven tests for every risk boundary and load rule, ranking, checkpoints and ETAs, plus acceptance tests for every case in `docs/prd.md` §6. Service tests replay recorded HERE and Open-Meteo responses and never call live APIs.
- **Frontend:** Vitest tests for schemas, the client, formatting and the heatmap builders.
- **CI:** GitHub Actions runs both sets on every push and pull request.

## Caching

| Data | Key | TTL |
|---|---|---|
| Geocodes | normalised query (hashed) | 24 h |
| Routes | origin, destination, waypoint, departure hour (UTC) | 30 min |
| Weather | rounded coordinate (≈1 km) + UTC day | 30 min |
| Heatmap | trip inputs, then the built grid, under `heatmap_id` | 30 min |

- **Backend:** Redis via `django-redis` with `IGNORE_EXCEPTIONS`, so a Redis outage only skips the cache. Without `REDIS_URL`, the cache falls back to SQLite.
- **Effect:** a repeated search makes no external calls, and plans and heatmaps share cached weather days.

**Stateless by design:** there are no database models. Saved trips would be a `Trip` model, left out to keep the focus on routing and risk correctness.

## Deployment

- **Backend:** Render Docker web service in Oregon on the free plan, health check `/api/health` (settings also captured in `render.yaml`). The image is built from `backend/Dockerfile`; it runs as non-root with gunicorn and dependencies from `uv.lock`.
- **Frontend:** Vercel, root directory `frontend/`, config in `frontend/vercel.json`.
- **Secrets:** `HERE_API_KEY`, `REDIS_URL` and `CORS_ALLOWED_ORIGINS` are set in the Render dashboard, and `VITE_API_BASE_URL` in Vercel.
- **Weather calls in production:** Open-Meteo's free tier limits requests per IP, and Render's free tier shares outbound IPs with other apps, which used up the daily limit. The backend therefore sends forecast requests through a small Vercel Function (`frontend/api/forecast.ts`) that forwards only to Open-Meteo's forecast endpoint.
- **Cold start:** Render's free tier sleeps when idle. The frontend pings `/api/health` on load and shows "Waking server…" until it answers.

## Known limitations

- ETAs ignore hours-of-service rest breaks, so long trips may arrive later than shown.
- Weather is sampled at checkpoints; road between checkpoints takes the nearer checkpoint's risk.
- Routing uses HERE's default truck profile. Load weight is used only for the brief's risk rules.
- Open-Meteo's free tier allows about 10,000 calls a day, and a new heatmap corridor uses up to about 300, so a few dozen new corridors a day. Repeat searches are cached.
- The MapLibre chunk is over 1 MB. It is split into its own vendor chunk so browsers cache it between deploys. It isn't lazy-loaded, because the map is the main view.

## How this was built

The work followed a spec-first, AI-assisted workflow:

1. The brief became `docs/prd.md`, with requirement IDs and acceptance criteria.
2. `docs/plan.md` set the stack, ownership and phases.
3. `docs/api-contract.md` fixed the API that both sides built against.

Separate Claude Code agents then built the work in phases: backend, frontend, heatmap and performance, and deployment. A QA agent reviewed each round against the PRD and wrote the acceptance tests. Every phase had to pass the same lint, type, test and build checks as CI. I reviewed each phase report, made the calls on gaps in the brief, and verified the results by hand.
