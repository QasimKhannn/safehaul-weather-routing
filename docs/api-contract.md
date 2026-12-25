# API Contract: SafeHaul

The single source of truth for Backend and Frontend. Change it only by editing this file first.

- Base path: `/api`
- JSON only, `Content-Type: application/json`
- All times in responses are UTC ISO 8601 (`2026-12-05T14:00:00Z`). The frontend formats them in the browser's time zone.
- Units: miles, mph, in/hr, lb, seconds.
- Coordinates are `[lon, lat]` (GeoJSON order) everywhere.

## Shared types

```ts
type RiskLevel = "low" | "moderate" | "high" | "severe" | "no_travel" | "unknown";
// Numeric score used for average risk: low 0, moderate 1, high 2, severe 3, no_travel 4. unknown is excluded.

type Cause = "wind" | "rain" | "snow" | "wind_load";   // wind_load = a load rule raised the level
```

## 1. `GET /api/health`

Used to wake the hosted backend before a search.

**200**
```json
{ "status": "ok" }
```

## 2. `POST /api/trips/plan`

Geocodes, gets 3 routes, places checkpoints, fetches weather at each checkpoint ETA, scores risk, ranks routes. Does **not** include the heatmap; it returns a `heatmap_id` to fetch it separately, so routes appear first.

### Request

```json
{
  "origin": "Denver, CO",
  "destination": "Salt Lake City, UT",
  "departure": "2026-12-05T08:00:00-07:00",
  "load_lb": 42000,
  "spacing_mi": 25
}
```

| Field | Rule |
|-------|------|
| `origin`, `destination` | Non-empty strings, max 200 chars, must differ. |
| `departure` | ISO 8601 **with offset**. Between now − 15 min and now + 7 days. |
| `load_lb` | Number, > 0 and ≤ 120000. |
| `spacing_mi` | One of `10`, `25`, `50`. Optional, default `25`. |

### Response 200

```json
{
  "query": {
    "origin":      { "label": "Denver, CO, United States", "coord": [-104.9903, 39.7392] },
    "destination": { "label": "Salt Lake City, UT, United States", "coord": [-111.8910, 40.7608] },
    "departure": "2026-12-05T15:00:00Z",
    "load_lb": 42000,
    "spacing_mi": 25
  },
  "recommendation": {
    "route_id": "A",
    "do_not_travel": false,
    "reason": "Fewer Severe miles than Route B (0 vs 25)."
  },
  "routes": [
    {
      "id": "A",
      "rank": 1,
      "distance_mi": 521.4,
      "duration_s": 28800,
      "arrival": "2026-12-05T23:00:00Z",
      "geometry": [[-104.9903, 39.7392], [-105.01, 39.75]],
      "summary": {
        "no_travel_mi": 0,
        "severe_mi": 0,
        "high_mi": 50.0,
        "avg_risk": 0.62,
        "incomplete": false,
        "worst_checkpoint_index": 8
      },
      "checkpoints": [
        {
          "index": 0,
          "mile": 0,
          "coord": [-104.9903, 39.7392],
          "eta": "2026-12-05T15:00:00Z",
          "forecast_time": "2026-12-05T15:00:00Z",
          "weather": { "wind_mph": 12.4, "gust_mph": 20.1, "rain_in_hr": 0.0, "snow_in_hr": 0.0 },
          "risk": "low",
          "causes": []
        },
        {
          "index": 8,
          "mile": 200,
          "coord": [-106.21, 41.59],
          "eta": "2026-12-05T18:20:00Z",
          "forecast_time": "2026-12-05T18:00:00Z",
          "weather": { "wind_mph": 20.0, "gust_mph": 31.0, "rain_in_hr": 0.30, "snow_in_hr": 0.0 },
          "risk": "high",
          "causes": ["rain"]
        }
      ]
    }
  ],
  "warnings": [],
  "heatmap_id": "b3f1c2e0-6c1d-4a59-9f2e-1e8d1a0c7a11"
}
```

Field notes:

- `routes` is sorted by `rank` (1 = best), per PRD RC-4: routes without No Travel first, then complete before incomplete, then by risk miles, average risk and travel time. Ids are `A`, `B`, `C` in rank order. May hold fewer than 3 routes; a warning says so.
- `geometry` follows the road the truck drives: the routing API's full polyline, simplified with a tolerance of at most 10 m so lines stay on the road at every zoom level.
- `checkpoints` always include origin (mile 0) and destination (last, at `distance_mi`).
- `forecast_time` is the forecast hour nearest `eta`.
- When the forecast is missing: `weather` is `null`, `forecast_time` is `null` and `risk` is `"unknown"`.
- `weather.gust_mph` is `null` when only the gust value is missing. Gusts are display-only (PRD RK-3), so the checkpoint is still scored.
- `reason` compares the recommended route with the runner-up (rank 2) using comparative wording, never superlatives.
- `causes` lists every factor at the checkpoint's final level. Empty when `risk` is `low` or `unknown`.
- `summary` miles use the halfway rule (PRD RC-1). `avg_risk` is distance-weighted over known checkpoints, rounded to 2 decimals, and `null` when every checkpoint is unknown.
- `worst_checkpoint_index`: highest risk; ties go to the earliest mile. `null` if all are unknown.
- When `do_not_travel` is `true`, `route_id` is `null` and `reason` explains why. Routes are still returned and ranked.
- `warnings`: strings, e.g. `"Only 2 routes found."`, `"3 checkpoints have no forecast."`, `"Every route has missing weather data; ranking may be incomplete."`

## 3. `GET /api/trips/heatmap/{heatmap_id}`

Corridor weather grid for hours 0–48 after departure, scored for the request's load. Available for 30 minutes after the plan call.

### Response 200

```json
{
  "start": "2026-12-05T15:00:00Z",
  "hours": 49,
  "cell_deg": 0.25,
  "cells": [
    { "coord": [-105.0, 39.75], "risk": [0, 0, 1, 2, 3, -1] }
  ]
}
```

- `start` = departure rounded down to the hour. Hour `h` is `start + h hours`, for `h` = 0..48.
- `coord` is the cell centre; the cell is a square of side `cell_deg` around it.
- `risk[h]` is the numeric score (0–4) at hour `h`, or `-1` for unknown. Always 49 entries.
- The frontend loads this once per search. The slider only redraws; it makes no request.

## 4. `GET /api/places/suggest?q={text}`

Place suggestions while the user types origin or destination (IN-6). Backed by HERE Autocomplete, limited to the US and Canada.

### Response 200

```json
{ "suggestions": [ { "label": "Chicago, IL, United States" } ] }
```

- At most 5 suggestions, best first. Queries under 3 characters return `[]` without calling HERE.
- A picked `label` is sent to `/api/trips/plan` as plain text and geocoded there like anything typed.
- `q` is required, at most 200 characters (`validation_error` otherwise). HERE failures are `upstream_error`.

## Errors

Every non-2xx response has this shape:

```json
{
  "error": {
    "code": "validation_error",
    "message": "Some fields are invalid.",
    "fields": { "load_lb": "Must be greater than 0." }
  }
}
```

`fields` is present for `validation_error` and `geocode_failed`. For `geocode_failed` it names the place that failed, e.g. `{ "destination": "Place not found." }`.

| HTTP | `code` | When |
|------|--------|------|
| 400 | `validation_error` | Request body fails the rules above. |
| 404 | `heatmap_not_found` | Unknown or expired `heatmap_id`. Frontend re-runs the plan. |
| 404 | `not_found` | Unknown path. |
| 405 | `method_not_allowed` | Wrong HTTP method for a known path. |
| 422 | `geocode_failed` | Origin or destination not found. `fields` names which (`origin`, `destination` or both). |
| 422 | `no_route` | Routing API found no truck route. |
| 502 | `upstream_error` | Routing, geocoding or weather API failed or timed out. |
| 500 | `internal_error` | Anything else. No stack traces in the body. |
