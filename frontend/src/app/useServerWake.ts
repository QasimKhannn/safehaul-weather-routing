import { useEffect, useState } from 'react'
import { checkHealth } from '../api/client'

// The hosted backend sleeps when idle. Ping it on page load and tell the driver
// if it is slow to answer, so the first search is not a mystery wait.
const SLOW_AFTER_MS = 1500

export type ServerWakeState = 'checking' | 'waking' | 'ready' | 'unreachable'

export function useServerWake(): ServerWakeState {
  const [state, setState] = useState<ServerWakeState>('checking')

  useEffect(() => {
    const controller = new AbortController()
    const slowTimer = setTimeout(() => {
      setState((current) => (current === 'checking' ? 'waking' : current))
    }, SLOW_AFTER_MS)
    checkHealth(controller.signal)
      .then(() => {
        setState('ready')
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return
        console.error('Health check failed', error)
        setState('unreachable')
      })
      .finally(() => {
        clearTimeout(slowTimer)
      })
    return () => {
      clearTimeout(slowTimer)
      controller.abort()
    }
  }, [])

  return state
}
