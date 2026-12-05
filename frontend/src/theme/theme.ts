import { createTheme } from '@mui/material/styles'

// Interstate-shield blue marks the route the driver is looking at and primary actions.
// Risk colours are kept out of the chrome (see shared/risk.ts) so they only ever mean risk.
export const ROUTE_SELECTED_COLOR = '#1D4F91'
export const ROUTE_OTHER_COLOR = '#7D8A94'
const INK = '#1E2A32'
/** Dark outline that marks the recommended route on the map, whichever route is selected. */
export const ROUTE_RECOMMENDED_CASING = INK

export const theme = createTheme({
  palette: {
    primary: { main: ROUTE_SELECTED_COLOR, contrastText: '#FFFFFF' },
    text: { primary: INK, secondary: '#4F5D67' },
    background: { default: '#EEF1F3', paper: '#FFFFFF' },
    divider: '#D5DBDF',
  },
  typography: {
    fontFamily: '"Public Sans", system-ui, sans-serif',
    h1: { fontSize: '1.25rem', fontWeight: 700, letterSpacing: '-0.01em' },
    h2: { fontSize: '1.0625rem', fontWeight: 700 },
    h3: { fontSize: '0.9375rem', fontWeight: 700 },
    body1: { fontSize: '0.9375rem', lineHeight: 1.5 },
    body2: { fontSize: '0.8125rem', lineHeight: 1.45 },
    button: { textTransform: 'none', fontWeight: 600 },
  },
  shape: { borderRadius: 6 },
  components: {
    MuiCssBaseline: {
      styleOverrides: {
        // Miles, times and speeds line up in columns.
        body: { fontVariantNumeric: 'tabular-nums' },
      },
    },
    MuiButton: { defaultProps: { disableElevation: true } },
    MuiTextField: { defaultProps: { size: 'small', fullWidth: true } },
    MuiPaper: { defaultProps: { elevation: 0 } },
  },
})
