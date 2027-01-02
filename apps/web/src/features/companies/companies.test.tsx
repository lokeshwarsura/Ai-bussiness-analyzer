import { act, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, expect, it } from 'vitest'
import { preferences } from '../../lib/preferences'
import { openApp } from '../../test-app'
import { shop } from '../../test-data'

beforeEach(() => {
  localStorage.clear()
  preferences.reload()
})

async function openAt(path: string) {
  const { router } = openApp(shop)
  await act(() => router.navigate(path))
}

it('lists the companies, with the role in each', async () => {
  await openAt('/companies')
  expect(await screen.findByRole('heading', { level: 1, name: 'Your companies' })).toBeVisible()
  const row = screen.getByRole('link', { name: shop.name }).closest('li')!
  expect(row).toHaveTextContent('Owner')
})

it('has the look and the way out in its header, as every other page', async () => {
  preferences.set({ theme: 'dark' })
  await openAt('/companies')
  const header = await screen.findByRole('banner')
  expect(within(header).getByRole('button', { name: 'Sign out' })).toBeVisible()
  await userEvent.click(within(header).getByRole('button', { name: 'Use the light look' }))
  expect(preferences.get().theme).toBe('light')
})

it('says in a main heading that an address leads nowhere', async () => {
  await openAt('/no/such/page')
  expect(
    await screen.findByRole('heading', { level: 1, name: 'There is no page here' }),
  ).toBeVisible()
  expect(screen.getByRole('link', { name: 'Go to the start' })).toHaveAttribute('href', '/')
})
