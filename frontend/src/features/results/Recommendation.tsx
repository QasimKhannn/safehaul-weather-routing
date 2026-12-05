import Alert from '@mui/material/Alert'
import AlertTitle from '@mui/material/AlertTitle'
import Box from '@mui/material/Box'
import Paper from '@mui/material/Paper'
import Stack from '@mui/material/Stack'
import { alpha } from '@mui/material/styles'
import Typography from '@mui/material/Typography'
import type { PlanResponse } from '../../api/schemas'
import { formatDuration, formatMiles, formatTime } from '../../shared/format'
import { summaryLine } from './planSummary'

interface RecommendationProps {
  plan: PlanResponse
}

function Warnings({ warnings }: { warnings: readonly string[] }) {
  if (warnings.length === 0) return null
  return (
    <Alert severity="warning" variant="outlined">
      {warnings.length === 1 ? (
        warnings[0]
      ) : (
        <Stack component="ul" sx={{ m: 0, pl: 2 }}>
          {warnings.map((warning) => (
            <li key={warning}>{warning}</li>
          ))}
        </Stack>
      )}
    </Alert>
  )
}

/** The recommended route and the server's reason for it (UI-9, RC-5, RC-7), and any warnings. */
export function Recommendation({ plan }: RecommendationProps) {
  const { recommendation, warnings } = plan
  const route = plan.routes.find((r) => r.id === recommendation.route_id)

  if (recommendation.do_not_travel || !route) {
    return (
      <Stack spacing={1.5}>
        <Alert severity="error" variant="filled">
          <AlertTitle sx={{ fontWeight: 700, mb: 0 }}>{summaryLine(recommendation)}</AlertTitle>
        </Alert>
        <Warnings warnings={warnings} />
      </Stack>
    )
  }

  const stats = [
    { label: 'Drive', value: formatDuration(route.duration_s) },
    { label: 'Distance', value: formatMiles(Math.round(route.distance_mi)) },
    { label: 'Arrives', value: formatTime(route.arrival) },
  ]
  return (
    <Stack spacing={1.5}>
      <Paper
        component="section"
        aria-label="Recommendation"
        elevation={0}
        sx={{ p: 2.5, bgcolor: 'primary.main', color: 'primary.contrastText' }}
      >
        <Typography variant="overline" sx={{ opacity: 0.8, letterSpacing: '0.08em' }}>
          Recommended
        </Typography>
        <Typography variant="h2" component="p" sx={{ fontSize: '1.75rem', fontWeight: 700 }}>
          Take Route {route.id}
        </Typography>
        <Typography variant="body2" sx={{ mt: 0.5, opacity: 0.9 }}>
          {recommendation.reason}
        </Typography>
        <Box
          component="dl"
          sx={(theme) => ({
            m: 0,
            mt: 2,
            p: 1.5,
            borderRadius: 1,
            bgcolor: alpha(theme.palette.common.white, 0.1),
            display: 'grid',
            gridTemplateColumns: 'repeat(3, minmax(0, 1fr))',
            columnGap: 1.5,
          })}
        >
          {stats.map(({ label, value }) => (
            <Box key={label}>
              <Typography component="dt" variant="caption" sx={{ opacity: 0.8 }}>
                {label}
              </Typography>
              <Typography component="dd" sx={{ m: 0, fontWeight: 700 }}>
                {value}
              </Typography>
            </Box>
          ))}
        </Box>
      </Paper>
      <Warnings warnings={warnings} />
    </Stack>
  )
}
