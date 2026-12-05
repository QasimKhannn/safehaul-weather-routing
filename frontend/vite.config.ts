/// <reference types="vitest/config" />
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react()],
  // MapLibre starts its worker as a module worker.
  worker: { format: 'es' },
  test: {
    include: ['src/**/*.test.ts'],
    environment: 'node',
    // A fixed zone with DST makes time-zone tests deterministic.
    env: { TZ: 'America/Denver', VITE_API_BASE_URL: 'http://api.test' },
  },
})
