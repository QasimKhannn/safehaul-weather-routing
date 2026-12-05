import Alert from '@mui/material/Alert'
import AlertTitle from '@mui/material/AlertTitle'
import Stack from '@mui/material/Stack'
import Typography from '@mui/material/Typography'
import type { PlanResponse } from '../../api/schemas'
import { formatDateTime, formatPounds } from '../../shared/format'

interface RecommendationProps {
  plan: PlanResponse
}

/** The recommended route and why (RC-5, RC-7), the spacing used (UI-5) and any warnings. */
export function Recommendation({ plan }: RecommendationProps) {
  const { recommendation, query, warnings } = plan
  return (
    <Stack spacing={1.5}>
      {recommendation.do_not_travel || recommendation.route_id === null ? (
        <Alert severity="error" variant="filled">
          <AlertTitle sx={{ fontWeight: 700 }}>Do not travel at this time</AlertTitle>
          {recommendation.reason}
        </Alert>
      ) : (
        <Alert
          severity="success"
          icon={false}
          sx={{ bgcolor: 'primary.main', color: 'primary.contrastText' }}
        >
          <AlertTitle sx={{ fontWeight: 700, fontSize: '1.0625rem', mb: 0.25 }}>
            Take Route {recommendation.route_id}
          </AlertTitle>
          {recommendation.reason}
        </Alert>
      )}
      <Typography variant="body2" color="text.secondary">
        {query.origin.label} to {query.destination.label}. Leaving {formatDateTime(query.departure)}{' '}
        with {formatPounds(query.load_lb)}. Checked every {query.spacing_mi} miles.
      </Typography>
      {warnings.length > 0 && (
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
      )}
    </Stack>
  )
}
