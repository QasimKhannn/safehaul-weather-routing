// Dev only: stands in for POST /api/trips/plan until the backend is running.
// Returns the same trip whatever the request, after a short delay so loading states are visible.
const MOCK_LATENCY_MS = 900

export async function mockPlanTrip(signal?: AbortSignal): Promise<unknown> {
  await new Promise<void>((resolve, reject) => {
    const timer = setTimeout(resolve, MOCK_LATENCY_MS)
    signal?.addEventListener('abort', () => {
      clearTimeout(timer)
      reject(new DOMException('Aborted', 'AbortError'))
    })
  })
  const { default: response } = await import('./plan-response.json')
  return response
}
