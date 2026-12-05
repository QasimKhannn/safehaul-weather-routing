import type { RiskLevel, Route } from '../../api/schemas'
import { formatMiles } from '../../shared/format'
import { RISK_STYLES } from '../../shared/risk'
import { riskSegments } from './riskSegments'

export interface RouteBadge {
  risk: RiskLevel
  text: string
}

function milesAt(route: Route, risk: RiskLevel): number {
  return riskSegments(route)
    .filter((segment) => segment.risk === risk)
    .reduce((sum, segment) => sum + (segment.endMi - segment.startMi), 0)
}

/**
 * The one line that sums up a route in the comparison list: its worst level and how many
 * miles of it. Missing data is named, never shown as "All Low".
 */
export function routeBadge(route: Route): RouteBadge {
  const { summary } = route
  const counted: [RiskLevel, number][] = [
    ['no_travel', summary.no_travel_mi],
    ['severe', summary.severe_mi],
    ['high', summary.high_mi],
    ['moderate', milesAt(route, 'moderate')],
    ['unknown', milesAt(route, 'unknown')],
  ]
  const worst = counted.find(([, miles]) => miles > 0)
  if (!worst) return { risk: 'low', text: 'All Low' }
  const [risk, miles] = worst
  const label = risk === 'unknown' ? 'no data' : RISK_STYLES[risk].label
  return { risk, text: `${formatMiles(Math.round(miles))} ${label}` }
}
