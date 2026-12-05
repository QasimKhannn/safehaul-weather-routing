import { describe, expect, it } from 'vitest'
import { planResponseSchema } from '../../api/schemas'
import mockPlan from '../../mocks/plan-response.json'
import { checkpointsByEta } from './timeline'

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
