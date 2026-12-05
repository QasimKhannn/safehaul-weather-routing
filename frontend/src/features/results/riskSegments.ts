import type { RiskLevel, Route } from '../../api/schemas'

export interface RiskSegment {
  risk: RiskLevel
  startMi: number
  endMi: number
}

/**
 * Stretches of road by risk level, using the contract's halfway rule (PRD RC-1): each
 * checkpoint covers the road halfway to its neighbours. Adjacent stretches at the same
 * level are merged.
 */
export function riskSegments(route: Route): RiskSegment[] {
  const { checkpoints } = route
  const segments: RiskSegment[] = []
  checkpoints.forEach((checkpoint, i) => {
    const prev = checkpoints[i - 1]
    const next = checkpoints[i + 1]
    const startMi = prev ? (prev.mile + checkpoint.mile) / 2 : checkpoint.mile
    const endMi = next ? (checkpoint.mile + next.mile) / 2 : checkpoint.mile
    if (endMi <= startMi) return
    const last = segments.at(-1)
    if (last?.risk === checkpoint.risk) last.endMi = endMi
    else segments.push({ risk: checkpoint.risk, startMi, endMi })
  })
  return segments
}
