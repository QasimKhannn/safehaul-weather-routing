import type { FeatureCollection, LineString, Point } from 'geojson'
import type { Coord, RiskLevel, Route } from '../../api/schemas'
import { RISK_STYLES } from '../../shared/risk'

// Pure builders for the map's GeoJSON sources, so map behaviour can be tested without WebGL.

export interface RouteLineProps {
  routeId: string
  selected: boolean
  /** Stays true whichever route is selected, so the map always shows the recommendation (UI-1). */
  recommended: boolean
}

export interface CheckpointPointProps {
  routeId: string
  index: number
  risk: RiskLevel
  color: string
  selected: boolean
}

export function routeLinesGeoJson(
  routes: readonly Route[],
  selectedRouteId: string | null,
  recommendedRouteId: string | null,
): FeatureCollection<LineString, RouteLineProps> {
  return {
    type: 'FeatureCollection',
    features: routes.map((route) => ({
      type: 'Feature',
      geometry: { type: 'LineString', coordinates: route.geometry },
      properties: {
        routeId: route.id,
        selected: route.id === selectedRouteId,
        recommended: route.id === recommendedRouteId,
      },
    })),
  }
}

/** Checkpoints of the selected route only; the other routes stay as context lines. */
export function checkpointsGeoJson(
  routes: readonly Route[],
  selectedRouteId: string | null,
  selectedCheckpointIndex: number | null,
): FeatureCollection<Point, CheckpointPointProps> {
  const route = routes.find((r) => r.id === selectedRouteId)
  return {
    type: 'FeatureCollection',
    features: (route?.checkpoints ?? []).map((checkpoint) => ({
      type: 'Feature',
      geometry: { type: 'Point', coordinates: checkpoint.coord },
      properties: {
        routeId: route?.id ?? '',
        index: checkpoint.index,
        risk: checkpoint.risk,
        color: RISK_STYLES[checkpoint.risk].color,
        selected: checkpoint.index === selectedCheckpointIndex,
      },
    })),
  }
}

/** [[minLon, minLat], [maxLon, maxLat]] around every route, or null when there are none. */
export function boundsOfRoutes(routes: readonly Route[]): [Coord, Coord] | null {
  const coords = routes.flatMap((route) => route.geometry)
  const first = coords[0]
  if (!first) return null
  let [minLon, minLat] = first
  let [maxLon, maxLat] = first
  for (const [lon, lat] of coords) {
    minLon = Math.min(minLon, lon)
    minLat = Math.min(minLat, lat)
    maxLon = Math.max(maxLon, lon)
    maxLat = Math.max(maxLat, lat)
  }
  return [
    [minLon, minLat],
    [maxLon, maxLat],
  ]
}
