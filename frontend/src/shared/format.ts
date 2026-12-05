// Display formatting. API values are UTC and US units; times show in the browser's zone (NF-2).

const timeFormat = new Intl.DateTimeFormat(undefined, {
  weekday: 'short',
  hour: 'numeric',
  minute: '2-digit',
})

const dateTimeFormat = new Intl.DateTimeFormat(undefined, {
  weekday: 'short',
  month: 'short',
  day: 'numeric',
  hour: 'numeric',
  minute: '2-digit',
  timeZoneName: 'short',
})

/** "Sat 9:20 AM" */
export function formatTime(isoUtc: string): string {
  return timeFormat.format(new Date(isoUtc))
}

/** "Sat, Dec 5, 8:00 AM MST" */
export function formatDateTime(isoUtc: string): string {
  return dateTimeFormat.format(new Date(isoUtc))
}

/** "7 h 45 m", "45 m" */
export function formatDuration(seconds: number): string {
  const totalMinutes = Math.round(seconds / 60)
  const hours = Math.floor(totalMinutes / 60)
  const minutes = totalMinutes % 60
  if (hours === 0) return `${minutes} m`
  return minutes === 0 ? `${hours} h` : `${hours} h ${minutes} m`
}

/** "521.4 mi", "0 mi" */
export function formatMiles(miles: number): string {
  return `${Number.isInteger(miles) ? miles : miles.toFixed(1)} mi`
}

/** "Mile 150", "Mile 521.4" */
export function formatMileMarker(mile: number): string {
  return `Mile ${Number.isInteger(mile) ? mile : mile.toFixed(1)}`
}

/** "34.6 mph". One decimal, so 34.6 never reads as 35 next to a level whose band starts at 35. */
export function formatMph(mph: number): string {
  return `${mph.toFixed(1)} mph`
}

export function formatInchesPerHour(inches: number): string {
  return `${inches.toFixed(2)} in/hr`
}

export function formatPounds(pounds: number): string {
  return `${pounds.toLocaleString('en-US')} lb`
}
