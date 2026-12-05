import { describe, expect, it } from 'vitest'
import { planResponseSchema } from '../../api/schemas'
import mockPlan from '../../mocks/plan-response.json'
import type { Checkpoint, RiskLevel } from '../../api/schemas'
import { checkpointsByEta, groupCalmStretches } from './timeline'

const [route] = planResponseSchema.parse(mockPlan).routes
if (!route) throw new Error('mock has no routes')

describe('checkpointsByEta', () => {
  it('orders checkpoints by arrival time, whatever order they come in', () => {
    const shuffled = [...route.checkpoints].reverse()
    const ordered = checkpointsByEta(shuffled)
    expect(ordered.map((c) => c.index)).toEqual(route.checkpoints.map((c) => c.index))
    const times = ordered.map((c) => Date.parse(c.eta))
    expect(times).toEqual([...times].sort((a, b) => a - b))
  })

  it('leaves the input untouched', () => {
    const input = [...route.checkpoints].reverse()
    const before = input.map((c) => c.index)
    checkpointsByEta(input)
    expect(input.map((c) => c.index)).toEqual(before)
  })
})

function checkpoints(risks: RiskLevel[]): Checkpoint[] {
  return risks.map((risk, index) => ({
    index,
    mile: index * 25,
    coord: [-90, 40],
    eta: new Date(Date.UTC(2026, 11, 6, index)).toISOString(),
    forecast_time: new Date(Date.UTC(2026, 11, 6, index)).toISOString(),
    weather: risk === 'unknown' ? null : { wind_mph: 0, gust_mph: 0, rain_in_hr: 0, snow_in_hr: 0 },
    risk,
    causes: [],
  }))
}

const shape = (risks: RiskLevel[]) =>
  groupCalmStretches(checkpoints(risks)).map((entry) =>
    entry.kind === 'calm' ? `calm:${entry.checkpoints.length}` : entry.checkpoint.risk,
  )

describe('groupCalmStretches', () => {
  it('folds an all-Low route into one calm entry', () => {
    expect(shape(['low', 'low', 'low', 'low'])).toEqual(['calm:4'])
  })

  it('keeps every non-Low checkpoint as its own entry, in order', () => {
    expect(shape(['low', 'low', 'severe', 'moderate', 'low', 'low', 'low'])).toEqual([
      'calm:2',
      'severe',
      'moderate',
      'calm:3',
    ])
  })

  it('leaves a single Low checkpoint between risky ones ungrouped', () => {
    expect(shape(['high', 'low', 'unknown'])).toEqual(['high', 'low', 'unknown'])
  })

  it('drops no checkpoint', () => {
    const input = checkpoints(['low', 'low', 'no_travel', 'low', 'low', 'high', 'low'])
    const flattened = groupCalmStretches(input).flatMap((entry) =>
      entry.kind === 'calm' ? entry.checkpoints : [entry.checkpoint],
    )
    expect(flattened.map((c) => c.index)).toEqual(input.map((c) => c.index))
  })
})
