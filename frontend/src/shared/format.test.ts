import { describe, expect, it } from 'vitest'
import {
  formatDuration,
  formatInchesPerHour,
  formatMileMarker,
  formatMiles,
  formatMph,
  formatPounds,
  formatTime,
} from './format'

describe('formatDuration', () => {
  it.each([
    [27900, '7 h 45 m'],
    [2700, '45 m'],
    [7200, '2 h'],
    [7229, '2 h'],
    [7231, '2 h 1 m'],
  ])('%i s → %s', (seconds, expected) => {
    expect(formatDuration(seconds)).toBe(expected)
  })
})

describe('distance and units', () => {
  it('shows whole miles without a decimal and partial miles with one', () => {
    expect(formatMiles(50)).toBe('50 mi')
    expect(formatMiles(521.44)).toBe('521.4 mi')
    expect(formatMileMarker(150)).toBe('Mile 150')
  })

  it('rounds wind to whole mph and precipitation to hundredths', () => {
    expect(formatMph(38.6)).toBe('38.6 mph')
    expect(formatMph(34.6)).toBe('34.6 mph')
    expect(formatMph(20)).toBe('20.0 mph')
    expect(formatInchesPerHour(0.1)).toBe('0.10 in/hr')
    expect(formatPounds(42000)).toBe('42,000 lb')
  })
})

describe('formatTime', () => {
  it('shows a UTC time in the local zone', () => {
    // 15:00 UTC is 8:00 in Denver (tests run in America/Denver).
    expect(formatTime('2026-12-05T15:00:00Z')).toMatch(/8:00/)
  })
})
