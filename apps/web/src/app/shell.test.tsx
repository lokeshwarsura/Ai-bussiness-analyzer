import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it, vi } from 'vitest'
import { openApp } from '../test-app'
import { json, shop } from '../test-data'
import { Shell } from './shell'

// On a phone the bar at the bottom has room for four screens. A button shows
// the others. On a wide screen the button is not displayed.
it('opens and closes the other screens on a phone', async () => {
  openApp(shop)
  const nav = await screen.findByRole('navigation', { name: 'Main' })
  const more = within(nav).getByRole('button', { name: 'More' })
  expect(more).toHaveAttribute('aria-expanded', 'false')
  await userEvent.click(more)
  expect(more).toHaveAttribute('aria-expanded', 'true')
  await userEvent.keyboard('{Escape}')
  expect(more).toHaveAttribute('aria-expanded', 'false')
  expect(more).toHaveFocus()

  await userEvent.click(more)
  await userEvent.click(within(nav).getByRole('link', { name: 'Settings' }))
  expect(await screen.findByRole('heading', { level: 1, name: 'Settings' })).toBeVisible()
  expect(more).toHaveAttribute('aria-expanded', 'false')
})

it('lists what happened, then what to do, then the files and settings', async () => {
  openApp(shop)
  const nav = await screen.findByRole('navigation', { name: 'Main' })
  const names = within(nav)
    .getAllByRole('link')
    .map((link) => link.textContent)
  expect(names).toEqual([
    'Overview',
    'Sales',
    'Customers',
    'Products',
    'Marketing',
    'Forecast',
    'Actions',
    'Assistant',
    'Reports',
    'Data',
    'Settings',
  ])
})

it('says which company is open and leads to the others', async () => {
  openApp(shop)
  const link = await screen.findByRole('link', { name: `${shop.name} Switch company` })
  expect(link).toHaveAttribute('href', '/companies')
})

it('marks the screen that was chosen while its file is still on the way', async () => {
  const children = [
    { index: true, element: <p>Here</p> },
    { path: 'sales', lazy: () => new Promise<object>(() => {}) },
    { path: 'reports', lazy: () => new Promise<object>(() => {}) },
  ]
  openApp(shop, '', undefined, [{ path: '/c/:companyId', element: <Shell />, children }])
  const link = await screen.findByRole('link', { name: 'Sales' })
  expect(screen.getByRole('link', { name: 'Overview' })).toHaveClass('active')
  await userEvent.click(link)
  await waitFor(() => expect(link).toHaveClass('active'))
  expect(screen.getByRole('link', { name: 'Overview' })).not.toHaveClass('active')
  expect(screen.getByText('Here')).toBeVisible()

  await userEvent.click(screen.getByRole('link', { name: 'Reports' }))
  await waitFor(() => expect(screen.getByRole('button', { name: 'More' })).toHaveClass('active'))
})

it('keeps the navigation when one screen stops working', async () => {
  vi.spyOn(console, 'error').mockImplementation(() => {})
  openApp(shop, '/reports', { '/reports': () => json({ total: 1 }) })
  expect(await screen.findByText('This screen stopped working')).toBeVisible()
  expect(screen.getAllByRole('main')).toHaveLength(1)
  await userEvent.click(screen.getByRole('link', { name: 'Overview' }))
  expect(await screen.findByRole('heading', { level: 1, name: 'Overview' })).toBeVisible()
})

it('offers own dates only once there are dates to start from', async () => {
  openApp(shop, '/sales', { '/metrics/summary': () => new Promise<Response>(() => {}) })
  const period = await screen.findByLabelText('Period')
  expect(within(period).getByRole('option', { name: 'Choose dates' })).toBeDisabled()
  expect(within(period).getByRole('option', { name: 'Last 90 days' })).toBeEnabled()
})
