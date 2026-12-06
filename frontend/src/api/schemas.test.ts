import { describe, expect, it } from 'vitest'
import mockPlan from '../mocks/plan-response.json'
import {
  placeSuggestionsResponseSchema,
  checkpointSchema,
  errorResponseSchema,
  heatmapResponseSchema,
  planRequestSchema,
  planResponseSchema,
} from './schemas'

// The response example from docs/api-contract.md, trimmed to one checkpoint.
const contractExample = {
  query: {
    origin: { label: 'Denver, CO, United States', coord: [-104.9903, 39.7392] },
    destination: { label: 'Salt Lake City, UT, United States', coord: [-111.891, 40.7608] },
    departure: '2026-12-05T15:00:00Z',
    load_lb: 42000,
    spacing_mi: 25,
  },
  recommendation: { route_id: 'A', do_not_travel: false, reason: 'Fewest Severe miles.' },
  routes: [
    {
      id: 'A',
      rank: 1,
      distance_mi: 521.4,
      duration_s: 28800,
      arrival: '2026-12-05T23:00:00Z',
      geometry: [
        [-104.9903, 39.7392],
        [-105.01, 39.75],
      ],
      summary: {
        no_travel_mi: 0,
        severe_mi: 0,
        high_mi: 50.0,
        avg_risk: 0.62,
        incomplete: false,
        worst_checkpoint_index: 8,
      },
      checkpoints: [
        {
          index: 0,
          mile: 0,
          coord: [-104.9903, 39.7392],
          eta: '2026-12-05T15:00:00Z',
          forecast_time: '2026-12-05T15:00:00Z',
          weather: { wind_mph: 12.4, gust_mph: 20.1, rain_in_hr: 0.0, snow_in_hr: 0.0 },
          risk: 'low',
          causes: [],
        },
        {
          index: 8,
          mile: 200,
          coord: [-106.21, 41.59],
          eta: '2026-12-05T18:20:00Z',
          forecast_time: '2026-12-05T18:00:00Z',
          weather: { wind_mph: 20.0, gust_mph: 31.0, rain_in_hr: 0.3, snow_in_hr: 0.0 },
          risk: 'high',
          causes: ['rain'],
        },
      ],
    },
  ],
  warnings: [],
  heatmap_id: 'b3f1c2e0-6c1d-4a59-9f2e-1e8d1a0c7a11',
}

describe('planResponseSchema', () => {
  it('accepts the contract example', () => {
    expect(planResponseSchema.safeParse(contractExample).success).toBe(true)
  })

  it('rejects a risk level the contract does not define', () => {
    const bad = structuredClone(contractExample)
    const checkpoint = bad.routes[0]?.checkpoints[0]
    if (!checkpoint) throw new Error('fixture missing checkpoint')
    checkpoint.risk = 'extreme'
    expect(planResponseSchema.safeParse(bad).success).toBe(false)
  })

  it('rejects response times that are not UTC', () => {
    const bad = {
      ...contractExample,
      query: { ...contractExample.query, departure: '2026-12-05T08:00:00-07:00' },
    }
    expect(planResponseSchema.safeParse(bad).success).toBe(false)
  })

  it('accepts a null average risk, for a route whose checkpoints are all unknown', () => {
    const [route] = contractExample.routes
    if (!route) throw new Error('fixture missing route')
    const allUnknown = {
      ...contractExample,
      routes: [
        { ...route, summary: { ...route.summary, avg_risk: null, worst_checkpoint_index: null } },
      ],
    }
    expect(planResponseSchema.safeParse(allUnknown).success).toBe(true)
  })

  it('rejects a spacing other than 10, 25 or 50', () => {
    const bad = { ...contractExample, query: { ...contractExample.query, spacing_mi: 30 } }
    expect(planResponseSchema.safeParse(bad).success).toBe(false)
  })
})

describe('checkpointSchema', () => {
  const unknownCheckpoint = {
    index: 14,
    mile: 350,
    coord: [-110.25, 39.08],
    eta: '2026-12-05T20:15:00Z',
    forecast_time: null,
    weather: null,
    risk: 'unknown',
    causes: [],
  }
  const weather = { wind_mph: 10, gust_mph: 15, rain_in_hr: 0, snow_in_hr: 0 }

  it('accepts a missing forecast with both weather and forecast_time null', () => {
    expect(checkpointSchema.safeParse(unknownCheckpoint).success).toBe(true)
  })

  it('rejects a forecast_time without weather', () => {
    const bad = { ...unknownCheckpoint, forecast_time: '2026-12-05T20:00:00Z' }
    expect(checkpointSchema.safeParse(bad).success).toBe(false)
  })

  it('rejects weather without a forecast_time', () => {
    const bad = { ...unknownCheckpoint, weather, risk: 'low' }
    expect(checkpointSchema.safeParse(bad).success).toBe(false)
  })

  it('accepts a scored checkpoint whose gust value alone is missing', () => {
    const scored = {
      ...unknownCheckpoint,
      forecast_time: '2026-12-05T20:00:00Z',
      weather: { ...weather, wind_mph: 28.0, gust_mph: null },
      risk: 'moderate',
      causes: ['wind'],
    }
    const parsed = checkpointSchema.safeParse(scored)
    expect(parsed.success).toBe(true)
    expect(parsed.data?.weather?.gust_mph).toBeNull()
  })

  it('still requires sustained wind, rain and snow', () => {
    const bad = {
      ...unknownCheckpoint,
      forecast_time: '2026-12-05T20:00:00Z',
      weather: { ...weather, wind_mph: null },
      risk: 'low',
    }
    expect(checkpointSchema.safeParse(bad).success).toBe(false)
  })
})

describe('mock plan response', () => {
  // A real response saved from the local backend (Denver, CO to Salt Lake City, UT), so the
  // checks below hold for any valid plan, not for hand-picked values.
  const plan = planResponseSchema.parse(mockPlan)

  it('is a real backend response that passes the contract schema', () => {
    const result = planResponseSchema.safeParse(mockPlan)
    expect(result.error?.issues).toBeUndefined()
    expect(result.success).toBe(true)
  })

  it('contains no API keys or credentials', () => {
    expect(JSON.stringify(mockPlan)).not.toMatch(/api[_-]?key|apikey|token|secret|password/i)
  })

  it('ranks every complete route above every incomplete one (PRD RC-6)', () => {
    const completeness = plan.routes.map((r) => r.summary.incomplete)
    expect(completeness).toEqual([...completeness].sort((x, y) => Number(x) - Number(y)))
  })

  it('recommends the top-ranked route', () => {
    expect(plan.recommendation.route_id).toBe(plan.routes[0]?.id)
  })

  it('letters routes A, B, C… in rank order', () => {
    expect(plan.routes.map((r) => [r.id, r.rank])).toEqual(
      plan.routes.map((_, i) => ['ABC'.charAt(i), i + 1]),
    )
  })

  it('includes origin and destination checkpoints on every route', () => {
    for (const route of plan.routes) {
      expect(route.checkpoints[0]?.mile).toBe(0)
      expect(route.checkpoints.at(-1)?.mile).toBe(route.distance_mi)
    }
  })

  it('marks missing forecasts as unknown, never low', () => {
    for (const c of plan.routes.flatMap((r) => r.checkpoints)) {
      expect(c.weather === null).toBe(c.risk === 'unknown')
    }
  })

  it('flags routes with unknown checkpoints as incomplete', () => {
    for (const route of plan.routes) {
      expect(route.summary.incomplete).toBe(route.checkpoints.some((c) => c.risk === 'unknown'))
    }
  })

  it('points worst_checkpoint_index at a real checkpoint', () => {
    for (const route of plan.routes) {
      const indexes = route.checkpoints.map((c) => c.index)
      expect(indexes).toContain(route.summary.worst_checkpoint_index)
    }
  })
})

describe('planRequestSchema', () => {
  const request = {
    origin: 'Denver, CO',
    destination: 'Salt Lake City, UT',
    departure: '2026-12-05T08:00:00-07:00',
    load_lb: 42000,
    spacing_mi: 25,
  }

  it('accepts the contract example', () => {
    expect(planRequestSchema.safeParse(request).success).toBe(true)
  })

  it('requires an offset on departure', () => {
    expect(
      planRequestSchema.safeParse({ ...request, departure: '2026-12-05T08:00:00' }).success,
    ).toBe(false)
  })

  it('caps load at 120,000 lb', () => {
    expect(planRequestSchema.safeParse({ ...request, load_lb: 120000 }).success).toBe(true)
    expect(planRequestSchema.safeParse({ ...request, load_lb: 120001 }).success).toBe(false)
  })
})

describe('heatmapResponseSchema', () => {
  const heatmap = {
    start: '2026-12-05T15:00:00Z',
    hours: 49,
    cell_deg: 0.25,
    cells: [{ coord: [-105.0, 39.75], risk: Array.from({ length: 49 }, (_, h) => (h % 6) - 1) }],
  }

  it('accepts 49 hourly scores from -1 to 4', () => {
    expect(heatmapResponseSchema.safeParse(heatmap).success).toBe(true)
  })

  it('rejects a cell without exactly 49 hours', () => {
    const bad = { ...heatmap, cells: [{ coord: [-105.0, 39.75], risk: [0, 1] }] }
    expect(heatmapResponseSchema.safeParse(bad).success).toBe(false)
  })

  it.each([5, -2, 1.5])('rejects a score of %s', (score) => {
    const risk = Array.from({ length: 49 }, (_, h) => (h === 10 ? score : 0))
    const bad = { ...heatmap, cells: [{ coord: [-105.0, 39.75], risk }] }
    expect(heatmapResponseSchema.safeParse(bad).success).toBe(false)
  })

  it('rejects a cell size that is not positive', () => {
    expect(heatmapResponseSchema.safeParse({ ...heatmap, cell_deg: 0 }).success).toBe(false)
  })
})

describe('errorResponseSchema', () => {
  const parses = (error: unknown) => errorResponseSchema.safeParse({ error }).success

  it('requires geocode_failed to name the failing place', () => {
    expect(
      parses({
        code: 'geocode_failed',
        message: 'Not found.',
        fields: { destination: 'Place not found.' },
      }),
    ).toBe(true)
    expect(
      parses({
        code: 'geocode_failed',
        message: 'Not found.',
        fields: { origin: 'x', destination: 'y' },
      }),
    ).toBe(true)
    expect(parses({ code: 'geocode_failed', message: 'Not found.' })).toBe(false)
    expect(parses({ code: 'geocode_failed', message: 'Not found.', fields: {} })).toBe(false)
    expect(
      parses({ code: 'geocode_failed', message: 'Not found.', fields: { load_lb: 'x' } }),
    ).toBe(false)
  })

  it('requires fields on validation_error and allows none on other errors', () => {
    expect(parses({ code: 'validation_error', message: 'Some fields are invalid.' })).toBe(false)
    expect(parses({ code: 'upstream_error', message: 'Routing timed out.' })).toBe(true)
  })

  it('accepts the contract example', () => {
    const body = {
      error: {
        code: 'validation_error',
        message: 'Some fields are invalid.',
        fields: { load_lb: 'Must be greater than 0.' },
      },
    }
    expect(errorResponseSchema.safeParse(body).success).toBe(true)
  })
})

describe('placeSuggestionsResponseSchema', () => {
  it('accepts the contract example', () => {
    const body = { suggestions: [{ label: 'Chicago, IL, United States' }] }
    expect(placeSuggestionsResponseSchema.parse(body)).toEqual(body)
  })

  it('accepts an empty list', () => {
    expect(placeSuggestionsResponseSchema.safeParse({ suggestions: [] }).success).toBe(true)
  })

  it('rejects more than five suggestions and empty labels', () => {
    const six = { suggestions: Array.from({ length: 6 }, (_, i) => ({ label: `Place ${i}` })) }
    expect(placeSuggestionsResponseSchema.safeParse(six).success).toBe(false)
    expect(placeSuggestionsResponseSchema.safeParse({ suggestions: [{ label: '' }] }).success).toBe(
      false,
    )
  })
})
