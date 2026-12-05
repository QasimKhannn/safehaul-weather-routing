import Alert from '@mui/material/Alert'
import Button from '@mui/material/Button'
import Skeleton from '@mui/material/Skeleton'
import Stack from '@mui/material/Stack'
import Typography from '@mui/material/Typography'
import type { PlanResponse } from '../../api/schemas'
import { Recommendation } from './Recommendation'
import { RiskLegend } from './RiskLegend'
import { RouteCard } from './RouteCard'
import { TripTimeline } from './TripTimeline'
import type { RouteSelection } from './useRouteSelection'

interface ResultsPanelProps {
  plan: PlanResponse | null
  loading: boolean
  /** A request error to show here; errors that belong to a field are shown on the form. */
  errorMessage: string | null
  onRetry: () => void
  selection: RouteSelection
  onSelectRoute: (routeId: string) => void
  onShowCheckpoint: (routeId: string, index: number) => void
}

function LoadingResults() {
  return (
    <Stack spacing={1.5} aria-hidden="true">
      <Skeleton variant="rounded" height={72} />
      <Skeleton variant="text" width="80%" />
      {[0, 1, 2].map((i) => (
        <Skeleton key={i} variant="rounded" height={190} />
      ))}
    </Stack>
  )
}

export function ResultsPanel({
  plan,
  loading,
  errorMessage,
  onRetry,
  selection,
  onSelectRoute,
  onShowCheckpoint,
}: ResultsPanelProps) {
  const selectedRoute = plan?.routes.find((r) => r.id === selection.routeId) ?? null

  return (
    <Stack spacing={2} component="section" aria-label="Route results" aria-busy={loading}>
      {errorMessage && (
        <Alert
          severity="error"
          role="alert"
          action={
            <Button color="inherit" size="small" onClick={onRetry} sx={{ whiteSpace: 'nowrap' }}>
              Try again
            </Button>
          }
        >
          {errorMessage}
        </Alert>
      )}

      {loading && !plan && <LoadingResults />}

      {!loading && !plan && !errorMessage && (
        <Typography color="text.secondary">
          Enter a trip to compare up to three routes by the weather your truck will meet at each
          checkpoint, at the time it gets there.
        </Typography>
      )}

      {plan && (
        <Stack spacing={2} sx={{ opacity: loading ? 0.5 : 1, transition: 'opacity 150ms' }}>
          <Recommendation plan={plan} />
          {plan.routes.length === 0 ? (
            <Typography color="text.secondary">No routes came back for this trip.</Typography>
          ) : (
            <Stack spacing={1.5} component="section" aria-label="Route comparison">
              <Typography variant="h2">Compare routes</Typography>
              {plan.routes.map((route) => (
                <RouteCard
                  key={route.id}
                  route={route}
                  recommended={route.id === plan.recommendation.route_id}
                  selected={route.id === selection.routeId}
                  onSelect={() => {
                    onSelectRoute(route.id)
                  }}
                  onShowCheckpoint={(index) => {
                    onShowCheckpoint(route.id, index)
                  }}
                />
              ))}
              <RiskLegend />
            </Stack>
          )}
          {selectedRoute && (
            <TripTimeline
              key={selectedRoute.id}
              route={selectedRoute}
              selectedIndex={selection.checkpointIndex}
              onSelect={(index) => {
                onShowCheckpoint(selectedRoute.id, index)
              }}
            />
          )}
        </Stack>
      )}
    </Stack>
  )
}
