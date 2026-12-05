import Box from '@mui/material/Box'
import type { RiskLevel } from '../../api/schemas'
import { RISK_STYLES } from '../risk'

interface RiskChipProps {
  risk: RiskLevel
}

/** Risk label on its colour, so risk is never shown by colour alone. */
export function RiskChip({ risk }: RiskChipProps) {
  const style = RISK_STYLES[risk]
  return (
    <Box
      component="span"
      sx={{
        display: 'inline-block',
        px: 1,
        py: 0.25,
        borderRadius: 1,
        bgcolor: style.color,
        color: style.contrastText,
        fontSize: '0.75rem',
        fontWeight: 700,
        lineHeight: 1.4,
        whiteSpace: 'nowrap',
      }}
    >
      {style.label}
    </Box>
  )
}
