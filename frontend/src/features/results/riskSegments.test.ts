import { describe, expect, it } from 'vitest'
import type { Checkpoint, RiskLevel, Route } from '../../api/schemas'
import { riskSegments } from './riskSegments'

function routeWith(points: [number, RiskLevel][]): Route {
  const checkpoints: Checkpoint[] = points.map(([mile, risk], index) => ({
    index,
    mile,
    coord: [-105, 40],
    eta: '2026-12-05T15:00:00Z',
    forecast_time: '2026-12-05T15:00:00Z',
    weather: risk === 'unknown' ? null : { wind_mph: 0, gust_mph: 0, rain_in_hr: 0, snow_in_hr: 0 },
    risk,
    causes: [],
  }))
  const last = points.at(-1)?.[0] ?? 0
  return {
    id: 'A',
    rank: 1,
    distance_mi: last,
    duration_s: 3600,
    arrival: '2026-12-05T16:00:00Z',
    geometry: [
      [-105, 40],
      [-106, 41],
    ],
    summary: {
      no_travel_mi: 0,
      severe_mi: 0,
      high_mi: 0,
      avg_risk: 0,
      incomplete: false,
      worst_checkpoint_index: 0,
    },
    checkpoints,
  }
}

describe('riskSegments', () => {
  it('gives each checkpoint the road halfway to its neighbours (200 mi at 50 mi spacing)', () => {
    const route = routeWith([
      [0, 'low'],
      [50, 'low'],
      [100, 'severe'],
      [150, 'low'],
      [200, 'low'],
    ])
    expect(riskSegments(route)).toEqual([
      { risk: 'low', startMi: 0, endMi: 75 },
      { risk: 'severe', startMi: 75, endMi: 125 },
      { risk: 'low', startMi: 125, endMi: 200 },
    ])
  })

  it('handles a short final gap before the destination', () => {
    const route = routeWith([
      [0, 'moderate'],
      [25, 'high'],
      [40, 'unknown'],
    ])
    expect(riskSegments(route)).toEqual([
      { risk: 'moderate', startMi: 0, endMi: 12.5 },
      { risk: 'high', startMi: 12.5, endMi: 32.5 },
      { risk: 'unknown', startMi: 32.5, endMi: 40 },
    ])
  })

  it('covers the whole route with no gaps', () => {
    const route = routeWith([
      [0, 'low'],
      [25, 'high'],
      [50, 'low'],
      [71.3, 'no_travel'],
    ])
    const segments = riskSegments(route)
    expect(segments[0]?.startMi).toBe(0)
    expect(segments.at(-1)?.endMi).toBe(71.3)
    segments.slice(1).forEach((segment, i) => {
      expect(segment.startMi).toBe(segments[i]?.endMi)
    })
  })
})
