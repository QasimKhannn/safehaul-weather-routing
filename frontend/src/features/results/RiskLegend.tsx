import Accordion from '@mui/material/Accordion'
import AccordionDetails from '@mui/material/AccordionDetails'
import AccordionSummary from '@mui/material/AccordionSummary'
import Box from '@mui/material/Box'
import Typography from '@mui/material/Typography'
import { RiskChip } from '../../shared/components/RiskChip'
import { RISK_LEVELS, RISK_MEANINGS } from '../../shared/risk'

/** UI-9: what each risk level means. A checkpoint takes the worst of wind, rain and snow. */
export function RiskLegend() {
  return (
    <Accordion disableGutters variant="outlined" sx={{ '&::before': { display: 'none' } }}>
      <AccordionSummary
        expandIcon={<span aria-hidden="true">▾</span>}
        aria-controls="risk-legend"
        id="risk-legend-header"
      >
        <Typography variant="h3" component="span">
          What the risk levels mean
        </Typography>
      </AccordionSummary>
      <AccordionDetails id="risk-legend">
        <Typography variant="body2" color="text.secondary" sx={{ mb: 1.5 }}>
          Each checkpoint takes the worst level of its wind, rain and snow. Gusts are shown but not
          scored.
        </Typography>
        <Box
          component="dl"
          sx={{
            m: 0,
            display: 'grid',
            gridTemplateColumns: 'auto 1fr',
            columnGap: 1.5,
            rowGap: 1,
            alignItems: 'baseline',
          }}
        >
          {RISK_LEVELS.map((level) => (
            <Box key={level} sx={{ display: 'contents' }}>
              <Box component="dt">
                <RiskChip risk={level} />
              </Box>
              <Typography component="dd" variant="body2" sx={{ m: 0 }}>
                {RISK_MEANINGS[level]}
              </Typography>
            </Box>
          ))}
        </Box>
      </AccordionDetails>
    </Accordion>
  )
}
