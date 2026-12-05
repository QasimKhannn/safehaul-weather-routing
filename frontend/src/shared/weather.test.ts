import { describe, expect, it } from 'vitest'
import { causeReadings, formatMeasure } from './weather'

const weather = { wind_mph: 38.4, gust_mph: 51.2, rain_in_hr: 0.3, snow_in_hr: 1.2 }

describe('formatMeasure', () => {
  it.each([
    ['wind', '38.4 mph'],
    ['gusts', '51.2 mph'],
    ['rain', '0.30 in/hr'],
    ['snow', '1.20 in/hr'],
  ] as const)('%s reads %s', (measure, expected) => {
    expect(formatMeasure(measure, weather)).toBe(expected)
  })

  it('reads a missing gust value as no data', () => {
    expect(formatMeasure('gusts', { ...weather, gust_mph: null })).toBe('no data')
  })
})

describe('causeReadings', () => {
  it('pairs each cause with its value, in the order given', () => {
    expect(causeReadings(['snow', 'rain'], weather)).toEqual([
      { measure: 'snow', text: 'Snow 1.20 in/hr' },
      { measure: 'rain', text: 'Rain 0.30 in/hr' },
    ])
  })

  it('reads a load-raised wind level as wind, noting the load', () => {
    expect(causeReadings(['wind_load'], weather)).toEqual([
      { measure: 'wind', text: 'Wind 38.4 mph, raised by load weight' },
    ])
  })

  it('is empty when there is no forecast', () => {
    expect(causeReadings([], null)).toEqual([])
  })
})
