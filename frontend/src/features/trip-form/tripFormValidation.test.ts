import { describe, expect, it } from 'vitest'
import {
  defaultDepartureLocal,
  fieldErrorsFromApi,
  toOffsetIso,
  validateTripForm,
  type TripFormValues,
} from './tripFormValidation'

// Tests run in America/Denver (see vite.config.ts): UTC-7 in winter, UTC-6 in summer.
const now = new Date('2026-12-04T17:20:00Z') // 10:20 local

const valid: TripFormValues = {
  origin: 'Denver, CO',
  destination: 'Salt Lake City, UT',
  departureLocal: '2026-12-05T08:00',
  loadLb: '42000',
  spacingMi: 25,
}

describe('toOffsetIso', () => {
  it('adds the local winter offset', () => {
    expect(toOffsetIso('2026-12-05T08:00')).toBe('2026-12-05T08:00:00-07:00')
  })

  it('adds the local summer offset', () => {
    expect(toOffsetIso('2026-07-05T08:00')).toBe('2026-07-05T08:00:00-06:00')
  })

  it('returns null for an empty or malformed value', () => {
    expect(toOffsetIso('')).toBeNull()
    expect(toOffsetIso('tomorrow 8am')).toBeNull()
  })
})

describe('defaultDepartureLocal', () => {
  it('rounds up to the next full hour', () => {
    expect(defaultDepartureLocal(now)).toBe('2026-12-04T11:00')
  })

  it('rolls over to the next day at midnight', () => {
    expect(defaultDepartureLocal(new Date('2026-12-05T06:30:00Z'))).toBe('2026-12-05T00:00')
  })
})

describe('validateTripForm', () => {
  it('builds the contract request from valid input', () => {
    expect(validateTripForm({ ...valid, origin: '  Denver, CO ' }, now)).toEqual({
      ok: true,
      request: {
        origin: 'Denver, CO',
        destination: 'Salt Lake City, UT',
        departure: '2026-12-05T08:00:00-07:00',
        load_lb: 42000,
        spacing_mi: 25,
      },
    })
  })

  it('reports every missing field', () => {
    const result = validateTripForm(
      { ...valid, origin: ' ', destination: '', departureLocal: '', loadLb: '' },
      now,
    )
    expect(result.ok).toBe(false)
    if (result.ok) return
    expect(Object.keys(result.errors).sort()).toEqual(
      ['departureLocal', 'destination', 'loadLb', 'origin'].sort(),
    )
  })

  it('rejects the same origin and destination, ignoring case and spaces', () => {
    const result = validateTripForm({ ...valid, destination: ' denver, co' }, now)
    expect(result.ok ? null : result.errors.destination).toMatch(/different/)
  })

  it('rejects place names over 200 characters', () => {
    const result = validateTripForm({ ...valid, origin: 'x'.repeat(201) }, now)
    expect(result.ok ? null : result.errors.origin).toMatch(/200/)
  })

  it.each([
    ['2026-12-04T10:06', true], // 14 min ago
    ['2026-12-04T10:04', false], // 16 min ago
    ['2026-12-11T10:20', true], // exactly 7 days ahead
    ['2026-12-11T10:21', false],
  ])('departure %s accepted: %s', (departureLocal, accepted) => {
    const result = validateTripForm({ ...valid, departureLocal }, now)
    expect(result.ok ? undefined : result.errors.departureLocal).toEqual(
      accepted ? undefined : expect.any(String),
    )
  })

  it.each([
    ['0', false],
    ['-5', false],
    ['abc', false],
    ['1', true],
    ['120000', true],
    ['120001', false],
  ])('load %s accepted: %s', (loadLb, accepted) => {
    const result = validateTripForm({ ...valid, loadLb }, now)
    expect(result.ok ? undefined : result.errors.loadLb).toEqual(
      accepted ? undefined : expect.any(String),
    )
  })
})

describe('fieldErrorsFromApi', () => {
  it('maps contract field names to form fields and keeps unknown ones', () => {
    expect(
      fieldErrorsFromApi({
        load_lb: 'Must be greater than 0.',
        departure: 'Too late.',
        foo: 'Bad.',
      }),
    ).toEqual({
      errors: { loadLb: 'Must be greater than 0.', departureLocal: 'Too late.' },
      unmatched: ['foo: Bad.'],
    })
  })
})
