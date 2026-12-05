import Box from '@mui/material/Box'
import Collapse from '@mui/material/Collapse'
import Divider from '@mui/material/Divider'
import Stack from '@mui/material/Stack'
import Typography from '@mui/material/Typography'
import useMediaQuery from '@mui/material/useMediaQuery'
import { useTheme } from '@mui/material/styles'
import { useRef, useState } from 'react'
import type { PlanResponse } from '../api/schemas'
import { MapView } from '../features/map/MapView'
import { ResultsPanel } from '../features/results/ResultsPanel'
import { useRouteSelection } from '../features/results/useRouteSelection'
import { placeRequestError } from '../features/trip-form/requestErrors'
import { TripForm } from '../features/trip-form/TripForm'
import { TripSummary } from '../features/trip-form/TripSummary'
import { usePlanTrip } from '../features/trip-form/usePlanTrip'
import { ServerWakeNotice } from './ServerWakeNotice'

const PANEL_WIDTH = 440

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

  // Editing applies to the plan on screen; a new plan arriving closes the form again.
  const [editingPlan, setEditingPlan] = useState<PlanResponse | null>(null)
  const editing = plan !== null && editingPlan === plan
  const hasFieldErrors = Object.values(fieldErrors).some(Boolean)
  const showForm = plan === null || editing || hasFieldErrors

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
          heatmapId={plan?.heatmap_id ?? null}
          onHeatmapExpired={() => {
            if (state.status !== 'idle') void submit(state.request)
          }}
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
            {plan === null && (
              <Typography variant="body2" color="text.secondary">
                Pick the safest route for your departure time and load.
              </Typography>
            )}
          </Box>
          <ServerWakeNotice serverAnswered={plan !== null} />
          {plan && (
            <TripSummary
              query={plan.query}
              editing={showForm}
              onToggleEdit={() => {
                setEditingPlan(editing ? null : plan)
              }}
            />
          )}
          {/* Collapsed, not unmounted, so the form keeps its values between edits. */}
          <Collapse
            in={showForm}
            id="trip-form"
            // No stack gap above an empty, closed form.
            sx={showForm ? undefined : { mt: '0 !important' }}
          >
            <TripForm
              onSubmit={(request) => void submit(request)}
              loading={loading}
              serverFieldErrors={fieldErrors}
              hasResults={plan !== null}
            />
          </Collapse>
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
