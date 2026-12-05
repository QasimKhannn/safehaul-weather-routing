import { useCallback, useEffect, useState } from 'react'
import { ApiError, getHeatmap } from '../../api/client'
import type { HeatmapResponse } from '../../api/schemas'

export type HeatmapState =
  | { status: 'loading' }
  | { status: 'success'; data: HeatmapResponse }
  | { status: 'error'; error: ApiError }

/**
 * Fetches a plan's heatmap once (HM-4). Every hour arrives in this one response, so the slider
 * never fetches; only a new search (a new id) or an explicit retry does.
 */
export function useHeatmap(heatmapId: string) {
  const [state, setState] = useState<HeatmapState>({ status: 'loading' })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    getHeatmap(heatmapId, controller.signal).then(
      (data) => {
        setState({ status: 'success', data })
      },
      (error: unknown) => {
        if (controller.signal.aborted) return
        if (!(error instanceof ApiError)) console.error(error)
        setState({
          status: 'error',
          error:
            error instanceof ApiError
              ? error
              : new ApiError('internal_error', 'Something went wrong while loading the heatmap.'),
        })
      },
    )
    return () => {
      controller.abort()
    }
  }, [heatmapId, attempt])

  const retry = useCallback(() => {
    setState({ status: 'loading' })
    setAttempt((n) => n + 1)
  }, [])

  return { state, retry }
}
