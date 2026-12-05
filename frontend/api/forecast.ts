// Vercel Function used only by the backend: forwards a forecast query to Open-Meteo.
// Why it exists: Open-Meteo's free tier limits requests per IP address, and Render's free
// tier shares outbound IPs, so its daily limit is exhausted by other apps. Vercel Functions
// run from a large, rotating IP pool. Only the query string is forwarded, and only to the
// forecast endpoint, so this cannot be used to reach any other site.
const OPEN_METEO_FORECAST_URL = 'https://api.open-meteo.com/v1/forecast'
const UPSTREAM_TIMEOUT_MS = 9000 // the backend gives up after 10 s

export async function GET(request: Request): Promise<Response> {
  const { search } = new URL(request.url)
  const upstream = await fetch(`${OPEN_METEO_FORECAST_URL}${search}`, {
    signal: AbortSignal.timeout(UPSTREAM_TIMEOUT_MS),
  })
  return new Response(upstream.body, {
    status: upstream.status,
    headers: { 'content-type': upstream.headers.get('content-type') ?? 'application/json' },
  })
}
