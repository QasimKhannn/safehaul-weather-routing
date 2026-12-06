# PRD: SafeHaul — Weather-Aware Truck Routing

Source: Spotter full stack assessment brief (`docs/fs-assessment-spotter.pdf`).

Stack (required by the brief): **React** frontend, **Django** backend. Third-party APIs for routing, geocoding and weather. The frontend uses Material UI, the stack named in Spotter's job description.

## 1. Problem

A truck driver asks: **"If I leave at this time with this load, which route is safest?"**

Weather depends on where the truck is and when it gets there. If the truck leaves at 8:00 and reaches mile 200 at 12:00, the app must use the 12:00 forecast at mile 200, not the current weather.

## 2. Goals

- Compare 3 routes using the forecast at each checkpoint for the truck's arrival time there.
- Apply Spotter's risk and load rules exactly.
- Recommend one route and say why.
- Show routes, checkpoints and a 0–48 h weather heatmap on a smooth, fast map.

**Non-goals:** accounts, login, saved trips, AI chat, building a routing engine, comparing departure times automatically.

## 3. User flow

1. Driver enters origin, destination, departure date/time and load weight (lb).
2. App returns 3 routes, the recommended one highlighted, with a one-line reason.
3. Driver inspects routes and checkpoints on the map and moves the heatmap slider.
4. To try another departure time or spacing, the driver changes it and the app recalculates.

## 4. Functional requirements

### 4.1 Inputs

| ID | Requirement |
|----|-------------|
| IN-1 | Origin and destination as place names or addresses, geocoded to coordinates. |
| IN-2 | Departure date/time, in the driver's local time. Must be within the range the forecast covers. |
| IN-3 | Load weight in lb, a positive number. |
| IN-4 | Checkpoint spacing: 10, 25 or 50 miles. Default 25. |
| IN-5 | Invalid or ungeocodable inputs show a clear error next to the field. |
| IN-6 | While typing origin or destination, the form suggests matching places (US and Canada) to pick from. |

### 4.2 Routes

| ID | Requirement |
|----|-------------|
| RT-1 | Get 3 route options from a third-party routing API. |
| RT-2 | If the API returns fewer than 3, generate alternatives (e.g. via intermediate waypoints). If still fewer than 3, show what exists and say so. |
| RT-3 | Each route has geometry, distance and driving time. |

### 4.3 Checkpoints and ETA

| ID | Requirement |
|----|-------------|
| CP-1 | Checkpoints are placed automatically along each route at the chosen spacing, measured along the road. The driver does not place them. |
| CP-2 | Origin and destination are always checkpoints. A spacing mark within 1 mi of the destination is dropped, so the destination is never a near-duplicate of the previous checkpoint. |
| CP-3 | Checkpoint ETA = departure time + driving time to that point, from the routing API. |
| CP-4 | Weather at a checkpoint uses the forecast hour nearest its ETA. |
| CP-5 | Changing spacing or departure time recalculates all routes and the recommendation. |

### 4.4 Risk rules

Each checkpoint is classified on wind, rain and snow. Its risk is the **worst** of the three, after load rules.

| Condition | Low | Moderate | High | Severe | No Travel |
|-----------|-----|----------|------|--------|-----------|
| Wind (mph) | < 25 | 25–34 | 35–44 | 45–54 | ≥ 55 |
| Rain (in/hr) | < 0.10 | 0.10–0.25 | 0.25–0.50 | 0.50–1.00 | > 1.00 |
| Snow (in/hr) | < 0.5 | 0.5–1.0 | 1.0–2.0 | 2.0–3.0 | > 3.0 |

Load rules (override wind level):

- Wind ≥ 55 mph → No Travel for any load.
- Wind 45–54 mph and load > 30,000 lb → No Travel.
- Wind 35–44 mph and load > 40,000 lb → Severe.

| ID | Requirement |
|----|-------------|
| RK-1 | Boundaries: a value equal to a band's lower bound belongs to that band (rain 0.25 → High, wind 35 → High). |
| RK-2 | Rain exactly 1.00 and snow exactly 3.0 stay Severe, since No Travel is "> ". |
| RK-3 | Wind uses sustained wind speed. Gusts are displayed but not scored. |
| RK-4 | If weather is unavailable for a checkpoint, its risk is Unknown, never Low. |

### 4.5 Route summary and recommendation

| ID | Requirement |
|----|-------------|
| RC-1 | Each checkpoint's risk covers the road halfway to the neighbouring checkpoints on either side. |
| RC-2 | Per route: No Travel miles, Severe miles, High miles, average risk, travel time. |
| RC-3 | Average risk is distance-weighted, scored Low = 0, Moderate = 1, High = 2, Severe = 3, No Travel = 4. |
| RC-4 | Rank routes by, in order: (1) routes without any No Travel checkpoint before routes with one, then fewest No Travel miles; (2) complete routes before incomplete ones (RC-6), then fewest Unknown miles; (3) fewest Severe miles; (4) fewest High miles; (5) lowest average risk; (6) shortest travel time. Steps 3–6 are the brief's order unchanged. Steps 1–2 are our additions, because the brief's ranking mentions neither No Travel nor missing data. Known danger (No Travel) outranks missing data, so a route through No Travel conditions is never preferred over one without. |
| RC-5 | If every route has at least one No Travel checkpoint, show "Do not travel at this time" and recommend none. |
| RC-6 | A route with any Unknown checkpoint is marked incomplete. If every route is incomplete, a warning is shown. Average risk excludes Unknown checkpoints and is null when every checkpoint is Unknown. The route flags "has No Travel" and "incomplete" come from checkpoint risk levels, never from rounded mile totals. |
| RC-7 | Show a one-line reason for the recommendation, e.g. "Avoids 25 Severe miles; 1 h 50 m longer than Route B." |

### 4.6 Map and results UI

| ID | Requirement |
|----|-------------|
| UI-1 | All routes on the map, the recommended one visually emphasised. |
| UI-2 | Checkpoints coloured by risk level. Selecting one shows mile, ETA, wind, gusts, rain, snow and risk. |
| UI-3 | Route summary panel comparing all routes (the RC-2 values). |
| UI-4 | The worst checkpoint per route: mile, ETA, risk and cause. |
| UI-5 | Show the spacing used, e.g. "Checked every 25 miles". |
| UI-6 | Loading and error states for every request. |
| UI-7 | Wind, gusts, rain and snow values carry a weather icon wherever they appear (checkpoint details, timeline, worst checkpoint). |
| UI-8 | Trip timeline for the selected route: checkpoints in ETA order, each showing time, mile, risk level and its cause with value (e.g. "12:30 PM · mile 210 · High · wind 38 mph"). |
| UI-9 | A plain-language summary at the top of the results states the recommended route and the main reason in one sentence. A risk legend explains what each level means. |

### 4.7 Weather heatmap

| ID | Requirement |
|----|-------------|
| HM-1 | Heatmap covers a corridor around all routes. |
| HM-2 | Slider runs 0–48 h; hour 0 is the departure time. |
| HM-3 | The heatmap shows forecast weather (wind, rain, snow) across the corridor, coloured on the brief's risk scale for the entered load, using the same colours as checkpoints. |
| HM-4 | All 48 hours load once per search. Moving the slider only redraws; it makes no network request. |

## 5. Non-functional requirements

| ID | Requirement |
|----|-------------|
| NF-1 | Slider and map interaction stay smooth (no visible stutter while dragging). |
| NF-2 | Calculations run in UTC; display in the driver's local time. |
| NF-3 | Units shown in mph and in/hr; API units are converted. |
| NF-4 | API keys stay on the backend, never in the frontend bundle. |
| NF-5 | Risk, ranking and checkpoint logic live in the Django backend with unit tests, including every boundary value. |
| NF-6 | Routing, weather, risk and ranking are separate modules. |
| NF-7 | Layout works on desktop and mobile widths, with consistent spacing and alignment. |
| NF-8 | Repeated weather lookups are cached. The app keeps working if the cache service is unavailable. |

## 6. Acceptance criteria

- A 200-mile route at 50-mile spacing has checkpoints at miles 0, 50, 100, 150, 200.
- 42,000 lb in 38 mph wind → Severe.
- 30,000 lb in 50 mph wind → Severe; 30,001 lb → No Travel.
- Any load in 55 mph wind → No Travel.
- Rain 0.25 in/hr → High; rain 1.00 → Severe; rain 1.01 → No Travel.
- Ranking: Route A (0 Severe, 50 High, 7 h) beats C (0 Severe, 75 High, 6 h), which beats B (25 Severe, 0 High, 5 h).
- A complete route with 10 Severe miles ranks above an incomplete route with 0 Severe miles.
- An incomplete route with no No Travel checkpoint ranks above a complete route with 50 No Travel miles.
- A route whose only No Travel checkpoint covers under 0.05 mi still counts as having No Travel (domain-level test; the planner itself never creates such short coverage, see CP-2).
- Moving the heatmap slider makes no network request.

## 7. Known limitations

- ETAs ignore driver rest breaks (hours-of-service rules), so long trips may arrive later than shown.
- Forecasts are point samples at checkpoints; weather between checkpoints is assumed equal to the nearer one.

## 8. Deliverables

- GitHub repository with README documenting the decisions above.
- Hosted application.
- 5–10 minute Loom walkthrough.

## 9. Evaluation mapping

| Weight | Area | Covered by |
|--------|------|------------|
| 40% | Routes, weather, risk, recommendation | 4.2–4.5, NF-5, section 6 |
| 40% | UI, map, heatmap smoothness and performance | 4.6, 4.7, NF-1, NF-7, NF-8 |
| 15% | Code quality | NF-4, NF-6 |
| 5% | Docs and walkthrough | Section 8 |
