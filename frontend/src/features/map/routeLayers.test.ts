import { describe, expect, it } from 'vitest'
import { planResponseSchema } from '../../api/schemas'
import mockPlan from '../../mocks/plan-response.json'
import { RISK_STYLES } from '../../shared/risk'
import { boundsOfRoutes, checkpointsGeoJson, routeLinesGeoJson } from './routeLayers'

const { routes } = planResponseSchema.parse(mockPlan)

describe('routeLinesGeoJson', () => {
  it('draws every route and flags only the selected one', () => {
    const lines = routeLinesGeoJson(routes, 'B', 'A')
    expect(lines.features.map((f) => [f.properties.routeId, f.properties.selected])).toEqual([
      ['A', false],
      ['B', true],
      ['C', false],
    ])
  })

  it('keeps the recommended route flagged when another route is selected (UI-1)', () => {
    const lines = routeLinesGeoJson(routes, 'C', 'A')
    expect(lines.features.map((f) => [f.properties.routeId, f.properties.recommended])).toEqual([
      ['A', true],
      ['B', false],
      ['C', false],
    ])
  })
})

describe('checkpointsGeoJson', () => {
  it('shows only the selected route’s checkpoints, coloured from shared/risk', () => {
    const routeC = routes.find((r) => r.id === 'C')
    const points = checkpointsGeoJson(routes, 'C', 6)
    expect(points.features).toHaveLength(routeC?.checkpoints.length ?? -1)
    for (const feature of points.features) {
      expect(feature.properties.routeId).toBe('C')
      expect(feature.properties.color).toBe(RISK_STYLES[feature.properties.risk].color)
    }
    expect(
      points.features.filter((f) => f.properties.selected).map((f) => f.properties.index),
    ).toEqual([6])
  })

  it('is empty when no route is selected', () => {
    expect(checkpointsGeoJson(routes, null, null).features).toEqual([])
  })
})

describe('boundsOfRoutes', () => {
  it('encloses every route vertex', () => {
    const bounds = boundsOfRoutes(routes)
    expect(bounds).not.toBeNull()
    if (!bounds) return
    const [[minLon, minLat], [maxLon, maxLat]] = bounds
    for (const [lon, lat] of routes.flatMap((r) => r.geometry)) {
      expect(lon).toBeGreaterThanOrEqual(minLon)
      expect(lon).toBeLessThanOrEqual(maxLon)
      expect(lat).toBeGreaterThanOrEqual(minLat)
      expect(lat).toBeLessThanOrEqual(maxLat)
    }
  })

  it('returns null without routes', () => {
    expect(boundsOfRoutes([])).toBeNull()
  })
})
