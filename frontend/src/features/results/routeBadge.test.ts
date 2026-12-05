import { describe, expect, it } from 'vitest'
import type { Checkpoint, RiskLevel, Route } from '../../api/schemas'
import { routeBadge } from './routeBadge'

function routeWith(points: [number, RiskLevel][], summary: Partial<Route['summary']> = {}): Route {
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
  return {
    id: 'A',
    rank: 1,
    distance_mi: points.at(-1)?.[0] ?? 0,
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
      ...summary,
    },
    checkpoints,
  }
}

describe('routeBadge', () => {
  it('says All Low when every stretch is Low', () => {
    const route = routeWith([
      [0, 'low'],
      [50, 'low'],
      [100, 'low'],
    ])
    expect(routeBadge(route)).toEqual({ risk: 'low', text: 'All Low' })
  })

  it('names the worst level by its server miles, No Travel before Severe', () => {
    const route = routeWith(
      [
        [0, 'low'],
        [50, 'severe'],
        [100, 'no_travel'],
      ],
      { severe_mi: 50, no_travel_mi: 25 },
    )
    expect(routeBadge(route)).toEqual({ risk: 'no_travel', text: '25 mi No Travel' })
  })

  it('counts Moderate miles from the checkpoints when nothing worse is on the route', () => {
    const route = routeWith([
      [0, 'low'],
      [50, 'moderate'],
      [100, 'low'],
    ])
    expect(routeBadge(route)).toEqual({ risk: 'moderate', text: '50 mi Moderate' })
  })

  it('never calls a route with missing forecasts All Low', () => {
    const route = routeWith(
      [
        [0, 'low'],
        [50, 'unknown'],
        [100, 'low'],
      ],
      { incomplete: true },
    )
    expect(routeBadge(route)).toEqual({ risk: 'unknown', text: '50 mi no data' })
  })
})
