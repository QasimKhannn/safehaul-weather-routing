import type { z } from 'zod'
import { env } from './env'
import {
  errorResponseSchema,
  healthResponseSchema,
  heatmapResponseSchema,
  placeSuggestionsResponseSchema,
  planResponseSchema,
  type ErrorCode,
  type HeatmapResponse,
  type PlanRequest,
  type PlanResponse,
} from './schemas'

/** Contract error codes, plus those the client raises itself. */
export type ApiErrorCode = ErrorCode | 'network_error' | 'timeout' | 'invalid_response'

// A Render free instance can take most of a minute to wake, and a plan request then calls
// three upstream APIs, so the limit is generous rather than tight.
export const PLAN_TIMEOUT_MS = 90_000

export class ApiError extends Error {
  readonly code: ApiErrorCode
  readonly fields: Readonly<Record<string, string>>

  constructor(code: ApiErrorCode, message: string, fields: Record<string, string> = {}) {
    super(message)
    this.name = 'ApiError'
    this.code = code
    this.fields = fields
  }
}

function definedEntries(
  fields: Readonly<Record<string, string | undefined>>,
): Record<string, string> {
  return Object.fromEntries(
    Object.entries(fields).filter((entry): entry is [string, string] => entry[1] !== undefined),
  )
}

/** Turns a status + decoded JSON body into validated data or a typed ApiError. */
export function parseResponse<T>(status: number, body: unknown, schema: z.ZodType<T>): T {
  if (status < 200 || status >= 300) {
    const error = errorResponseSchema.safeParse(body)
    if (error.success) {
      const body = error.data.error
      const fields = 'fields' in body ? definedEntries(body.fields) : {}
      throw new ApiError(body.code, body.message, fields)
    }
    throw new ApiError(
      'internal_error',
      `The server returned an unexpected error (HTTP ${status}).`,
    )
  }
  const data = schema.safeParse(body)
  if (!data.success) {
    console.error('Response failed contract validation', data.error.issues)
    throw new ApiError('invalid_response', 'The server sent data this app does not understand.')
  }
  return data.data
}

async function requestJson<T>(
  path: string,
  schema: z.ZodType<T>,
  init: Omit<RequestInit, 'headers'>,
): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${env.apiBaseUrl}${path}`, {
      ...init,
      headers: { 'Content-Type': 'application/json' },
    })
  } catch (cause) {
    if (cause instanceof DOMException && cause.name === 'AbortError') throw cause
    if (cause instanceof DOMException && cause.name === 'TimeoutError') {
      throw new ApiError(
        'timeout',
        'The SafeHaul server took too long to answer. It may be starting up; try again.',
      )
    }
    throw new ApiError(
      'network_error',
      'Could not reach the SafeHaul server. Check your connection and try again.',
    )
  }
  const body: unknown = await response.json().catch(() => null)
  return parseResponse(response.status, body, schema)
}

/** POST /api/trips/plan. Fails with a `timeout` ApiError after PLAN_TIMEOUT_MS. */
export async function planTrip(request: PlanRequest, signal: AbortSignal): Promise<PlanResponse> {
  // `import.meta.env.DEV` is replaced at build time, so production bundles drop the mock entirely.
  if (import.meta.env.DEV && env.useMockApi) {
    const { mockPlanTrip } = await import('../mocks/mockPlanTrip')
    return parseResponse(200, await mockPlanTrip(signal), planResponseSchema)
  }
  return requestJson('/api/trips/plan', planResponseSchema, {
    method: 'POST',
    body: JSON.stringify(request),
    signal: AbortSignal.any([signal, AbortSignal.timeout(PLAN_TIMEOUT_MS)]),
  })
}

/**
 * GET /api/trips/heatmap/{id}. An unknown or expired id arrives as an ApiError with code
 * `heatmap_not_found`; the contract says the caller then re-runs the plan.
 */
export async function getHeatmap(
  heatmapId: string,
  signal?: AbortSignal,
): Promise<HeatmapResponse> {
  return requestJson(`/api/trips/heatmap/${encodeURIComponent(heatmapId)}`, heatmapResponseSchema, {
    method: 'GET',
    signal,
  })
}

export async function checkHealth(signal?: AbortSignal): Promise<void> {
  if (import.meta.env.DEV && env.useMockApi) return
  await requestJson('/api/health', healthResponseSchema, { method: 'GET', signal })
}

/** Shortest text worth asking about; the server returns nothing below this anyway. */
export const MIN_SUGGEST_CHARS = 3

/** GET /api/places/suggest: place labels completing `text`, best first (IN-6). */
export async function suggestPlaces(text: string, signal: AbortSignal): Promise<string[]> {
  if (import.meta.env.DEV && env.useMockApi) return []
  const query = new URLSearchParams({ q: text })
  const data = await requestJson(
    `/api/places/suggest?${query.toString()}`,
    placeSuggestionsResponseSchema,
    { method: 'GET', signal },
  )
  return data.suggestions.map((suggestion) => suggestion.label)
}
