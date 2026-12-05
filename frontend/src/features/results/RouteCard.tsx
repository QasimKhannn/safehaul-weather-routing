import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Paper from '@mui/material/Paper'
import Stack from '@mui/material/Stack'
import Typography from '@mui/material/Typography'
import type { Route } from '../../api/schemas'
import { formatDuration, formatMiles, formatTime } from '../../shared/format'
import { RISK_STYLES } from '../../shared/risk'
import { RiskStrip } from './RiskStrip'
import { WorstCheckpoint } from './WorstCheckpoint'

interface RouteCardProps {
  route: Route
  recommended: boolean
  selected: boolean
  onSelect: () => void
  onShowCheckpoint: (index: number) => void
}

function Stat({ label, value, emphasis }: { label: string; value: string; emphasis?: string }) {
  return (
    <Box>
      <Typography variant="body2" color="text.secondary" component="dt">
        {label}
      </Typography>
      <Typography component="dd" sx={{ m: 0, fontWeight: 600, color: emphasis ?? 'text.primary' }}>
        {value}
      </Typography>
    </Box>
  )
}

/** One route's RC-2 values, risk strip and worst checkpoint (UI-3, UI-4). */
export function RouteCard({
  route,
  recommended,
  selected,
  onSelect,
  onShowCheckpoint,
}: RouteCardProps) {
  const { summary } = route
  const worst =
    summary.worst_checkpoint_index === null
      ? null
      : route.checkpoints.find((c) => c.index === summary.worst_checkpoint_index)

  const milesStat = (miles: number, level: 'no_travel' | 'severe' | 'high') =>
    ({
      value: formatMiles(miles),
      emphasis: miles > 0 ? RISK_STYLES[level].textOnWhite : undefined,
    }) as const

  return (
    <Paper
      component="article"
      aria-labelledby={`route-${route.id}-title`}
      variant="outlined"
      onClick={onSelect}
      sx={{
        p: 2,
        cursor: selected ? 'default' : 'pointer',
        borderWidth: 2,
        borderColor: selected ? 'primary.main' : 'divider',
      }}
    >
      <Stack spacing={1.5}>
        <Stack direction="row" spacing={1} sx={{ alignItems: 'center' }}>
          <Typography id={`route-${route.id}-title`} variant="h3" component="h3">
            Route {route.id}
          </Typography>
          {recommended && (
            <Typography
              variant="body2"
              sx={{
                px: 0.75,
                borderRadius: 1,
                bgcolor: 'primary.main',
                color: 'primary.contrastText',
                fontWeight: 600,
              }}
            >
              Recommended
            </Typography>
          )}
          <Box sx={{ flexGrow: 1 }} />
          <Button
            size="small"
            variant={selected ? 'contained' : 'outlined'}
            aria-pressed={selected}
            onClick={(e) => {
              e.stopPropagation()
              onSelect()
            }}
          >
            {selected ? 'On map' : 'Show on map'}
          </Button>
        </Stack>

        <RiskStrip route={route} />

        <Box
          component="dl"
          sx={{
            m: 0,
            display: 'grid',
            gridTemplateColumns: 'repeat(3, minmax(0, 1fr))',
            columnGap: 2,
            rowGap: 1,
          }}
        >
          <Stat label="Driving time" value={formatDuration(route.duration_s)} />
          <Stat label="Distance" value={formatMiles(route.distance_mi)} />
          <Stat label="Arrives" value={formatTime(route.arrival)} />
          <Stat label="No Travel" {...milesStat(summary.no_travel_mi, 'no_travel')} />
          <Stat label="Severe" {...milesStat(summary.severe_mi, 'severe')} />
          <Stat label="High" {...milesStat(summary.high_mi, 'high')} />
          <Stat
            label="Average risk"
            value={
              summary.avg_risk === null ? 'No forecast' : `${summary.avg_risk.toFixed(2)} of 4`
            }
          />
        </Box>

        {summary.incomplete && (
          <Typography variant="body2" color="text.secondary">
            Incomplete: some checkpoints have no forecast, so this route may be riskier than shown.
          </Typography>
        )}

        <WorstCheckpoint
          checkpoint={worst ?? null}
          onShow={(index) => {
            onShowCheckpoint(index)
          }}
        />
      </Stack>
    </Paper>
  )
}
