import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'
import { json, segments, shop } from '../../test-data'
import { openApp } from '../../test-app'

const panel = (name: string) => screen.findByRole('region', { name })
const TABLE = 'Segments compared'

it('explains each segment with the limits that were used', async () => {
  openApp(shop, '/segments')
  const best = await within(await panel(TABLE)).findByRole('row', { name: /Best/ })
  expect(best).toHaveTextContent('last 45 days')
  expect(best).toHaveTextContent('more than 3 purchases')
  expect(best).toHaveTextContent('₹9,000')
  expect(best).toHaveTextContent('20.0%')
  expect(best).toHaveTextContent('60.0%')
})

it('leads from a segment to its customers, in the same dates', async () => {
  openApp(shop, '/segments?period=last_90_days')
  const link = await within(await panel(TABLE)).findByRole('link', { name: 'Slipping away' })
  expect(link).toHaveAttribute('href', '/c/shop/customers?period=last_90_days&segment=slipping')
})

it('puts the share of customers beside the share of revenue', async () => {
  openApp(shop, '/segments')
  const both = await panel('Customers and revenue')
  const best = (await within(both).findByText('Best')).closest('li')!
  expect(best).toHaveTextContent('20.0% of customers')
  expect(best).toHaveTextContent('60.0% of revenue')
})

it('says where the segments come from', async () => {
  openApp(shop, '/segments')
  const table = await panel(TABLE)
  await userEvent.click(
    await within(table).findByRole('button', { name: /^How this was worked out/ }),
  )
  const dialog = await screen.findByRole('dialog', { name: 'How this was worked out' })
  expect(dialog).toHaveTextContent('march sales.csv')
  expect(dialog).toHaveTextContent('Sum of line amounts, after discounts.')
})

it('opens the orders of the dates that a table is about', async () => {
  const period = { start: '2024-04-01', end: '2026-03-31' }
  const provenance = { ...segments.provenance, period }
  openApp(shop, '/segments?period=last_30_days', {
    '/customers/segments': () => json({ ...segments, provenance }),
  })
  await userEvent.click(
    await within(await panel(TABLE)).findByRole('button', { name: /^How this was worked out/ }),
  )
  expect(await screen.findByRole('link', { name: 'See the orders behind it' })).toHaveAttribute(
    'href',
    '/c/shop/sales?period=custom&from=2024-04-01&to=2026-03-31#orders',
  )
})

it('gives the reason once when there are too few customers', async () => {
  const reason = 'Segments need 100 customers with a purchase. Your data has 20.'
  openApp(shop, '/segments', {
    '/customers/segments': () => json({ ...segments, reason, limits: null, segments: [] }),
  })
  expect(await screen.findAllByText(reason)).toHaveLength(1)
})

it('asks for sales when there are none', async () => {
  openApp(shop, '/segments', {
    '/customers/segments': () =>
      json({ ...segments, reason: 'Upload your sales to see this.', needs_upload: 'sales', limits: null, segments: [] }),
    '/uploads': () => json([]),
  })
  expect(await screen.findByText('Add your sales to see how your customers differ')).toBeVisible()
  expect(screen.getByRole('link', { name: 'Add sales' })).toBeVisible()
})

it('says that it counts everything up to a day, not only the chosen dates', async () => {
  openApp(shop, '/segments')
  expect(await screen.findByText('Everything up to 31 Mar 2026')).toBeVisible()
})
