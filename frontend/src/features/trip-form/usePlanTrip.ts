import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, planTrip } from '../../api/client'
import type { PlanRequest, PlanResponse } from '../../api/schemas'

export type PlanState =
  | { status: 'idle' }
  | { status: 'loading'; request: PlanRequest; previous: PlanResponse | null }
  | { status: 'success'; request: PlanRequest; data: PlanResponse }
  | { status: 'error'; request: PlanRequest; error: ApiError; previous: PlanResponse | null }

function previousData(state: PlanState): PlanResponse | null {
  if (state.status === 'success') return state.data
  if (state.status === 'loading' || state.status === 'error') return state.previous
  return null
}

/** Runs POST /api/trips/plan. A new request cancels the one in flight. */
export function usePlanTrip() {
  const [state, setState] = useState<PlanState>({ status: 'idle' })
  const controllerRef = useRef<AbortController | null>(null)

  useEffect(() => () => controllerRef.current?.abort(), [])

  const submit = useCallback(async (request: PlanRequest) => {
    controllerRef.current?.abort()
    const controller = new AbortController()
    controllerRef.current = controller
    setState((prev) => ({ status: 'loading', request, previous: previousData(prev) }))
    try {
      const data = await planTrip(request, controller.signal)
      setState({ status: 'success', request, data })
    } catch (error) {
      if (controller.signal.aborted) return
      const apiError =
        error instanceof ApiError
          ? error
          : new ApiError('internal_error', 'Something went wrong while planning the trip.')
      if (!(error instanceof ApiError)) console.error(error)
      setState((prev) => ({
        status: 'error',
        request,
        error: apiError,
        previous: previousData(prev),
      }))
    }
  }, [])

  const retry = useCallback(() => {
    if (state.status === 'error') void submit(state.request)
  }, [state, submit])

  return { state, submit, retry }
}
