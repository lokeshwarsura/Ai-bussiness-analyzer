import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { RouterProvider } from 'react-router/dom'
import './styles/index.css'
import { router } from './app/router'
import { SessionProvider } from './app/session'
import { ApiError } from './lib/api'
import { server } from './lib/server'

// A server that sleeps needs a minute. It can start while somebody signs in.
server.ready().catch(() => {})

const queries = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      // Asking again does not help when the request itself was refused.
      retry: (failures, error) =>
        failures < 2 && !(error instanceof ApiError && error.status >= 400 && error.status < 500),
    },
  },
})

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={queries}>
      <SessionProvider>
        <RouterProvider router={router} />
      </SessionProvider>
    </QueryClientProvider>
  </StrictMode>,
)
