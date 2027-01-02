import { screen, within } from '@testing-library/react'
import { expect, it } from 'vitest'
import { openApp } from '../../test-app'
import { json, shop } from '../../test-data'

it('says what each file needs and unlocks, as the server knows it', async () => {
  openApp(shop, '/help')
  const files = await screen.findByRole('region', { name: 'What each file unlocks' })
  expect(await within(files).findByText('One row for each line of an order.')).toBeVisible()
  expect(files).toHaveTextContent('Needs Order ID')
  expect(within(files).getByRole('link', { name: 'Add sales' })).toHaveAttribute(
    'href',
    '/c/shop/data/new?dataset=sales',
  )
})

it('offers no file to somebody who cannot add one', async () => {
  openApp({ ...shop, role: 'viewer' }, '/help')
  await screen.findByText('One row for each line of an order.')
  expect(screen.queryByRole('link', { name: /^Add/ })).toBeNull()
})

it('still helps when the list of files does not load', async () => {
  openApp(shop, '/help', { '/datasets': () => json({ detail: 'x' }, 500) })
  expect(await screen.findByRole('button', { name: 'Try again' })).toBeVisible()
  expect(screen.getByText('Where does a figure come from?')).toBeVisible()
})
