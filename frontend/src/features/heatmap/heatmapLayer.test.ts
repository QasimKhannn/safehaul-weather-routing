import { describe, expect, it } from 'vitest'
import { heatmapResponseSchema } from '../../api/schemas'
import { RISK_STYLES } from '../../shared/risk'
import { heatmapFillColor, heatmapGeoJson, hourLabel } from './heatmapLayer'

const hours = (fill: (hour: number) => number) => Array.from({ length: 49 }, (_, h) => fill(h))

const heatmap = heatmapResponseSchema.parse({
  start: '2026-12-05T15:00:00Z',
  hours: 49,
  cell_deg: 0.25,
  cells: [
    { coord: [-105.0, 39.75], risk: hours((h) => h % 5) },
    { coord: [-180.0, 52.0], risk: hours(() => -1) },
  ],
})

describe('heatmapGeoJson', () => {
  const collection = heatmapGeoJson(heatmap)

  it('draws each cell as a closed square of side cell_deg around its centre', () => {
    expect(collection.features[0]?.geometry.coordinates).toEqual([
      [
        [-105.125, 39.625],
        [-104.875, 39.625],
        [-104.875, 39.875],
        [-105.125, 39.875],
        [-105.125, 39.625],
      ],
    ])
  })

  it('carries all 49 hours as flat properties h0..h48', () => {
    const properties = collection.features[0]?.properties ?? {}
    expect(Object.keys(properties)).toEqual(hours((h) => h).map((h) => `h${h}`))
    expect(properties.h0).toBe(0)
    expect(properties.h7).toBe(2)
    expect(properties.h48).toBe(3)
  })

  it('keeps unknown hours as -1 and a cell on the antimeridian intact', () => {
    const cell = collection.features[1]
    expect(cell?.properties.h0).toBe(-1)
    expect(cell?.geometry.coordinates[0]?.[0]).toEqual([-180.125, 51.875])
    expect(cell?.geometry.coordinates[0]?.[1]).toEqual([-179.875, 51.875])
  })
})

describe('heatmapFillColor', () => {
  it('reads the chosen hour and uses the checkpoint colours from shared/risk', () => {
    expect(heatmapFillColor(5)).toEqual([
      'match',
      ['get', 'h5'],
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
      'rgba(0, 0, 0, 0)',
    ])
  })

  it('changes only the hour it reads', () => {
    const [, hour0, ...rest0] = heatmapFillColor(0)
    const [, hour48, ...rest48] = heatmapFillColor(48)
    expect(hour0).toEqual(['get', 'h0'])
    expect(hour48).toEqual(['get', 'h48'])
    expect(rest0).toEqual(rest48)
  })
})

describe('hourLabel', () => {
  // Tests run in America/Denver (vite.config.ts): 15:00 UTC is 8:00 AM MST.
  it('shows the offset and the local clock time', () => {
    expect(hourLabel(heatmap.start, 0)).toBe('+0 h · Sat 8:00 AM')
    expect(hourLabel(heatmap.start, 5)).toBe('+5 h · Sat 1:00 PM')
  })

  it('moves to the next days across the 48 hours', () => {
    expect(hourLabel(heatmap.start, 17)).toBe('+17 h · Sun 1:00 AM')
    expect(hourLabel(heatmap.start, 48)).toBe('+48 h · Mon 8:00 AM')
  })
})
