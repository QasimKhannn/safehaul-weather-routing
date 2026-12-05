import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import Divider from '@mui/material/Divider'
import Stack from '@mui/material/Stack'
import Typography from '@mui/material/Typography'
import useMediaQuery from '@mui/material/useMediaQuery'
import { useTheme } from '@mui/material/styles'
import { useRef } from 'react'
import { MapView } from '../features/map/MapView'
import { ResultsPanel } from '../features/results/ResultsPanel'
import { useRouteSelection } from '../features/results/useRouteSelection'
import { placeRequestError } from '../features/trip-form/requestErrors'
import { TripForm } from '../features/trip-form/TripForm'
import { usePlanTrip } from '../features/trip-form/usePlanTrip'
import { useServerWake } from './useServerWake'

const PANEL_WIDTH = 440

function ServerWakeNotice() {
  const wake = useServerWake()
  if (wake === 'waking') {
    return (
      <Alert severity="info">Waking the server. The first search can take up to a minute.</Alert>
    )
  }
  if (wake === 'unreachable') {
    return (
      <Alert severity="warning">
        Can’t reach the server right now. You can still try a search.
      </Alert>
    )
  }
  return null
}

export function App() {
  const theme = useTheme()
  const isNarrow = useMediaQuery(theme.breakpoints.down('md'))
  const mapRegionRef = useRef<HTMLDivElement>(null)
  const { state, submit, retry } = usePlanTrip()

  const plan =
    state.status === 'success'
      ? state.data
      : state.status === 'loading' || state.status === 'error'
        ? state.previous
        : null
  const loading = state.status === 'loading'
  const error = state.status === 'error' ? state.error : null
  const { fieldErrors, panelMessage } = placeRequestError(error)

  const { selection, selectRoute, selectCheckpoint, showCheckpoint } = useRouteSelection(plan)
  const selectedRoute = plan?.routes.find((r) => r.id === selection.routeId) ?? null
  const selectedCheckpoint =
    selectedRoute?.checkpoints.find((c) => c.index === selection.checkpointIndex) ?? null

  const showCheckpointOnMap = (routeId: string, index: number) => {
    showCheckpoint(routeId, index)
    if (isNarrow) mapRegionRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }

  return (
    <Box
      sx={{
        display: 'flex',
        flexDirection: { xs: 'column', md: 'row-reverse' },
        height: { md: '100dvh' },
        minHeight: '100dvh',
        bgcolor: 'background.default',
      }}
    >
      {/* Mobile order: form, map, results. Desktop: scrolling panel on the left, map on the right. */}
      <Box
        ref={mapRegionRef}
        sx={{
          order: { xs: 1, md: 0 },
          flex: { md: 1 },
          height: { xs: '50dvh', md: 'auto' },
          minHeight: { xs: 300, md: 0 },
          position: 'relative',
        }}
      >
        <MapView
          routes={plan?.routes ?? []}
          selectedRouteId={selection.routeId}
          recommendedRouteId={plan?.recommendation.route_id ?? null}
          selectedCheckpoint={selectedCheckpoint}
          onSelectRoute={selectRoute}
          onSelectCheckpoint={selectCheckpoint}
          loading={loading}
          compact={isNarrow}
        />
      </Box>

      <Box
        component="main"
        sx={{
          // On mobile the panel's two sections become siblings of the map so it can sit between them.
          display: { xs: 'contents', md: 'block' },
          width: { md: PANEL_WIDTH },
          flexShrink: 0,
          overflowY: { md: 'auto' },
          borderRight: { md: 1 },
          borderColor: { md: 'divider' },
        }}
      >
        <Stack spacing={2.5} sx={{ order: { xs: 0 }, p: { xs: 2, sm: 3 }, pb: { xs: 2.5, md: 0 } }}>
          <Box component="header">
            <Typography variant="h1">SafeHaul</Typography>
            <Typography variant="body2" color="text.secondary">
              Pick the safest route for your departure time and load.
            </Typography>
          </Box>
          <ServerWakeNotice />
          <TripForm
            onSubmit={(request) => void submit(request)}
            loading={loading}
            serverFieldErrors={fieldErrors}
            hasResults={plan !== null}
          />
          <Divider sx={{ display: { xs: 'none', md: 'block' } }} />
        </Stack>
        <Box sx={{ order: { xs: 2 }, p: { xs: 2, sm: 3 } }}>
          <ResultsPanel
            plan={plan}
            loading={loading}
            errorMessage={panelMessage}
            onRetry={retry}
            selection={selection}
            onSelectRoute={selectRoute}
            onShowCheckpoint={showCheckpointOnMap}
          />
        </Box>
      </Box>
    </Box>
  )
}
