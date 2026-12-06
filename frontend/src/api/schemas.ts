import { z } from 'zod'

// Mirrors docs/api-contract.md. Change the contract first, then this file.

export const riskLevelSchema = z.enum(['low', 'moderate', 'high', 'severe', 'no_travel', 'unknown'])
export type RiskLevel = z.infer<typeof riskLevelSchema>

export const causeSchema = z.enum(['wind', 'rain', 'snow', 'wind_load'])
export type Cause = z.infer<typeof causeSchema>

const isoUtcSchema = z.iso.datetime()
const coordSchema = z.tuple([z.number(), z.number()])
export type Coord = z.infer<typeof coordSchema>

export const spacingSchema = z.union([z.literal(10), z.literal(25), z.literal(50)])
export type SpacingMi = z.infer<typeof spacingSchema>

export const healthResponseSchema = z.object({ status: z.literal('ok') })

export const planRequestSchema = z.object({
  origin: z.string().min(1).max(200),
  destination: z.string().min(1).max(200),
  departure: z.iso.datetime({ offset: true }),
  load_lb: z.number().positive().max(120000),
  spacing_mi: spacingSchema,
})
export type PlanRequest = z.infer<typeof planRequestSchema>

const placeSchema = z.object({ label: z.string(), coord: coordSchema })

export const weatherSchema = z.object({
  wind_mph: z.number(),
  /** Null when only the gust value is missing; gusts are display-only (PRD RK-3). */
  gust_mph: z.number().nullable(),
  rain_in_hr: z.number(),
  snow_in_hr: z.number(),
})
export type Weather = z.infer<typeof weatherSchema>

export const checkpointSchema = z
  .object({
    index: z.number().int().nonnegative(),
    mile: z.number().nonnegative(),
    coord: coordSchema,
    eta: isoUtcSchema,
    /** Null exactly when `weather` is null (no forecast). */
    forecast_time: isoUtcSchema.nullable(),
    weather: weatherSchema.nullable(),
    risk: riskLevelSchema,
    causes: z.array(causeSchema),
  })
  .refine((checkpoint) => (checkpoint.forecast_time === null) === (checkpoint.weather === null), {
    error: 'forecast_time must be null exactly when weather is null',
  })
export type Checkpoint = z.infer<typeof checkpointSchema>

export const routeSummarySchema = z.object({
  no_travel_mi: z.number().nonnegative(),
  severe_mi: z.number().nonnegative(),
  high_mi: z.number().nonnegative(),
  /** Null when every checkpoint is unknown (PRD RC-6). */
  avg_risk: z.number().min(0).max(4).nullable(),
  incomplete: z.boolean(),
  worst_checkpoint_index: z.number().int().nonnegative().nullable(),
})
export type RouteSummary = z.infer<typeof routeSummarySchema>

export const routeSchema = z.object({
  id: z.string().min(1),
  rank: z.number().int().positive(),
  distance_mi: z.number().nonnegative(),
  duration_s: z.number().nonnegative(),
  arrival: isoUtcSchema,
  geometry: z.array(coordSchema).min(2),
  summary: routeSummarySchema,
  checkpoints: z.array(checkpointSchema).min(2),
})
export type Route = z.infer<typeof routeSchema>

export const planResponseSchema = z.object({
  query: z.object({
    origin: placeSchema,
    destination: placeSchema,
    departure: isoUtcSchema,
    load_lb: z.number(),
    spacing_mi: spacingSchema,
  }),
  recommendation: z.object({
    route_id: z.string().nullable(),
    do_not_travel: z.boolean(),
    reason: z.string(),
  }),
  routes: z.array(routeSchema),
  warnings: z.array(z.string()),
  heatmap_id: z.string(),
})
export type PlanResponse = z.infer<typeof planResponseSchema>

const HEATMAP_HOURS = 49

export const heatmapResponseSchema = z.object({
  start: isoUtcSchema,
  hours: z.literal(HEATMAP_HOURS),
  cell_deg: z.number().positive(),
  cells: z.array(
    z.object({
      coord: coordSchema,
      risk: z.array(z.number().int().min(-1).max(4)).length(HEATMAP_HOURS),
    }),
  ),
})
export type HeatmapResponse = z.infer<typeof heatmapResponseSchema>

// --- GET /api/places/suggest (IN-6) ---

export const MAX_PLACE_SUGGESTIONS = 5

export const placeSuggestionsResponseSchema = z.object({
  suggestions: z.array(z.object({ label: z.string().min(1) })).max(MAX_PLACE_SUGGESTIONS),
})

export const errorCodeSchema = z.enum([
  'validation_error',
  'heatmap_not_found',
  'geocode_failed',
  'no_route',
  'upstream_error',
  'internal_error',
])
export type ErrorCode = z.infer<typeof errorCodeSchema>

// `fields` is required for validation_error and geocode_failed, and absent otherwise.
// For geocode_failed it names only the place(s) that failed.
const geocodeFieldsSchema = z
  .strictObject({ origin: z.string().optional(), destination: z.string().optional() })
  .refine((fields) => fields.origin !== undefined || fields.destination !== undefined, {
    error: 'geocode_failed must name origin and/or destination',
  })

export const errorResponseSchema = z.object({
  error: z.discriminatedUnion('code', [
    z.object({
      code: z.literal('validation_error'),
      message: z.string(),
      fields: z.record(z.string(), z.string()),
    }),
    z.object({
      code: z.literal('geocode_failed'),
      message: z.string(),
      fields: geocodeFieldsSchema,
    }),
    z.object({
      code: errorCodeSchema.exclude(['validation_error', 'geocode_failed']),
      message: z.string(),
    }),
  ]),
})
export type ErrorResponse = z.infer<typeof errorResponseSchema>
