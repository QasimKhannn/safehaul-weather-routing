import Box from '@mui/material/Box'
import Paper from '@mui/material/Paper'
import { alpha } from '@mui/material/styles'
import Stack from '@mui/material/Stack'
import Typography from '@mui/material/Typography'
import { RISK_LEVELS, RISK_STYLES } from '../../shared/risk'
import {
  ROUTE_OTHER_COLOR,
  ROUTE_RECOMMENDED_CASING,
  ROUTE_SELECTED_COLOR,
} from '../../theme/theme'

interface LineKeyProps {
  color: string
  width: number
  label: string
  outline?: string
}

function LineKey({ color, width, label, outline }: LineKeyProps) {
  return (
    <Stack direction="row" spacing={0.75} sx={{ alignItems: 'center' }}>
      <Box
        sx={{
          width: 18,
          height: width,
          borderRadius: 1,
          bgcolor: color,
          boxShadow: outline ? `0 0 0 2px ${outline}` : undefined,
        }}
      />
      <Typography variant="caption">{label}</Typography>
    </Stack>
  )
}

export function MapLegend() {
  return (
    <Paper
      component="aside"
      aria-label="Map legend"
      sx={(theme) => ({
        position: 'absolute',
        left: { xs: theme.spacing(1), sm: theme.spacing(2) },
        // Sits just above MapLibre's attribution bar.
        bottom: { xs: theme.spacing(3.5), sm: theme.spacing(4) },
        px: 1.5,
        py: 0.5,
        // Leaves room for the zoom controls on the right.
        maxWidth: `calc(100% - ${theme.spacing(12)})`,
        boxShadow: 2,
      })}
    >
      <Stack direction="row" useFlexGap sx={{ flexWrap: 'wrap', columnGap: 1.25, rowGap: 0.25 }}>
        <LineKey color={ROUTE_SELECTED_COLOR} width={5} label="Shown route" />
        <LineKey color={ROUTE_OTHER_COLOR} width={3} label="Other routes" />
        <LineKey
          color={ROUTE_OTHER_COLOR}
          width={3}
          outline={ROUTE_RECOMMENDED_CASING}
          label="Recommended"
        />
        {RISK_LEVELS.map((risk) => (
          <Stack key={risk} direction="row" spacing={0.5} sx={{ alignItems: 'center' }}>
            <Box
              sx={(theme) => ({
                width: 10,
                height: 10,
                borderRadius: '50%',
                bgcolor: RISK_STYLES[risk].color,
                border: `2px solid ${theme.palette.background.paper}`,
                boxShadow: `0 0 0 1px ${alpha(theme.palette.text.primary, 0.25)}`,
              })}
            />
            <Typography variant="caption">{RISK_STYLES[risk].label}</Typography>
          </Stack>
        ))}
      </Stack>
    </Paper>
  )
}
