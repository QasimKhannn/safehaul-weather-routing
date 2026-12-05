import Accordion from '@mui/material/Accordion'
import AccordionDetails from '@mui/material/AccordionDetails'
import AccordionSummary from '@mui/material/AccordionSummary'
import List from '@mui/material/List'
import ListItemButton from '@mui/material/ListItemButton'
import Typography from '@mui/material/Typography'
import type { Route } from '../../api/schemas'
import { RiskChip } from '../../shared/components/RiskChip'
import { formatMileMarker, formatTime } from '../../shared/format'

interface CheckpointListProps {
  route: Route
  selectedIndex: number | null
  onSelect: (index: number) => void
}

/** Every checkpoint of the selected route as a list: the keyboard path to the map's dots. */
export function CheckpointList({ route, selectedIndex, onSelect }: CheckpointListProps) {
  return (
    <Accordion disableGutters variant="outlined" sx={{ '&::before': { display: 'none' } }}>
      <AccordionSummary
        expandIcon={<span aria-hidden="true">▾</span>}
        aria-controls={`checkpoints-${route.id}`}
        id={`checkpoints-${route.id}-header`}
      >
        <Typography variant="h3" component="span">
          All {route.checkpoints.length} checkpoints on Route {route.id}
        </Typography>
      </AccordionSummary>
      <AccordionDetails id={`checkpoints-${route.id}`} sx={{ p: 0 }}>
        <List dense disablePadding>
          {route.checkpoints.map((checkpoint) => (
            <ListItemButton
              key={checkpoint.index}
              selected={checkpoint.index === selectedIndex}
              onClick={() => {
                onSelect(checkpoint.index)
              }}
              sx={{ gap: 1.5, px: 2 }}
            >
              <Typography variant="body2" sx={{ width: '6.5em', fontWeight: 600 }}>
                {formatMileMarker(checkpoint.mile)}
              </Typography>
              <Typography variant="body2" color="text.secondary" sx={{ flexGrow: 1 }}>
                {formatTime(checkpoint.eta)}
              </Typography>
              <RiskChip risk={checkpoint.risk} />
            </ListItemButton>
          ))}
        </List>
      </AccordionDetails>
    </Accordion>
  )
}
