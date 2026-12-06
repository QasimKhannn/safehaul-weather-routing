import Autocomplete from '@mui/material/Autocomplete'
import TextField from '@mui/material/TextField'
import { useState } from 'react'
import { usePlaceSuggestions } from './usePlaceSuggestions'

interface PlaceFieldProps {
  label: string
  value: string
  onChange: (value: string) => void
  error?: string
}

/** A free-text place field that also offers matching places to pick (IN-6). */
export function PlaceField({ label, value, onChange, error }: PlaceFieldProps) {
  const [focused, setFocused] = useState(false)
  const suggestions = usePlaceSuggestions(value, focused)
  return (
    <Autocomplete
      freeSolo
      disableClearable
      options={suggestions}
      // The server already matched the text; filtering again would hide valid places.
      filterOptions={(options) => options}
      inputValue={value}
      onInputChange={(_, next) => {
        onChange(next)
      }}
      onFocus={() => {
        setFocused(true)
      }}
      onBlur={() => {
        setFocused(false)
      }}
      renderInput={(params) => (
        <TextField
          {...params}
          label={label}
          placeholder="City, address or place"
          error={Boolean(error)}
          helperText={error}
          required
        />
      )}
    />
  )
}
