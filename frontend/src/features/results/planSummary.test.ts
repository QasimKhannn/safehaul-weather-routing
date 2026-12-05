import { describe, expect, it } from 'vitest'
import { summaryLine } from './planSummary'

describe('summaryLine', () => {
  it('puts the recommended route in front of the server reason', () => {
    const line = summaryLine({
      route_id: 'A',
      do_not_travel: false,
      reason: 'Fewest Severe miles.',
    })
    expect(line).toBe('Take Route A: Fewest Severe miles.')
  })

  it('says not to travel when every route has No Travel conditions', () => {
    const line = summaryLine({
      route_id: null,
      do_not_travel: true,
      reason: 'Every route has No Travel conditions.',
    })
    expect(line).toBe('Do not travel at this time: Every route has No Travel conditions.')
  })

  it('shows the reason alone when there is no route to name', () => {
    const line = summaryLine({ route_id: null, do_not_travel: false, reason: 'No routes found.' })
    expect(line).toBe('No routes found.')
  })
})
