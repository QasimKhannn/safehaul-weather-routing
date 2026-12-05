import { z } from 'zod'

const envSchema = z.object({
  VITE_API_BASE_URL: z.url().transform((url) => url.replace(/\/+$/, '')),
  VITE_USE_MOCK_API: z
    .enum(['true', 'false'])
    .default('false')
    .transform((flag) => flag === 'true'),
})

const parsed = envSchema.safeParse(import.meta.env)
if (!parsed.success) {
  throw new Error(`Invalid frontend env: ${z.prettifyError(parsed.error)}`)
}

export const env = {
  apiBaseUrl: parsed.data.VITE_API_BASE_URL,
  // Mocks are a dev convenience; production builds always call the real API.
  useMockApi: import.meta.env.DEV && parsed.data.VITE_USE_MOCK_API,
}
