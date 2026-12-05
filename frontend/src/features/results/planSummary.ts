import type { PlanResponse } from '../../api/schemas'

/**
 * UI-9: the one-line summary at the top of the results. The server's reason (RC-7) is the only
 * explanation of the ranking; this line only puts the decision in front of it.
 */
export function summaryLine(recommendation: PlanResponse['recommendation']): string {
  const { do_not_travel, route_id, reason } = recommendation
  if (do_not_travel) return `Do not travel at this time: ${reason}`
  if (route_id === null) return reason
  return `Take Route ${route_id}: ${reason}`
}
