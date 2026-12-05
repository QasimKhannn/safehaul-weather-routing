import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import FormControlLabel from '@mui/material/FormControlLabel'
import LinearProgress from '@mui/material/LinearProgress'
import Paper from '@mui/material/Paper'
import Slider from '@mui/material/Slider'
import Stack from '@mui/material/Stack'
import Switch from '@mui/material/Switch'
import Typography from '@mui/material/Typography'
import type { Map as MapLibreMap } from 'maplibre-gl'
import { type RefObject, useState } from 'react'
import { LAST_HOUR, hourLabel } from './heatmapLayer'
import { useHeatmap } from './useHeatmap'
import { useHeatmapLayer } from './useHeatmapLayer'

const SLIDER_MARKS = [0, 12, 24, 36, 48].map((hour) => ({ value: hour, label: `+${hour} h` }))

interface HeatmapOverlayProps {
  mapRef: RefObject<MapLibreMap | null>
  mapReady: boolean
  /** Mount with `key={heatmapId}`, so a new search starts again from hour 0. */
  heatmapId: string
  /** The heatmap expired on the server: run the last search again to get a new one. */
  onExpired: () => void
}

/** HM-1..4: the corridor weather heatmap, its 0–48 h slider, and its loading and error states. */
export function HeatmapOverlay({ mapRef, mapReady, heatmapId, onExpired }: HeatmapOverlayProps) {
  const { state, retry } = useHeatmap(heatmapId)
  const [visible, setVisible] = useState(true)
  const [hour, setHour] = useState(0)
  const heatmap = state.status === 'success' ? state.data : null
  const showHour = useHeatmapLayer(mapRef, mapReady, heatmap, visible)

  return (
    <Paper
      component="section"
      aria-label="Weather heatmap"
      sx={(theme) => ({
        position: 'absolute',
        top: { xs: theme.spacing(1), sm: theme.spacing(2) },
        left: { xs: theme.spacing(1), sm: theme.spacing(2) },
        // Clear of the zoom controls on the right.
        width: `min(${theme.spacing(42)}, calc(100% - ${theme.spacing(8)}))`,
        px: 2,
        py: 1,
        boxShadow: 2,
        zIndex: 1,
      })}
    >
      <FormControlLabel
        control={
          <Switch
            size="small"
            checked={visible}
            onChange={(_, checked) => {
              setVisible(checked)
            }}
          />
        }
        label={<Typography variant="subtitle2">Weather heatmap</Typography>}
      />
      {state.status === 'loading' && (
        <Box sx={{ py: 1 }}>
          <Typography variant="body2" color="text.secondary" gutterBottom>
            Loading 48 hours of corridor weather…
          </Typography>
          <LinearProgress aria-label="Loading heatmap" />
        </Box>
      )}
      {state.status === 'error' && state.error.code === 'heatmap_not_found' && (
        <Alert
          severity="info"
          sx={{ my: 1 }}
          action={
            <Button color="inherit" size="small" onClick={onExpired}>
              Search again
            </Button>
          }
        >
          Heatmap expired
        </Alert>
      )}
      {state.status === 'error' && state.error.code !== 'heatmap_not_found' && (
        <Alert
          severity="warning"
          sx={{ my: 1 }}
          action={
            <Button color="inherit" size="small" onClick={retry}>
              Try again
            </Button>
          }
        >
          {state.error.message}
        </Alert>
      )}
      {heatmap && visible && (
        <Stack spacing={0.5} sx={{ pb: 0.5 }}>
          <Typography id="heatmap-hour-label" variant="body2" aria-live="off">
            Forecast at <strong>{hourLabel(heatmap.start, hour)}</strong>
          </Typography>
          <Box sx={{ px: 1.5 }}>
            <Slider
              aria-labelledby="heatmap-hour-label"
              min={0}
              max={LAST_HOUR}
              step={1}
              marks={SLIDER_MARKS}
              value={hour}
              getAriaValueText={(value) => hourLabel(heatmap.start, value)}
              onChange={(_, value) => {
                setHour(value)
                showHour(value)
              }}
              size="small"
            />
          </Box>
          <Stack direction="row" spacing={0.75} sx={{ alignItems: 'center' }}>
            <Box
              aria-hidden="true"
              sx={(theme) => ({
                width: 14,
                height: 14,
                border: `1px dashed ${theme.palette.text.secondary}`,
              })}
            />
            <Typography variant="caption" color="text.secondary">
              No data (clear cells). Colours match the checkpoint legend.
            </Typography>
          </Stack>
        </Stack>
      )}
    </Paper>
  )
}
