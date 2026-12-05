import List from '@mui/material/List'
import ListItem from '@mui/material/ListItem'
import ListItemButton from '@mui/material/ListItemButton'
import Stack from '@mui/material/Stack'
import Typography from '@mui/material/Typography'
import { Fragment } from 'react'
import type { Checkpoint, Route } from '../../api/schemas'
import { RiskChip } from '../../shared/components/RiskChip'
import { WeatherReading } from '../../shared/components/WeatherReading'
import { formatMileMarker, formatTime } from '../../shared/format'
import { causeReadings } from '../../shared/weather'
import { checkpointsByEta } from './timeline'

interface TripTimelineProps {
  route: Route
  selectedIndex: number | null
  onSelect: (index: number) => void
}

function CauseLine({ checkpoint }: { checkpoint: Checkpoint }) {
  const readings = causeReadings(checkpoint.causes, checkpoint.weather)
  if (readings.length === 0) {
    return (
      <Typography variant="body2" color="text.secondary">
        {checkpoint.weather ? 'No weather risk' : 'No forecast'}
      </Typography>
    )
  }
  return (
    <Typography variant="body2" color="text.secondary">
      {readings.map((reading, i) => (
        <Fragment key={reading.text}>
          {i > 0 && '; '}
          <WeatherReading {...reading} />
        </Fragment>
      ))}
    </Typography>
  )
}

/**
 * UI-8: the selected route's checkpoints in arrival order. Each entry is a button, so the
 * timeline is the keyboard path to the map: choosing one highlights its dot and opens details.
 */
export function TripTimeline({ route, selectedIndex, onSelect }: TripTimelineProps) {
  const headingId = `timeline-${route.id}-heading`
  return (
    <Stack component="section" aria-labelledby={headingId} spacing={1}>
      <Typography id={headingId} variant="h2">
        Trip timeline, Route {route.id}
      </Typography>
      <List
        component="ol"
        dense
        disablePadding
        sx={{ border: 1, borderColor: 'divider', borderRadius: 1, bgcolor: 'background.paper' }}
      >
        {checkpointsByEta(route.checkpoints).map((checkpoint) => {
          const selected = checkpoint.index === selectedIndex
          return (
            <ListItem key={checkpoint.index} disablePadding divider>
              <ListItemButton
                selected={selected}
                aria-current={selected ? 'true' : undefined}
                onClick={() => {
                  onSelect(checkpoint.index)
                }}
                sx={{ px: 2, py: 1, display: 'block' }}
              >
                <Stack direction="row" spacing={1.5} sx={{ alignItems: 'center' }}>
                  <Typography variant="body2" sx={{ fontWeight: 700, whiteSpace: 'nowrap' }}>
                    {formatTime(checkpoint.eta)}
                  </Typography>
                  <Typography
                    variant="body2"
                    color="text.secondary"
                    sx={{ flexGrow: 1, whiteSpace: 'nowrap' }}
                  >
                    {formatMileMarker(checkpoint.mile)}
                  </Typography>
                  <RiskChip risk={checkpoint.risk} />
                </Stack>
                <CauseLine checkpoint={checkpoint} />
              </ListItemButton>
            </ListItem>
          )
        })}
      </List>
    </Stack>
  )
}
