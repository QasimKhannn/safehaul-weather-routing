import Alert from '@mui/material/Alert'
import { useServerWake } from './useServerWake'

interface ServerWakeNoticeProps {
  /** A plan came back, so the server is clearly up whatever the health check said. */
  serverAnswered: boolean
}

/** Plan §3 cold start: a non-blocking note while the hosted backend wakes up. */
export function ServerWakeNotice({ serverAnswered }: ServerWakeNoticeProps) {
  const wake = useServerWake()
  if (serverAnswered) return null
  if (wake === 'waking') {
    return (
      <Alert severity="info" role="status">
        Waking server… The first search can take up to a minute.
      </Alert>
    )
  }
  if (wake === 'unreachable') {
    return (
      <Alert severity="warning" role="status">
        Can’t reach the server right now. You can still try a search.
      </Alert>
    )
  }
  return null
}
