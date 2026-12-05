import type { Cause, RiskLevel } from '../api/schemas'

// The one source of risk labels and colours. Checkpoints, route strips, the legend
// and the heatmap all read from here so the same level always looks the same.

interface RiskStyle {
  label: string
  /** Fill colour on the map and in charts. */
  color: string
  /** Text colour that stays readable on `color`. */
  contrastText: string
  /** The level's colour darkened where needed so it can be used as text on white (4.5:1). */
  textOnWhite: string
}

/**
 * What each level means for the driver (UI-9 legend). Ranges follow PRD 4.4: a band starts at
 * its lower value (RK-1), and rain 1.00 and snow 3.0 are still Severe (RK-2).
 */
export const RISK_MEANINGS: Readonly<Record<RiskLevel, string>> = {
  low: 'Wind under 25 mph, rain under 0.10 in/hr and snow under 0.5 in/hr.',
  moderate:
    'Wind 25 to under 35 mph, rain 0.10 to under 0.25 in/hr, or snow 0.5 to under 1.0 in/hr.',
  high: 'Wind 35 to under 45 mph, rain 0.25 to under 0.50 in/hr, or snow 1.0 to under 2.0 in/hr.',
  severe:
    'Wind 45 to under 55 mph, rain 0.50 to 1.00 in/hr, or snow 2.0 to 3.0 in/hr. Also wind 35 to under 45 mph with a load over 40,000 lb.',
  no_travel:
    'Wind 55 mph or more, rain more than 1.00 in/hr, or snow more than 3.0 in/hr. Also wind 45 to under 55 mph with a load over 30,000 lb.',
  unknown: 'No forecast for this place and time. It is never counted as Low.',
}

export const RISK_STYLES: Readonly<Record<RiskLevel, RiskStyle>> = {
  low: { label: 'Low', color: '#277A4C', contrastText: '#FFFFFF', textOnWhite: '#277A4C' },
  moderate: {
    label: 'Moderate',
    color: '#E8B10A',
    contrastText: '#1E2A32',
    textOnWhite: '#8A6400',
  },
  high: { label: 'High', color: '#EC7A1F', contrastText: '#1E2A32', textOnWhite: '#A84E0A' },
  severe: { label: 'Severe', color: '#C42B2B', contrastText: '#FFFFFF', textOnWhite: '#C42B2B' },
  no_travel: {
    label: 'No Travel',
    color: '#5E1A78',
    contrastText: '#FFFFFF',
    textOnWhite: '#5E1A78',
  },
  unknown: { label: 'Unknown', color: '#8C969E', contrastText: '#1E2A32', textOnWhite: '#5F6870' },
}

/** Display order, least to most dangerous, with unknown last. */
export const RISK_LEVELS: readonly RiskLevel[] = [
  'low',
  'moderate',
  'high',
  'severe',
  'no_travel',
  'unknown',
]

export const CAUSE_LABELS: Readonly<Record<Cause, string>> = {
  wind: 'Wind',
  rain: 'Rain',
  snow: 'Snow',
  wind_load: 'Wind, raised by load weight',
}

export function describeCauses(causes: readonly Cause[]): string {
  return causes.map((cause) => CAUSE_LABELS[cause]).join(', ')
}
