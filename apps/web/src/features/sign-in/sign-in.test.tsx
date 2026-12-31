import { screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import { createMemoryRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { expect, it } from 'vitest'
import { routes } from '../../app/router'

function open(path: string) {
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  render(
    <QueryClientProvider client={new QueryClient()}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  )
}

it.each(['/sign-in', '/sign-up', '/forgot-password'])('has one title on %s', async (path) => {
  open(path)
  expect(await screen.findAllByRole('heading', { level: 1 })).toHaveLength(1)
})

// The drawing beside the form shows how a figure leads to its rows. Figures
// that belong to nobody may not appear anywhere outside the demo company.
it('shows no invented figure next to the form', async () => {
  open('/sign-in')
  await screen.findByRole('heading', { level: 1, name: 'Sign in' })
  expect(document.body).not.toHaveTextContent(/[₹$€]|\d/)
})
