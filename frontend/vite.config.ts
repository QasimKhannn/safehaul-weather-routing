/// <reference types="vitest/config" />
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react()],
  // MapLibre starts its worker as a module worker.
  worker: { format: 'es' },
  build: {
    rolldownOptions: {
      output: {
        // Vendor code changes far less often than app code, so it gets its own long-cached chunks
        // and the browser downloads them in parallel. (codeSplitting replaces Rollup's
        // manualChunks in Vite 8.) Groups earlier in the list win when a module matches two.
        codeSplitting: {
          groups: [
            { name: 'maplibre', test: /node_modules[\\/]maplibre-gl[\\/]/ },
            {
              name: 'mui',
              test: /node_modules[\\/](@mui|@emotion|@popperjs|react-transition-group)[\\/]/,
            },
            { name: 'react', test: /node_modules[\\/](react|react-dom|scheduler)[\\/]/ },
            { name: 'vendor', test: /node_modules[\\/]/ },
          ],
        },
      },
    },
  },
  test: {
    include: ['src/**/*.test.ts'],
    environment: 'node',
    // A fixed zone with DST makes time-zone tests deterministic.
    env: { TZ: 'America/Denver', VITE_API_BASE_URL: 'http://api.test' },
  },
})
