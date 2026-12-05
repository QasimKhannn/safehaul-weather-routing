import type { ApiError } from '../../api/client'
import { fieldErrorsFromApi, type TripFieldErrors } from './tripFormValidation'

export interface PlacedRequestError {
  /** Shown under the matching form fields (IN-5). */
  fieldErrors: TripFieldErrors
  /** Shown above the results, with a retry button; null when everything fits on the form. */
  panelMessage: string | null
}

/**
 * Decides where a failed plan request is shown. `validation_error` and `geocode_failed` carry
 * `fields` and go under those fields; anything that cannot be placed on a field, and every
 * other error, goes above the results.
 */
export function placeRequestError(error: ApiError | null): PlacedRequestError {
  if (!error) return { fieldErrors: {}, panelMessage: null }
  if (error.code !== 'validation_error' && error.code !== 'geocode_failed') {
    return { fieldErrors: {}, panelMessage: error.message }
  }
  const { errors, unmatched } = fieldErrorsFromApi(error.fields)
  const placedAny = Object.keys(errors).length > 0
  if (placedAny && unmatched.length === 0) return { fieldErrors: errors, panelMessage: null }
  return { fieldErrors: errors, panelMessage: [error.message, ...unmatched].join(' ') }
}
