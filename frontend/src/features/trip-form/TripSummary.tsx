import Button from '@mui/material/Button'
import Stack from '@mui/material/Stack'
import Typography from '@mui/material/Typography'
import type { PlanResponse } from '../../api/schemas'
import { formatDateTime, formatPounds } from '../../shared/format'

interface TripSummaryProps {
  query: PlanResponse['query']
  editing: boolean
  onToggleEdit: () => void
}

/** The trip the results are for, including the spacing used (UI-5), with a way back to the form. */
export function TripSummary({ query, editing, onToggleEdit }: TripSummaryProps) {
  return (
    <Stack direction="row" spacing={2} sx={{ alignItems: 'center' }}>
      <Stack sx={{ flexGrow: 1, minWidth: 0 }} spacing={0.25}>
        <Typography variant="subtitle1" component="p" sx={{ fontWeight: 700, lineHeight: 1.3 }}>
          {query.origin.label} → {query.destination.label}
        </Typography>
        <Typography variant="body2" color="text.secondary">
          {formatDateTime(query.departure)} · {formatPounds(query.load_lb)} · checked every{' '}
          {query.spacing_mi} mi
        </Typography>
      </Stack>
      <Button
        variant="outlined"
        size="small"
        onClick={onToggleEdit}
        aria-expanded={editing}
        aria-controls="trip-form"
        sx={{ flexShrink: 0 }}
      >
        {editing ? 'Cancel' : 'Edit'}
      </Button>
    </Stack>
  )
}
