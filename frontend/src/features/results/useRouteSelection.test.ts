import { describe, expect, it } from 'vitest'
import { planResponseSchema } from '../../api/schemas'
import mockPlan from '../../mocks/plan-response.json'
import { defaultSelection } from './useRouteSelection'

const plan = planResponseSchema.parse(mockPlan)

describe('defaultSelection', () => {
  it('starts on the recommended route', () => {
    const recommendedB = { ...plan, recommendation: { ...plan.recommendation, route_id: 'B' } }
    expect(defaultSelection(recommendedB)).toEqual({ routeId: 'B', checkpointIndex: null })
  })

  it('falls back to the best-ranked route when travel is not advised', () => {
    const doNotTravel = {
      ...plan,
      recommendation: {
        route_id: null,
        do_not_travel: true,
        reason: 'Every route has No Travel miles.',
      },
    }
    expect(defaultSelection(doNotTravel)).toEqual({ routeId: 'A', checkpointIndex: null })
  })

  it('selects nothing before a plan exists', () => {
    expect(defaultSelection(null)).toEqual({ routeId: null, checkpointIndex: null })
  })
})
