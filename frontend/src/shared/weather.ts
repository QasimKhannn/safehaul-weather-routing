import type { Cause, Weather } from '../api/schemas'
import { formatInchesPerHour, formatMph } from './format'

// What each weather measure is called and how its value reads, for checkpoint details,
// the trip timeline and the worst checkpoint (UI-7, UI-8).

export type WeatherMeasure = 'wind' | 'gusts' | 'rain' | 'snow'

export const MEASURE_LABELS: Readonly<Record<WeatherMeasure, string>> = {
  wind: 'Wind',
  gusts: 'Gusts',
  rain: 'Rain',
  snow: 'Snow',
}

/** "38.4 mph", "0.30 in/hr", or "no data" for a missing gust value (the only optional one). */
export function formatMeasure(measure: WeatherMeasure, weather: Weather): string {
  switch (measure) {
    case 'wind':
      return formatMph(weather.wind_mph)
    case 'gusts':
      return weather.gust_mph === null ? 'no data' : formatMph(weather.gust_mph)
    case 'rain':
      return formatInchesPerHour(weather.rain_in_hr)
    case 'snow':
      return formatInchesPerHour(weather.snow_in_hr)
  }
}

export interface CauseReading {
  measure: WeatherMeasure
  /** "Wind 38 mph", "Wind 38 mph, raised by load weight", "Rain 0.30 in/hr" */
  text: string
}

const CAUSE_MEASURES: Readonly<Record<Cause, WeatherMeasure>> = {
  wind: 'wind',
  wind_load: 'wind',
  rain: 'rain',
  snow: 'snow',
}

/** Each cause of a checkpoint's risk with the value behind it. Empty without a forecast. */
export function causeReadings(causes: readonly Cause[], weather: Weather | null): CauseReading[] {
  if (!weather) return []
  return causes.map((cause) => {
    const measure = CAUSE_MEASURES[cause]
    const reading = `${MEASURE_LABELS[measure]} ${formatMeasure(measure, weather)}`
    return { measure, text: cause === 'wind_load' ? `${reading}, raised by load weight` : reading }
  })
}
