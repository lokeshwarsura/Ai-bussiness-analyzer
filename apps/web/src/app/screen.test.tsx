import { render, screen as page } from '@testing-library/react'
import { createMemoryRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { Crashed, screen } from './screen'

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
  expect(reload).toHaveBeenCalledOnce()
})

it('says so when reloading did not help', async () => {
  open(gone)
  await page.findByText('Opening the page')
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

it('does not reload for a fault in the screen itself', async () => {
  function Sales(): null {
    throw new Error('a fault')
  }
  open(() => Promise.resolve({ Sales }))
  expect(await page.findByText('This screen stopped working')).toBeVisible()
  expect(reload).not.toHaveBeenCalled()
})
