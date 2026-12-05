import type { PlanRequest, SpacingMi } from '../../api/schemas'

// Form state and client-side validation for IN-1..5. Rules mirror the request table in
// docs/api-contract.md; the backend validates again and its field errors map back here.

export interface TripFormValues {
  origin: string
  destination: string
  /** Value of a datetime-local input: "YYYY-MM-DDTHH:mm" in the driver's local time. */
  departureLocal: string
  /** Raw input text so a half-typed number is not lost. */
  loadLb: string
  spacingMi: SpacingMi
}

export type TripField = keyof TripFormValues
export type TripFieldErrors = Partial<Record<TripField, string>>

export const SPACING_OPTIONS: readonly SpacingMi[] = [10, 25, 50]
export const MAX_LOAD_LB = 120000
const MAX_PLACE_LENGTH = 200
const PAST_TOLERANCE_MS = 15 * 60 * 1000
const FORECAST_WINDOW_MS = 7 * 24 * 60 * 60 * 1000

const API_TO_FORM_FIELD: Readonly<Record<string, TripField>> = {
  origin: 'origin',
  destination: 'destination',
  departure: 'departureLocal',
  load_lb: 'loadLb',
  spacing_mi: 'spacingMi',
}

const pad = (n: number) => String(n).padStart(2, '0')

function toLocalInputValue(date: Date): string {
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`
}

/** The next full hour after `now`, formatted for a datetime-local input. */
export function defaultDepartureLocal(now: Date): string {
  const next = new Date(now)
  next.setHours(now.getHours() + 1, 0, 0, 0)
  return toLocalInputValue(next)
}

export function initialTripFormValues(now: Date): TripFormValues {
  return {
    origin: '',
    destination: '',
    departureLocal: defaultDepartureLocal(now),
    loadLb: '',
    spacingMi: 25,
  }
}

function parseLocalInput(value: string): Date | null {
  const match = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})$/.exec(value)
  if (!match) return null
  const [year, month, day, hour, minute] = match.slice(1).map(Number) as [
    number,
    number,
    number,
    number,
    number,
  ]
  const date = new Date(year, month - 1, day, hour, minute)
  return Number.isNaN(date.getTime()) ? null : date
}

/** "2026-12-05T08:00" in the browser's zone → "2026-12-05T08:00:00-07:00" (contract needs an offset). */
export function toOffsetIso(localValue: string): string | null {
  const date = parseLocalInput(localValue)
  if (!date) return null
  const offsetMinutes = -date.getTimezoneOffset()
  const sign = offsetMinutes >= 0 ? '+' : '-'
  const abs = Math.abs(offsetMinutes)
  return `${toLocalInputValue(date)}:00${sign}${pad(Math.floor(abs / 60))}:${pad(abs % 60)}`
}

function validatePlace(value: string, emptyMessage: string): string | undefined {
  const trimmed = value.trim()
  if (trimmed === '') return emptyMessage
  if (trimmed.length > MAX_PLACE_LENGTH) return `Keep this under ${MAX_PLACE_LENGTH} characters.`
  return undefined
}

function validateDeparture(value: string, now: Date): string | undefined {
  const date = parseLocalInput(value)
  if (!date) return 'Enter a departure date and time.'
  if (date.getTime() < now.getTime() - PAST_TOLERANCE_MS) {
    return 'Departure can’t be in the past.'
  }
  if (date.getTime() > now.getTime() + FORECAST_WINDOW_MS) {
    return 'Forecasts cover the next 7 days. Pick an earlier departure.'
  }
  return undefined
}

function validateLoad(value: string): string | undefined {
  if (value.trim() === '') return 'Enter the load weight in pounds.'
  const pounds = Number(value)
  if (!Number.isFinite(pounds)) return 'Enter the load as a number of pounds.'
  if (pounds <= 0) return 'Load must be more than 0 lb.'
  if (pounds > MAX_LOAD_LB)
    return `Load can’t be more than ${MAX_LOAD_LB.toLocaleString('en-US')} lb.`
  return undefined
}

export type TripFormResult =
  { ok: true; request: PlanRequest } | { ok: false; errors: TripFieldErrors }

export function validateTripForm(values: TripFormValues, now: Date): TripFormResult {
  const errors: TripFieldErrors = {}
  const origin = validatePlace(values.origin, 'Enter where the trip starts.')
  const destination = validatePlace(values.destination, 'Enter where the trip ends.')
  if (origin) errors.origin = origin
  if (destination) errors.destination = destination
  if (
    !origin &&
    !destination &&
    values.origin.trim().toLowerCase() === values.destination.trim().toLowerCase()
  ) {
    errors.destination = 'Destination must be different from the origin.'
  }
  const departure = validateDeparture(values.departureLocal, now)
  if (departure) errors.departureLocal = departure
  const load = validateLoad(values.loadLb)
  if (load) errors.loadLb = load

  const departureIso = toOffsetIso(values.departureLocal)
  if (Object.keys(errors).length > 0 || departureIso === null) return { ok: false, errors }
  return {
    ok: true,
    request: {
      origin: values.origin.trim(),
      destination: values.destination.trim(),
      departure: departureIso,
      load_lb: Number(values.loadLb),
      spacing_mi: values.spacingMi,
    },
  }
}

/**
 * Maps the contract's `validation_error.fields` onto form fields. Messages for keys the form
 * has no field for are returned in `unmatched` so they can still be shown.
 */
export function fieldErrorsFromApi(fields: Readonly<Record<string, string>>): {
  errors: TripFieldErrors
  unmatched: string[]
} {
  const errors: TripFieldErrors = {}
  const unmatched: string[] = []
  for (const [apiField, message] of Object.entries(fields)) {
    const formField = API_TO_FORM_FIELD[apiField]
    if (formField) errors[formField] = message
    else unmatched.push(`${apiField}: ${message}`)
  }
  return { errors, unmatched }
}
