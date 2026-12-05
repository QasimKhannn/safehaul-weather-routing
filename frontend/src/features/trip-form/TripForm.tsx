import Button from '@mui/material/Button'
import CircularProgress from '@mui/material/CircularProgress'
import FormLabel from '@mui/material/FormLabel'
import InputAdornment from '@mui/material/InputAdornment'
import Stack from '@mui/material/Stack'
import TextField from '@mui/material/TextField'
import ToggleButton from '@mui/material/ToggleButton'
import ToggleButtonGroup from '@mui/material/ToggleButtonGroup'
import { useState, type SubmitEvent } from 'react'
import type { PlanRequest, SpacingMi } from '../../api/schemas'
import {
  initialTripFormValues,
  MAX_LOAD_LB,
  SPACING_OPTIONS,
  validateTripForm,
  type TripField,
  type TripFieldErrors,
  type TripFormValues,
} from './tripFormValidation'

interface TripFormProps {
  onSubmit: (request: PlanRequest) => void
  loading: boolean
  /** Field errors from the backend (`validation_error`, `geocode_failed`) for the values last submitted. */
  serverFieldErrors: TripFieldErrors
  hasResults: boolean
}

const timeZone = Intl.DateTimeFormat().resolvedOptions().timeZone

export function TripForm({ onSubmit, loading, serverFieldErrors, hasResults }: TripFormProps) {
  const [values, setValues] = useState<TripFormValues>(() => initialTripFormValues(new Date()))
  const [clientErrors, setClientErrors] = useState<TripFieldErrors>({})
  const [submitted, setSubmitted] = useState<TripFormValues | null>(null)

  // A server error only applies while the field still holds the value that was rejected.
  const errorFor = (field: TripField): string | undefined =>
    clientErrors[field] ??
    (submitted?.[field] === values[field] ? serverFieldErrors[field] : undefined)

  const update = <K extends TripField>(field: K, value: TripFormValues[K]) => {
    setValues((prev) => ({ ...prev, [field]: value }))
    setClientErrors((prev) => ({ ...prev, [field]: undefined }))
  }

  const handleSubmit = (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault()
    const result = validateTripForm(values, new Date())
    if (!result.ok) {
      setClientErrors(result.errors)
      return
    }
    setClientErrors({})
    setSubmitted(values)
    onSubmit(result.request)
  }

  return (
    <Stack
      component="form"
      noValidate
      onSubmit={handleSubmit}
      spacing={2}
      aria-label="Trip details"
    >
      <TextField
        label="From"
        placeholder="City, address or place"
        value={values.origin}
        onChange={(e) => {
          update('origin', e.target.value)
        }}
        error={Boolean(errorFor('origin'))}
        helperText={errorFor('origin')}
        autoComplete="off"
        required
      />
      <TextField
        label="To"
        placeholder="City, address or place"
        value={values.destination}
        onChange={(e) => {
          update('destination', e.target.value)
        }}
        error={Boolean(errorFor('destination'))}
        helperText={errorFor('destination')}
        autoComplete="off"
        required
      />
      <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2}>
        <TextField
          label="Departure"
          type="datetime-local"
          value={values.departureLocal}
          onChange={(e) => {
            update('departureLocal', e.target.value)
          }}
          error={Boolean(errorFor('departureLocal'))}
          helperText={errorFor('departureLocal') ?? `Your local time (${timeZone})`}
          slotProps={{ inputLabel: { shrink: true } }}
          required
        />
        <TextField
          label="Load weight"
          type="number"
          value={values.loadLb}
          onChange={(e) => {
            update('loadLb', e.target.value)
          }}
          error={Boolean(errorFor('loadLb'))}
          helperText={errorFor('loadLb') ?? 'Cargo and trailer'}
          slotProps={{
            htmlInput: { min: 1, max: MAX_LOAD_LB, step: 100, inputMode: 'numeric' },
            input: { endAdornment: <InputAdornment position="end">lb</InputAdornment> },
          }}
          sx={{ flexShrink: { sm: 0 }, width: { sm: 140 } }}
          required
        />
      </Stack>
      <Stack spacing={0.75} role="group" aria-labelledby="spacing-label">
        <FormLabel id="spacing-label" sx={{ fontSize: '0.8125rem' }}>
          Check the weather every
        </FormLabel>
        <ToggleButtonGroup
          exclusive
          size="small"
          color="primary"
          fullWidth
          value={values.spacingMi}
          onChange={(_, value: SpacingMi | null) => {
            if (value !== null) update('spacingMi', value)
          }}
          aria-labelledby="spacing-label"
        >
          {SPACING_OPTIONS.map((miles) => (
            <ToggleButton key={miles} value={miles}>
              {miles} miles
            </ToggleButton>
          ))}
        </ToggleButtonGroup>
        {errorFor('spacingMi') && (
          <FormLabel error sx={{ fontSize: '0.75rem' }}>
            {errorFor('spacingMi')}
          </FormLabel>
        )}
      </Stack>
      <Button
        type="submit"
        variant="contained"
        size="large"
        disabled={loading}
        startIcon={loading ? <CircularProgress size={18} color="inherit" /> : undefined}
      >
        {loading ? 'Checking routes…' : hasResults ? 'Update routes' : 'Compare routes'}
      </Button>
    </Stack>
  )
}
