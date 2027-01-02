import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import { createMemoryRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { vi } from 'vitest'
import { routes } from './app/router'
import { SessionProvider } from './app/session'
import type { Company } from './lib/api'
import { apiFor } from './test-data'

/** Opens the real app at a screen of one company, with a stand-in for the API. */
export function openApp(company: Company, screen = '', changed?: Parameters<typeof apiFor>[1]) {
  const fetch = vi.fn(apiFor(company, changed))
  vi.stubGlobal('fetch', fetch)
  const queries = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const router = createMemoryRouter(routes, { initialEntries: [`/c/${company.id}${screen}`] })
  render(
    <QueryClientProvider client={queries}>
      <SessionProvider>
        <RouterProvider router={router} />
      </SessionProvider>
    </QueryClientProvider>,
  )
  return { fetch, router }
}
