import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError, getHeatmap, parseResponse, PLAN_TIMEOUT_MS, planTrip } from './client'
import { healthResponseSchema, type PlanRequest } from './schemas'

function captureError(fn: () => unknown): ApiError {
  try {
    fn()
  } catch (error) {
    if (error instanceof ApiError) return error
    throw error
  }
  throw new Error('expected an ApiError')
}

describe('parseResponse', () => {
  it('returns validated data for a 2xx body that matches the schema', () => {
    expect(parseResponse(200, { status: 'ok' }, healthResponseSchema)).toEqual({ status: 'ok' })
  })

  it('turns a contract error body into a typed ApiError with field messages', () => {
    const body = {
      error: {
        code: 'validation_error',
        message: 'Some fields are invalid.',
        fields: { load_lb: 'Must be greater than 0.' },
      },
    }
    const error = captureError(() => parseResponse(400, body, healthResponseSchema))
    expect(error.code).toBe('validation_error')
    expect(error.message).toBe('Some fields are invalid.')
    expect(error.fields).toEqual({ load_lb: 'Must be greater than 0.' })
  })

  it('keeps the failing place from a geocode failure', () => {
    const body = {
      error: {
        code: 'geocode_failed',
        message: 'A place could not be found.',
        fields: { destination: 'Place not found.' },
      },
    }
    const error = captureError(() => parseResponse(422, body, healthResponseSchema))
    expect(error.code).toBe('geocode_failed')
    expect(error.fields).toEqual({ destination: 'Place not found.' })
  })

  it('reports an internal error when an error body is not in the contract format', () => {
    const error = captureError(() => parseResponse(502, null, healthResponseSchema))
    expect(error.code).toBe('internal_error')
    expect(error.message).toContain('502')
  })

  it('rejects a 2xx body that does not match the contract', () => {
    vi.spyOn(console, 'error').mockImplementation(() => undefined)
    const error = captureError(() => parseResponse(200, { status: 'down' }, healthResponseSchema))
    expect(error.code).toBe('invalid_response')
  })
})

describe('planTrip', () => {
  const request: PlanRequest = {
    origin: 'Denver, CO',
    destination: 'Salt Lake City, UT',
    departure: '2026-12-05T08:00:00-07:00',
    load_lb: 42000,
    spacing_mi: 25,
  }

  // Stands in for the network: never answers, and rejects the way fetch does when its signal aborts.
  function stubHangingFetch() {
    vi.stubGlobal('fetch', (_url: string, init: RequestInit) => {
      return new Promise((_resolve, reject) => {
        const { signal } = init
        if (!signal) throw new Error('planTrip must pass a signal')
        // fetch rejects with the signal's reason: an AbortError or TimeoutError DOMException.
        const rejectWithReason = () => {
          reject(signal.reason instanceof Error ? signal.reason : new Error('aborted'))
        }
        if (signal.aborted) rejectWithReason()
        signal.addEventListener('abort', rejectWithReason)
      })
    })
  }

  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it('gives up after the plan timeout with a retryable timeout error', async () => {
    stubHangingFetch()
    const timeout = vi
      .spyOn(AbortSignal, 'timeout')
      .mockImplementation(() =>
        AbortSignal.abort(new DOMException('signal timed out', 'TimeoutError')),
      )
    const error = await planTrip(request, new AbortController().signal).catch((e: unknown) => e)
    expect(timeout).toHaveBeenCalledWith(PLAN_TIMEOUT_MS)
    expect(PLAN_TIMEOUT_MS).toBe(90_000)
    expect(error).toBeInstanceOf(ApiError)
    expect(error).toMatchObject({ code: 'timeout' })
  })

  it('still lets the caller cancel, without turning it into an error to show', async () => {
    stubHangingFetch()
    const controller = new AbortController()
    const pending = planTrip(request, controller.signal)
    controller.abort()
    await expect(pending).rejects.toMatchObject({ name: 'AbortError' })
  })
})

describe('getHeatmap', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  function stubFetchResponse(status: number, body: unknown) {
    const calls: string[] = []
    vi.stubGlobal('fetch', (url: string) => {
      calls.push(url)
      return Promise.resolve(
        new Response(JSON.stringify(body), {
          status,
          headers: { 'Content-Type': 'application/json' },
        }),
      )
    })
    return calls
  }

  it('fetches the heatmap by id and returns the validated grid', async () => {
    const grid = {
      start: '2026-12-05T15:00:00Z',
      hours: 49,
      cell_deg: 0.25,
      cells: [{ coord: [-105.0, 39.75], risk: Array.from({ length: 49 }, () => 1) }],
    }
    const calls = stubFetchResponse(200, grid)
    await expect(getHeatmap('b3f1c2e0')).resolves.toEqual(grid)
    expect(calls).toEqual(['http://api.test/api/trips/heatmap/b3f1c2e0'])
  })

  it('turns an expired heatmap into a typed heatmap_not_found error', async () => {
    stubFetchResponse(404, {
      error: { code: 'heatmap_not_found', message: 'This heatmap has expired.' },
    })
    const error = await getHeatmap('gone').catch((e: unknown) => e)
    expect(error).toBeInstanceOf(ApiError)
    expect(error).toMatchObject({ code: 'heatmap_not_found', message: 'This heatmap has expired.' })
  })
})
