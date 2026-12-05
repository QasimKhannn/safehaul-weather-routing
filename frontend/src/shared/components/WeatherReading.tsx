import AcUnitIcon from '@mui/icons-material/AcUnit'
import AirIcon from '@mui/icons-material/Air'
import StormIcon from '@mui/icons-material/Storm'
import WaterDropIcon from '@mui/icons-material/WaterDrop'
import Box from '@mui/material/Box'
import type { SvgIconProps } from '@mui/material/SvgIcon'
import type { ComponentType } from 'react'
import type { WeatherMeasure } from '../weather'

const ICONS: Readonly<Record<WeatherMeasure, ComponentType<SvgIconProps>>> = {
  wind: AirIcon,
  gusts: StormIcon,
  rain: WaterDropIcon,
  snow: AcUnitIcon,
}

/** UI-7: the measure's icon. Decorative; the text beside it says what it is. */
export function WeatherIcon({ measure }: { measure: WeatherMeasure }) {
  const Icon = ICONS[measure]
  return (
    <Icon
      aria-hidden="true"
      sx={{ fontSize: '1.1em', color: 'text.secondary', verticalAlign: '-0.2em' }}
    />
  )
}

/**
 * An icon followed by its text, e.g. a wind icon then "Wind 38 mph". Inline, so a long reading
 * wraps like ordinary text on a narrow screen while the icon stays with its first word.
 */
export function WeatherReading({ measure, text }: { measure: WeatherMeasure; text: string }) {
  const [first, ...rest] = text.split(' ')
  return (
    <Box component="span">
      <Box component="span" sx={{ whiteSpace: 'nowrap' }}>
        <WeatherIcon measure={measure} /> {first}
      </Box>
      {rest.length > 0 && ` ${rest.join(' ')}`}
    </Box>
  )
}
