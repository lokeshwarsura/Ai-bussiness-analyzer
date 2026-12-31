import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'
import { openApp } from '../test-app'
import { shop } from '../test-data'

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
