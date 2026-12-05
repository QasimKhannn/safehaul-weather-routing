import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import ButtonBase from '@mui/material/ButtonBase'
import Paper from '@mui/material/Paper'
import Stack from '@mui/material/Stack'
import { alpha } from '@mui/material/styles'
import Typography from '@mui/material/Typography'
import { Fragment } from 'react'
import type { Checkpoint, Route } from '../../api/schemas'
import { RiskChip } from '../../shared/components/RiskChip'
import { WeatherReading } from '../../shared/components/WeatherReading'
import { formatDuration, formatMileMarker, formatMiles, formatTime } from '../../shared/format'
import { RISK_STYLES } from '../../shared/risk'
import { causeReadings } from '../../shared/weather'
import { RiskStrip } from './RiskStrip'
import { routeBadge } from './routeBadge'

interface RouteCardProps {
  route: Route
  recommended: boolean
  selected: boolean
  onSelect: () => void
  onShowCheckpoint: (index: number) => void
}

/** UI-4: where and when the route is at its worst, and why. Nothing to say for an all-Low route. */
function WorstLine({ route, onShow }: { route: Route; onShow: (index: number) => void }) {
  const index = route.summary.worst_checkpoint_index
  const worst: Checkpoint | undefined =
    index === null ? undefined : route.checkpoints.find((c) => c.index === index)
  if (!worst) {
    return (
      <Typography variant="body2" color="text.secondary">
        Worst checkpoint: none known, because no checkpoint has a forecast.
      </Typography>
    )
  }
  if (worst.risk === 'low') return null
  const readings = causeReadings(worst.causes, worst.weather)
  return (
    <Stack direction="row" spacing={1} sx={{ alignItems: 'center' }}>
      <Typography variant="body2" color="text.secondary" sx={{ flexGrow: 1, minWidth: 0 }}>
        Worst: {formatMileMarker(worst.mile)}, {formatTime(worst.eta)}
        {readings.map((reading) => (
          <Fragment key={reading.text}>
            {' · '}
            <WeatherReading {...reading} />
          </Fragment>
        ))}
      </Typography>
      <Button
        size="small"
        onClick={(e) => {
          e.stopPropagation()
          onShow(worst.index)
        }}
        aria-label={`Show worst checkpoint of Route ${route.id}, at mile ${Math.round(worst.mile)}, on the map`}
        sx={{ flexShrink: 0 }}
      >
        Show
      </Button>
    </Stack>
  )
}

/** RC-2 risk figures, shown for the selected route only to keep the list short. */
function RiskFigures({ route }: { route: Route }) {
  const { summary } = route
  const figures = [
    { label: 'No Travel', miles: summary.no_travel_mi, level: 'no_travel' },
    { label: 'Severe', miles: summary.severe_mi, level: 'severe' },
    { label: 'High', miles: summary.high_mi, level: 'high' },
  ] as const
  return (
    <Box
      component="dl"
      sx={{
        m: 0,
        display: 'grid',
        gridTemplateColumns: 'repeat(4, minmax(0, 1fr))',
        columnGap: 1.5,
      }}
    >
      {figures.map(({ label, miles, level }) => (
        <Box key={label}>
          <Typography component="dt" variant="caption" color="text.secondary">
            {label}
          </Typography>
          <Typography
            component="dd"
            variant="body2"
            sx={{
              m: 0,
              fontWeight: 600,
              color: miles > 0 ? RISK_STYLES[level].textOnWhite : 'text.primary',
            }}
          >
            {formatMiles(miles)}
          </Typography>
        </Box>
      ))}
      <Box>
        <Typography component="dt" variant="caption" color="text.secondary">
          Avg risk
        </Typography>
        <Typography component="dd" variant="body2" sx={{ m: 0, fontWeight: 600 }}>
          {summary.avg_risk === null ? 'No data' : `${summary.avg_risk.toFixed(2)} / 4`}
        </Typography>
      </Box>
    </Box>
  )
}

/** One route in the comparison list (UI-3): time, distance, worst level, risk strip, worst checkpoint. */
export function RouteCard({
  route,
  recommended,
  selected,
  onSelect,
  onShowCheckpoint,
}: RouteCardProps) {
  const badge = routeBadge(route)
  return (
    <Paper
      component="article"
      aria-label={`Route ${route.id}`}
      variant="outlined"
      onClick={onSelect}
      sx={(theme) => ({
        px: 2,
        py: 1.5,
        cursor: selected ? 'default' : 'pointer',
        borderWidth: 2,
        borderColor: selected ? 'primary.main' : 'divider',
        bgcolor: selected ? alpha(theme.palette.primary.main, 0.05) : 'background.paper',
      })}
    >
      <Stack spacing={1}>
        <ButtonBase
          aria-pressed={selected}
          aria-label={`Show Route ${route.id} on the map`}
          onClick={(e) => {
            e.stopPropagation()
            onSelect()
          }}
          sx={{ justifyContent: 'stretch', textAlign: 'left', borderRadius: 1 }}
        >
          <Stack direction="row" spacing={1.5} sx={{ alignItems: 'center', width: '100%' }}>
            <Typography
              component="span"
              sx={{
                width: 28,
                height: 28,
                flexShrink: 0,
                display: 'grid',
                placeItems: 'center',
                borderRadius: 1,
                fontWeight: 700,
                bgcolor: selected ? 'primary.main' : 'background.default',
                color: selected ? 'primary.contrastText' : 'text.primary',
              }}
            >
              {route.id}
            </Typography>
            <Stack sx={{ flexGrow: 1, minWidth: 0 }}>
              <Typography variant="body1" sx={{ fontWeight: 600 }}>
                {formatDuration(route.duration_s)} · {formatMiles(Math.round(route.distance_mi))}
              </Typography>
              <Typography variant="caption" color="text.secondary">
                Arrives {formatTime(route.arrival)}
                {recommended && ' · Recommended'}
              </Typography>
            </Stack>
            <RiskChip risk={badge.risk} label={badge.text} />
          </Stack>
        </ButtonBase>
        <RiskStrip route={route} />
        <WorstLine route={route} onShow={onShowCheckpoint} />
        {selected && <RiskFigures route={route} />}
        {route.summary.incomplete && (
          <Typography variant="body2" color="text.secondary">
            Incomplete: some checkpoints have no forecast, so this route may be riskier than shown.
          </Typography>
        )}
      </Stack>
    </Paper>
  )
}
