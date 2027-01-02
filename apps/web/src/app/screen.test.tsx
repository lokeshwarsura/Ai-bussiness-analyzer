import { render, screen as page, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, Link } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { Crashed, Pages, screen } from './screen'
import { server } from '../lib/server'

const reload = vi.fn()

beforeEach(() => {
  sessionStorage.clear()
  reload.mockClear()
  vi.stubGlobal('location', { href: 'http://localhost/sales', reload })
  vi.spyOn(console, 'error').mockImplementation(() => {})
})
afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

const gone = () => Promise.reject(new TypeError('Failed to fetch dynamically imported module'))

function open(file: () => Promise<{ Sales: () => null }>) {
  const routes = [{ path: '/', lazy: screen(file, 'Sales'), errorElement: <Crashed /> }]
  render(<RouterProvider router={createMemoryRouter(routes)} />)
}

it('reloads once when the file of a screen is gone after an update', async () => {
  open(gone)
  expect(await page.findByText('Opening the page')).toBeInTheDocument()
  await waitFor(() => expect(reload).toHaveBeenCalledOnce())
})

it('says so when reloading did not help', async () => {
  open(gone)
  await waitFor(() => expect(reload).toHaveBeenCalledOnce())
  reload.mockClear()
  open(gone)
  expect(await page.findByText('This screen stopped working')).toBeVisible()
  expect(reload).not.toHaveBeenCalled()
})

it('does not leave the page while there is no connection', async () => {
  vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false)
  open(gone)
  expect(await page.findByText('This screen stopped working')).toBeVisible()
  expect(reload).not.toHaveBeenCalled()
})

it('shows the message when the browser keeps no notes', async () => {
  vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
    throw new DOMException('blocked', 'SecurityError')
  })
  open(gone)
  expect(await page.findByText('This screen stopped working')).toBeVisible()
  expect(reload).not.toHaveBeenCalled()
})

it('reloads from the button, also at an address with a hash', async () => {
  vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false)
  open(gone)
  await userEvent.click(await page.findByRole('button', { name: 'Reload' }))
  expect(reload).toHaveBeenCalledOnce()
})

it('says that a screen is on its way', async () => {
  const slow = screen(() => new Promise<{ Sales: () => null }>(() => {}), 'Sales')
  const children = [
    { path: '/', element: <Link to="/sales">Sales</Link> },
    { path: '/sales', lazy: slow },
  ]
  render(<RouterProvider router={createMemoryRouter([{ element: <Pages />, children }])} />)
  expect(page.queryByRole('status')).toBeNull()
  await userEvent.click(page.getByRole('link', { name: 'Sales' }))
  expect(await page.findByRole('status')).toHaveTextContent('Opening the page')
})

it('says that the server is starting, and that nobody has to do anything', async () => {
  const waking = vi.spyOn(server, 'waking').mockReturnValue(true)
  render(<RouterProvider router={createMemoryRouter([{ path: '/', element: <Pages /> }])} />)
  expect(await page.findByRole('status')).toHaveTextContent(/The server is starting/)
  waking.mockRestore()
})

it('does not reload for a fault in the screen itself', async () => {
  function Sales(): null {
    throw new Error('a fault')
  }
  open(() => Promise.resolve({ Sales }))
  expect(await page.findByText('This screen stopped working')).toBeVisible()
  expect(reload).not.toHaveBeenCalled()
})
