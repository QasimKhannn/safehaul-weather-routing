import type { Feature, FeatureCollection, Polygon } from 'geojson'
import type { ExpressionSpecification } from 'maplibre-gl'
import type { HeatmapResponse } from '../../api/schemas'
import { formatTime } from '../../shared/format'
import { RISK_STYLES } from '../../shared/risk'

// Pure builders for the heatmap layer (HM-3, HM-4), testable without WebGL. All 49 hours live
// in one GeoJSON source; changing the hour only swaps the fill-color expression.

export const HEATMAP_SOURCE = 'heatmap'
export const HEATMAP_LAYER = 'heatmap-fill'
export const LAST_HOUR = 48
/** Low enough that roads, labels and the route lines stay readable through it. */
export const HEATMAP_OPACITY = 0.45
/** Contract value for an hour with no forecast. Drawn transparent, shown as "No data". */
export const UNKNOWN_SCORE = -1

const TRANSPARENT = 'rgba(0, 0, 0, 0)'

/** Flat properties h0..h48 so a paint expression can read any hour with ["get", "h<N>"]. */
export type HourProperties = Record<`h${number}`, number>

export function hourProperty(hour: number): `h${number}` {
  return `h${hour}`
}

/** One square polygon per cell, its centre ± cell_deg / 2, carrying every hour's score. */
export function heatmapGeoJson(
  heatmap: HeatmapResponse,
): FeatureCollection<Polygon, HourProperties> {
  const half = heatmap.cell_deg / 2
  return {
    type: 'FeatureCollection',
    features: heatmap.cells.map((cell): Feature<Polygon, HourProperties> => {
      const [lon, lat] = cell.coord
      const properties: HourProperties = {}
      cell.risk.forEach((score, hour) => {
        properties[hourProperty(hour)] = score
      })
      return {
        type: 'Feature',
        geometry: {
          type: 'Polygon',
          coordinates: [
            [
              [lon - half, lat - half],
              [lon + half, lat - half],
              [lon + half, lat + half],
              [lon - half, lat + half],
              [lon - half, lat - half],
            ],
          ],
        },
        properties,
      }
    }),
  }
}

/**
 * Fill colour for one hour: the checkpoint colours from shared/risk by contract score
 * (low 0 … no_travel 4), with unknown (-1) transparent.
 */
export function heatmapFillColor(hour: number): ExpressionSpecification {
  return [
    'match',
    ['get', hourProperty(hour)],
    0,
    RISK_STYLES.low.color,
    1,
    RISK_STYLES.moderate.color,
    2,
    RISK_STYLES.high.color,
    3,
    RISK_STYLES.severe.color,
    4,
    RISK_STYLES.no_travel.color,
    TRANSPARENT,
  ]
}

/** "+5 h · Sat 1:00 PM" in the browser's time zone; 49 hours span three days, so the day shows. */
/** "Sun 7:00 AM": the clock time `hour` hours after the heatmap's start. */
export function forecastTime(startIsoUtc: string, hour: number): string {
  return formatTime(new Date(Date.parse(startIsoUtc) + hour * 3_600_000).toISOString())
}

export function hourLabel(startIsoUtc: string, hour: number): string {
  return `+${hour} h · ${forecastTime(startIsoUtc, hour)}`
}
