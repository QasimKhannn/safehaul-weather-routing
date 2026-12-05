import { useState } from 'react'
import type { PlanResponse } from '../../api/schemas'

export interface RouteSelection {
  routeId: string | null
  checkpointIndex: number | null
}

/** A new plan starts on the recommended route, or the best-ranked one when none is recommended. */
export function defaultSelection(plan: PlanResponse | null): RouteSelection {
  if (!plan) return { routeId: null, checkpointIndex: null }
  const recommended = plan.routes.find((r) => r.id === plan.recommendation.route_id)
  return { routeId: (recommended ?? plan.routes[0])?.id ?? null, checkpointIndex: null }
}

/** Which route and checkpoint are shown. Resets whenever a different plan arrives. */
export function useRouteSelection(plan: PlanResponse | null) {
  const [stored, setStored] = useState<{ plan: PlanResponse; selection: RouteSelection } | null>(
    null,
  )
  const selection = stored && stored.plan === plan ? stored.selection : defaultSelection(plan)

  const select = (next: RouteSelection) => {
    if (plan) setStored({ plan, selection: next })
  }

  return {
    selection,
    selectRoute: (routeId: string) => {
      if (routeId !== selection.routeId) select({ routeId, checkpointIndex: null })
    },
    selectCheckpoint: (checkpointIndex: number | null) => {
      select({ routeId: selection.routeId, checkpointIndex })
    },
    showCheckpoint: (routeId: string, checkpointIndex: number) => {
      select({ routeId, checkpointIndex })
    },
  }
}
