import Box from '@mui/material/Box'
import Stack from '@mui/material/Stack'
import Typography from '@mui/material/Typography'
import type { Checkpoint } from '../../api/schemas'
import { RiskChip } from '../../shared/components/RiskChip'
import { formatInchesPerHour, formatMileMarker, formatMph, formatTime } from '../../shared/format'
import { describeCauses } from '../../shared/risk'

interface CheckpointDetailsProps {
  routeId: string
  checkpoint: Checkpoint
  /** Two label/value pairs per row, for the small-screen card. */
  dense?: boolean
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <>
      <Typography variant="body2" color="text.secondary" component="dt">
        {label}
      </Typography>
      <Typography variant="body2" component="dd" sx={{ m: 0, fontWeight: 600, textAlign: 'right' }}>
        {value}
      </Typography>
    </>
  )
}

/** UI-2: what the driver sees after selecting a checkpoint. */
export function CheckpointDetails({ routeId, checkpoint, dense = false }: CheckpointDetailsProps) {
  const { weather } = checkpoint
  const causes = describeCauses(checkpoint.causes)
  return (
    <Stack spacing={1} sx={{ minWidth: 200 }}>
      <Stack direction="row" spacing={1} sx={{ alignItems: 'center', pr: 3 }}>
        <Typography variant="h3" component="h2">
          {formatMileMarker(checkpoint.mile)}
        </Typography>
        <Typography variant="body2" color="text.secondary">
          Route {routeId}
        </Typography>
      </Stack>
      <Stack direction="row" spacing={1} sx={{ alignItems: 'center' }}>
        <RiskChip risk={checkpoint.risk} />
        {causes && (
          <Typography variant="body2" color="text.secondary">
            {causes}
          </Typography>
        )}
      </Stack>
      <Box
        component="dl"
        sx={{
          m: 0,
          display: 'grid',
          gridTemplateColumns: dense ? 'repeat(2, auto 1fr)' : 'auto auto',
          columnGap: 2,
          rowGap: 0.25,
        }}
      >
        <Row label="Arrives" value={formatTime(checkpoint.eta)} />
        {weather && checkpoint.forecast_time !== null && (
          <>
            <Row label="Forecast for" value={formatTime(checkpoint.forecast_time)} />
            <Row label="Wind" value={formatMph(weather.wind_mph)} />
            <Row label="Gusts" value={formatMph(weather.gust_mph)} />
            <Row label="Rain" value={formatInchesPerHour(weather.rain_in_hr)} />
            <Row label="Snow" value={formatInchesPerHour(weather.snow_in_hr)} />
          </>
        )}
      </Box>
      {weather ? (
        <Typography variant="body2" color="text.secondary">
          Gusts are shown for reference; risk uses sustained wind.
        </Typography>
      ) : (
        <Typography variant="body2" color="text.secondary">
          No forecast is available for this place and time, so its risk is unknown.
        </Typography>
      )}
    </Stack>
  )
}
