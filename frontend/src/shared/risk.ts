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
