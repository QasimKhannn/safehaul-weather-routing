# Diagrams: SafeHaul

Visual companion to `prd.md`, `plan.md` and `api-contract.md`. Mermaid diagrams render on GitHub.

## 1. System architecture

```mermaid
flowchart LR
  U["Driver's browser"] --> FE["React + MUI app<br/>Vercel"]
  FE -->|"REST / JSON"| BE["Django + DRF API<br/>Render, Docker"]
  FE --> T["OpenFreeMap<br/>map tiles"]
  BE --> HERE["HERE<br/>geocoding + truck routing"]
  BE --> OM["Open-Meteo<br/>hourly forecast"]
  BE --> R[("Redis cache<br/>fallback: SQLite")]
```

API keys live only in the backend. The browser never calls HERE or Open-Meteo directly.

## 2. Trip planning request

```mermaid
sequenceDiagram
  participant FE as React app
  participant API as Django API
  participant H as HERE
  participant W as Open-Meteo
  participant C as Redis

  FE->>API: POST /api/trips/plan
  API->>API: Validate input
  API->>H: Geocode origin and destination
  API->>H: Truck routes, up to 3
  opt Fewer than 3 routes returned
    API->>H: Request alternatives via intermediate waypoints
  end
  API->>API: Place checkpoints, compute ETAs
  API->>C: Look up cached forecasts
  API->>W: Fetch missing forecasts, batched
  API->>C: Store forecasts for 30 min
  API->>API: Score risk, rank routes
  API->>C: Store trip inputs under heatmap_id
  API-->>FE: Routes, checkpoints, recommendation, heatmap_id

  FE->>API: GET /api/trips/heatmap/{id}
  API->>C: Read trip inputs
  API->>C: Look up cached forecasts for grid cells
  API->>W: Fetch missing 49-hour forecasts, batched
  API->>API: Score each cell and hour for the load
  API->>C: Store grid
  API-->>FE: Grid, 49 hours of risk per cell
  Note over FE: Slider redraws locally, no further requests
```

Routes appear as soon as the plan call returns. The heatmap loads right after.

## 3. Checkpoints along a route

Example: departure 08:00, 25-mile spacing. Each checkpoint uses the forecast hour nearest its own ETA.

```mermaid
flowchart LR
  C0["Mile 0<br/>ETA 08:00<br/>forecast 08:00"] --> C1["Mile 25<br/>ETA 08:27<br/>forecast 08:00"]
  C1 --> C2["Mile 50<br/>ETA 08:55<br/>forecast 09:00"]
  C2 --> C3["..."]
  C3 --> C4["Mile 200<br/>ETA 12:05<br/>forecast 12:00"]
```

Each checkpoint's risk covers the road halfway to its neighbours. So mile 25 covers miles 12.5 to 37.5, and the destination covers the last half gap.

## 4. Risk at one checkpoint

```mermaid
flowchart TD
  A["Forecast at checkpoint ETA"] --> B{"Forecast available?"}
  B -- No --> U["Unknown<br/>never Low"]
  B -- Yes --> W["Wind level from table"]
  B -- Yes --> RN["Rain level from table"]
  B -- Yes --> S["Snow level from table"]

  W --> L1{"Wind ≥ 55 mph?"}
  L1 -- Yes --> NT["No Travel"]
  L1 -- No --> L2{"Wind 45–54 mph and<br/>load > 30,000 lb?"}
  L2 -- Yes --> NT
  L2 -- No --> L3{"Wind 35–44 mph and<br/>load > 40,000 lb?"}
  L3 -- Yes --> SV["Severe"]
  L3 -- No --> WT["Wind level unchanged"]

  NT --> MAX["Checkpoint risk =<br/>worst of wind, rain, snow"]
  SV --> MAX
  WT --> MAX
  RN --> MAX
  S --> MAX
```

## 5. Route ranking

```mermaid
flowchart TD
  S["Summarise every route:<br/>No Travel, Unknown, Severe, High miles,<br/>average risk, travel time"] --> D{"Every route has a<br/>No Travel checkpoint?"}
  D -- Yes --> X["Do not travel at this time<br/>no route recommended"]
  D -- No --> R1["1st: no No Travel checkpoint,<br/>then fewest No Travel miles"]
  R1 -- tie --> R2["2nd: complete weather data,<br/>then fewest Unknown miles"]
  R2 -- tie --> R3["3rd: fewest Severe miles"]
  R3 -- tie --> R4["4th: fewest High miles"]
  R4 -- tie --> R5["5th: lowest average risk"]
  R5 -- tie --> R6["6th: shortest travel time"]
  R1 --> P["Best route recommended<br/>with a one-line reason"]
  R2 --> P
  R3 --> P
  R4 --> P
  R5 --> P
  R6 --> P
```

Each step only breaks ties left by the step before it. Steps 1–2 (PRD RC-4) put known danger first, then missing data. Steps 3–6 compare risk miles, average risk and travel time.

## 6. Two weather views on the map

```mermaid
flowchart LR
  subgraph CP["Route checkpoints"]
    direction TB
    Q1["What will the truck face?"] --> T1["Each point uses its own ETA"]
  end
  subgraph HM["Corridor heatmap"]
    direction TB
    Q2["What is the weather across<br/>the area at hour X?"] --> T2["One time for all cells,<br/>chosen on the 0–48 h slider"]
  end
```
