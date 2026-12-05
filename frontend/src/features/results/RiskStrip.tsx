import Box from '@mui/material/Box'
import Tooltip from '@mui/material/Tooltip'
import type { Route } from '../../api/schemas'
import { formatMiles } from '../../shared/format'
import { RISK_LEVELS, RISK_STYLES } from '../../shared/risk'
import { riskSegments } from './riskSegments'

interface RiskStripProps {
  route: Route
}

/** The route as a straight road, start on the left, coloured by the risk of each stretch. */
export function RiskStrip({ route }: RiskStripProps) {
  const segments = riskSegments(route)
  const totals = RISK_LEVELS.map((risk) => ({
    risk,
    miles: segments
      .filter((s) => s.risk === risk)
      .reduce((sum, s) => sum + (s.endMi - s.startMi), 0),
  })).filter((t) => t.miles > 0)
  const description = totals
    .map((t) => `${RISK_STYLES[t.risk].label} ${formatMiles(Math.round(t.miles))}`)
    .join(', ')

  return (
    <Box
      role="img"
      aria-label={`Risk along Route ${route.id}: ${description}`}
      sx={{
        display: 'flex',
        height: 10,
        borderRadius: 5,
        overflow: 'hidden',
        bgcolor: 'divider',
      }}
    >
      {segments.map((segment) => (
        <Tooltip
          key={segment.startMi}
          title={`${RISK_STYLES[segment.risk].label}, mile ${Math.round(segment.startMi)}–${Math.round(segment.endMi)}`}
          disableInteractive
        >
          <Box
            sx={{
              flexGrow: segment.endMi - segment.startMi,
              flexBasis: 0,
              bgcolor: RISK_STYLES[segment.risk].color,
            }}
          />
        </Tooltip>
      ))}
    </Box>
  )
}
