import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

// `npm run dev` serves only the screens. The API and sign-in come from the
// stack started by `docker compose up`.
const stack = process.env.DEV_PROXY_TARGET ?? 'http://127.0.0.1:5173'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5174,
    strictPort: true,
    proxy: { '/api': stack, '/auth/v1': stack },
  },
  test: {
    environment: 'jsdom',
    include: ['src/**/*.test.{ts,tsx}'],
    setupFiles: ['src/test-setup.ts'],
  },
})
