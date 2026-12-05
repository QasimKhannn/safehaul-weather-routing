import { describe, expect, it } from 'vitest'
import { ApiError } from '../../api/client'
import { placeRequestError } from './requestErrors'

describe('placeRequestError', () => {
  it('shows a geocode failure only under the place that failed', () => {
    const error = new ApiError('geocode_failed', 'A place could not be found.', {
      destination: 'Place not found.',
    })
    expect(placeRequestError(error)).toEqual({
      fieldErrors: { destination: 'Place not found.' },
      panelMessage: null,
    })
  })

  it('marks both places when both failed', () => {
    const error = new ApiError('geocode_failed', 'Places not found.', {
      origin: 'Place not found.',
      destination: 'Place not found.',
    })
    expect(placeRequestError(error).fieldErrors).toEqual({
      origin: 'Place not found.',
      destination: 'Place not found.',
    })
  })

  it('puts validation messages on their fields', () => {
    const error = new ApiError('validation_error', 'Some fields are invalid.', {
      load_lb: 'Must be greater than 0.',
    })
    expect(placeRequestError(error)).toEqual({
      fieldErrors: { loadLb: 'Must be greater than 0.' },
      panelMessage: null,
    })
  })

  it('also shows field messages the form has no field for, so none are lost', () => {
    const error = new ApiError('validation_error', 'Some fields are invalid.', {
      load_lb: 'Must be greater than 0.',
      vehicle: 'Unknown field.',
    })
    expect(placeRequestError(error).panelMessage).toBe(
      'Some fields are invalid. vehicle: Unknown field.',
    )
  })

  it('shows other errors above the results', () => {
    const error = new ApiError('upstream_error', 'The routing service timed out.')
    expect(placeRequestError(error)).toEqual({
      fieldErrors: {},
      panelMessage: 'The routing service timed out.',
    })
  })

  it('shows nothing without an error', () => {
    expect(placeRequestError(null)).toEqual({ fieldErrors: {}, panelMessage: null })
  })
})
