import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import List from '@mui/material/List'
import ListItem from '@mui/material/ListItem'
import ListItemButton from '@mui/material/ListItemButton'
import Stack from '@mui/material/Stack'
import Typography from '@mui/material/Typography'
import { Fragment, useState } from 'react'
import type { Checkpoint, Route } from '../../api/schemas'
import { RiskChip } from '../../shared/components/RiskChip'
import { RISK_STYLES } from '../../shared/risk'
import { WeatherReading } from '../../shared/components/WeatherReading'
import { formatMileMarker, formatTime } from '../../shared/format'
import { causeReadings } from '../../shared/weather'
import { checkpointsByEta, groupCalmStretches, type TimelineEntry } from './timeline'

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

interface CheckpointRowProps {
  checkpoint: Checkpoint
  selected: boolean
  onSelect: (index: number) => void
}

function CheckpointRow({ checkpoint, selected, onSelect }: CheckpointRowProps) {
  return (
    <ListItem disablePadding divider>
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
}

/** A run of Low checkpoints shown as one row: where it starts and ends, and when. */
function CalmRow({ checkpoints, wholeRoute }: { checkpoints: Checkpoint[]; wholeRoute: boolean }) {
  const first = checkpoints[0]
  const last = checkpoints.at(-1)
  if (!first || !last) return null
  return (
    <ListItem divider sx={{ px: 2, py: 1, gap: 1.5, alignItems: 'stretch' }}>
      <Box
        aria-hidden="true"
        sx={{ width: 4, flexShrink: 0, borderRadius: 2, bgcolor: RISK_STYLES.low.color }}
      />
      <Box>
        <Typography variant="body2" sx={{ fontWeight: 700 }}>
          Mile {Math.round(first.mile)} – {Math.round(last.mile)} ·{' '}
          {wholeRoute ? 'Low the whole way' : 'Low'}
        </Typography>
        <Typography variant="body2" color="text.secondary">
          {checkpoints.length} checkpoints, {formatTime(first.eta)} → {formatTime(last.eta)}
        </Typography>
      </Box>
    </ListItem>
  )
}

/**
 * UI-8: the selected route's checkpoints in arrival order. Runs of Low checkpoints are folded
 * into one row; "Show all" lists every checkpoint. Each checkpoint is a button, so the
 * timeline is the keyboard path to the map: choosing one highlights its dot and opens details.
 */
export function TripTimeline({ route, selectedIndex, onSelect }: TripTimelineProps) {
  const [showAllChosen, setShowAllChosen] = useState(false)
  const headingId = `timeline-${route.id}-heading`
  const ordered = checkpointsByEta(route.checkpoints)
  const entries = groupCalmStretches(ordered)
  const hasCalm = entries.some((entry) => entry.kind === 'calm')
  // A checkpoint picked on the map must be visible here, even inside a folded run.
  const selectedIsFolded = entries.some(
    (entry) => entry.kind === 'calm' && entry.checkpoints.some((c) => c.index === selectedIndex),
  )
  const showAll = showAllChosen || selectedIsFolded
  const shown: TimelineEntry[] = showAll
    ? ordered.map((checkpoint) => ({ kind: 'checkpoint', checkpoint }))
    : entries

  return (
    <Stack component="section" aria-labelledby={headingId} spacing={1}>
      <Typography id={headingId} variant="h2">
        Along Route {route.id}
      </Typography>
      <List
        component="ol"
        dense
        disablePadding
        sx={{ border: 1, borderColor: 'divider', borderRadius: 1, bgcolor: 'background.paper' }}
      >
        {shown.map((entry) =>
          entry.kind === 'calm' ? (
            <CalmRow
              key={`calm-${entry.checkpoints[0]?.index ?? 0}`}
              checkpoints={entry.checkpoints}
              wholeRoute={entry.checkpoints.length === ordered.length}
            />
          ) : (
            <CheckpointRow
              key={entry.checkpoint.index}
              checkpoint={entry.checkpoint}
              selected={entry.checkpoint.index === selectedIndex}
              onSelect={onSelect}
            />
          ),
        )}
      </List>
      {hasCalm && !selectedIsFolded && (
        <Button
          size="small"
          onClick={() => {
            setShowAllChosen((value) => !value)
          }}
          aria-expanded={showAll}
          sx={{ alignSelf: 'flex-start' }}
        >
          {showAll ? 'Group calm stretches' : `Show all ${ordered.length} checkpoints`}
        </Button>
      )}
    </Stack>
  )
}
