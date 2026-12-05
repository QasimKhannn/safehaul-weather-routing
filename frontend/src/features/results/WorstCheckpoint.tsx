import Button from '@mui/material/Button'
import { Fragment } from 'react'
import Stack from '@mui/material/Stack'
import Typography from '@mui/material/Typography'
import type { Checkpoint } from '../../api/schemas'
import { RiskChip } from '../../shared/components/RiskChip'
import { WeatherReading } from '../../shared/components/WeatherReading'
import { formatMileMarker, formatTime } from '../../shared/format'
import { causeReadings } from '../../shared/weather'

interface WorstCheckpointProps {
  checkpoint: Checkpoint | null
  onShow: (index: number) => void
}

/** UI-4: mile, ETA, risk and cause of the route's worst checkpoint. */
export function WorstCheckpoint({ checkpoint, onShow }: WorstCheckpointProps) {
  if (!checkpoint) {
    return (
      <Typography variant="body2" color="text.secondary">
        Worst checkpoint: none known, because no checkpoint on this route has a forecast.
      </Typography>
    )
  }
  const readings = causeReadings(checkpoint.causes, checkpoint.weather)
  return (
    <Stack
      direction="row"
      spacing={1.5}
      sx={{ alignItems: 'center', bgcolor: 'background.default', borderRadius: 1, px: 1.5, py: 1 }}
    >
      <Stack sx={{ flexGrow: 1, minWidth: 0 }} spacing={0.25}>
        <Typography variant="body2" color="text.secondary">
          Worst checkpoint
        </Typography>
        <Stack
          direction="row"
          spacing={1}
          useFlexGap
          sx={{ alignItems: 'center', flexWrap: 'wrap' }}
        >
          <RiskChip risk={checkpoint.risk} />
          <Typography variant="body2" sx={{ fontWeight: 600 }}>
            {formatMileMarker(checkpoint.mile)}, {formatTime(checkpoint.eta)}
          </Typography>
        </Stack>
        {readings.length > 0 && (
          <Typography variant="body2" color="text.secondary">
            Cause:{' '}
            {readings.map((reading, i) => (
              <Fragment key={reading.text}>
                {i > 0 && '; '}
                <WeatherReading {...reading} />
              </Fragment>
            ))}
          </Typography>
        )}
      </Stack>
      <Button
        size="small"
        onClick={(e) => {
          e.stopPropagation()
          onShow(checkpoint.index)
        }}
        aria-label={`Show worst checkpoint at mile ${Math.round(checkpoint.mile)} on the map`}
      >
        Show
      </Button>
    </Stack>
  )
}
